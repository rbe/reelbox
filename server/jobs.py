"""Jobs of contract rule 4: one runs at a time, in the order of the requests.

The jobs live in memory (ADR-2026-12-14-vyu). A restart of the API forgets
them; the files that a job wrote stay.
"""

from __future__ import annotations

import os
import queue
import re
import signal
import subprocess
import tempfile
import threading
import uuid
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone

from server.job_commands import Command

MAX_JOBS = 100
MAX_LOG_LINES = 200
TIMEOUT_EXIT_CODE = 124
_DOWNLOAD_PERCENT = re.compile(r"^\[download\]\s+(\d{1,3}(?:\.\d+)?)%")
_TRANSCRIBE_TOTAL = re.compile(r"^(?:re-)?transcribing (\d+) file\(s\)")


@dataclass
class Job:
    kind: str
    title: str
    command: Command
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: str = "queued"
    progress: float | None = None
    result: dict | None = None
    error: str | None = None
    created: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    log: deque = field(default_factory=lambda: deque(maxlen=MAX_LOG_LINES))
    _files_total: int = 0
    _files_done: int = 0

    def body(self) -> dict:
        """The answer of GET /jobs/{id}."""
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "state": self.state,
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
            "created": self.created,
            "log": list(self.log),
        }

    def read_line(self, line: str) -> None:
        """Keep the line, and move the progress when the line states it."""
        self.log.append(line)
        if self.kind == "download":
            match = _DOWNLOAD_PERCENT.match(line)
            if match:
                self.progress = min(float(match.group(1)), 100.0) / 100
            return
        total = _TRANSCRIBE_TOTAL.match(line)
        if total:
            self._files_total = int(total.group(1))
            self.progress = 0.0
        elif line.startswith("wrote ") and self._files_total:
            self._files_done += 1
            self.progress = min(self._files_done / self._files_total, 1.0)

    def finish(self, exit_code: int) -> None:
        if exit_code == 0:
            self.state = "done"
            self.progress = 1.0
            self.result = {"exit_code": 0}
            return
        self.state = "failed"
        self.error = failure_text(exit_code, list(self.log))


def failure_text(exit_code: int, lines: list[str]) -> str:
    """A text for a person: the exit code and the last line of the output."""
    if exit_code == TIMEOUT_EXIT_CODE:
        return "The job passed its time limit and was stopped."
    last = next((line for line in reversed(lines) if line.strip()), "")
    reason = f" The last line was: {last.strip()}" if last else ""
    return f"The command ended with exit code {exit_code}.{reason}"


@contextmanager
def scratch_folder(env: dict[str, str]) -> Iterator[None]:
    """Point TMPDIR of env to a new folder, and remove that folder at the end.

    A command that is killed at its time limit cannot remove its copy of the
    cookie jar itself.
    """
    with tempfile.TemporaryDirectory(prefix="reelbox-run-") as folder:
        env["TMPDIR"] = folder
        yield


def run_job(job: Job, timeout: float | None, env: dict[str, str]) -> int:
    """Run the command of job in its own scratch folder. Answer the exit code."""
    run_env = {**env, **job.command.env}
    with scratch_folder(run_env):
        return read_command(job, timeout, run_env)


def read_command(job: Job, timeout: float | None, run_env: dict[str, str]) -> int:
    """Start the command of job and read it line by line. Answer the exit code."""
    proc = subprocess.Popen(
        job.command.argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        env=run_env,
        start_new_session=True,
    )
    stopped = threading.Event()

    def stop() -> None:
        stopped.set()
        stop_group(proc)

    timer = threading.Timer(timeout, stop) if timeout else None
    if timer:
        timer.start()
    try:
        with proc.stdout:
            for raw in proc.stdout:
                text = raw.decode("utf-8", errors="replace").replace("\r", "\n")
                for line in text.splitlines():
                    job.read_line(line)
        proc.wait()
    finally:
        if timer:
            timer.cancel()
    if stopped.is_set():
        return TIMEOUT_EXIT_CODE
    return 1 if proc.returncode < 0 else proc.returncode


def stop_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


class JobQueue:
    """The jobs of this process and the one thread that runs them."""

    def __init__(
        self,
        timeout: Callable[[], float | None],
        finished: Callable[[], None] = lambda: None,
    ) -> None:
        """finished runs after each job, when its files are on the disk."""
        self._finished = finished
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._waiting: queue.Queue[Job] = queue.Queue()
        self._timeout = timeout
        self._worker = threading.Thread(target=self._work, daemon=True)
        self._worker.start()

    def add(self, job: Job) -> Job:
        with self._lock:
            self._jobs[job.id] = job
            self._forget_old()
        self._waiting.put(job)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def bodies(self) -> list[dict]:
        """Every job, newest first."""
        with self._lock:
            jobs = list(self._jobs.values())
        return [job.body() for job in reversed(jobs)]

    def _forget_old(self) -> None:
        finished = [j for j in self._jobs.values() if j.state in ("done", "failed")]
        while len(self._jobs) > MAX_JOBS and finished:
            del self._jobs[finished.pop(0).id]

    def _work(self) -> None:
        while True:
            job = self._waiting.get()
            job.state = "running"
            try:
                code = run_job(job, self._timeout(), dict(os.environ))
            except OSError as exc:
                job.log.append(str(exc))
                code = 127
            except Exception as exc:
                # One job must not end the only worker. The text of exc can
                # hold private data, so the line names only its type.
                line = f"reelbox-http: an internal error ({type(exc).__name__}) stopped the job."
                job.log.append(line)
                print(line, flush=True)
                code = 1
            finally:
                job.command.remove_cleanup()
            job.finish(code)
            self._finished()
