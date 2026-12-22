"""The job of one sync: counts its files and says how it ended (ADR-2026-12-14-vyu)."""

from __future__ import annotations

from dataclasses import dataclass

from server.jobs import TIMEOUT_EXIT_CODE, Job, failure_text
from server.saved_posts import NEW_FILE_LINE

#: yt-dlp ends with this code when it reached --max-downloads.
LIMIT_EXIT_CODE = 101
_KNOWN_FILE = "has already been recorded in the archive"
_ERROR = "ERROR: "
_LIST_READ = "[download] Finished downloading playlist:"
_POST_STARTED = "[download] Downloading item "


@dataclass
class SyncJob(Job):
    """A job of the kind sync. Its progress is the share of its limit."""

    limit: int = 1
    new: int = 0
    skipped: int = 0
    failed: int = 0
    last_error: str = ""
    list_read: bool = False
    #: True from the start of a post until its file, its skip, or its error.
    post_open: bool = False
    list_broken: bool = False

    def read_line(self, line: str) -> None:
        self.log.append(line)
        if line.startswith(NEW_FILE_LINE):
            self.new += 1
            self.progress = min(self.new / self.limit, 1.0)
            self.post_open = False
        elif line.endswith(_KNOWN_FILE):
            self.skipped += 1
            self.post_open = False
        elif line.startswith(_ERROR):
            self.read_error(line.removeprefix(_ERROR).strip())
        elif line.startswith(_POST_STARTED):
            self.post_open = True
        elif line.startswith(_LIST_READ):
            self.list_read = True

    def read_error(self, text: str) -> None:
        """An error of an open post counts that post. Any other error breaks the list.

        yt-dlp prints the line _LIST_READ also after a page of the list failed.
        """
        self.last_error = text
        if self.post_open:
            self.failed += 1
            self.post_open = False
        else:
            self.list_broken = True

    def finish(self, exit_code: int) -> None:
        if self.list_ended(exit_code):
            self.state = "done"
            self.progress = 1.0
            self.result = {
                "exit_code": exit_code,
                "new": self.new,
                "skipped": self.skipped,
                "failed": self.failed,
                "limit_reached": exit_code == LIMIT_EXIT_CODE,
            }
            return
        self.state = "failed"
        self.error = self.stop_text(exit_code)

    def list_ended(self, exit_code: int) -> bool:
        """True when the list was read, also when some of its posts failed."""
        if exit_code in (0, LIMIT_EXIT_CODE):
            return True
        return (
            exit_code == 1
            and self.list_read
            and not self.list_broken
            and self.new + self.skipped > 0
        )

    def stop_text(self, exit_code: int) -> str:
        if exit_code == TIMEOUT_EXIT_CODE:
            reason = "The sync passed its time limit."
        elif self.last_error:
            reason = f"The sync stopped: {self.last_error}"
        else:
            reason = failure_text(exit_code, list(self.log))
        return f"{reason} New files before that: {self.new}. A new start continues after them."
