---
id: H-2026-12-14-orgme-subsystem
title: reelbox as the OrgMe subsystem reelbox
status: started
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-develop, r-review, r-record, r-python, r-node, r-shell, r-security, r-privacy, r-ux-ui-design, r-api-design, r-observability, r-performance]
roadmap: [W-2026-12-14-raj]
proposals: []
---

# reelbox as the OrgMe subsystem reelbox

## Plan

The owner asked on 2026-12-14 to connect reelbox to OrgMe before the invoices. The slice is W-35 of `rbe/finanzdesk`, slice 8 of its proposal P-4: downloads and transcripts as jobs, and the OrgMe search finds a transcript.

The owner answered 6 questions with the recommended choice:

1. Where does the API run in the pod? The image serves the API when `ORGME_SUBSYSTEM_DIR` is set, and runs yt-dlp and Whisper in its own container.
2. Which port? 8787 in the pod, as contract rule 8 says, and 8450 on the Mac. No contract version 5.
3. Jobs? `POST /jobs/download`, `POST /jobs/transcribe`, `GET /jobs`, and `GET /jobs/{id}`, one job at a time, in memory. The old routes stay for the Mac.
4. Data folder? `token`, `tls/`, `downloads/`, the jars, and `models/`. The owner copies the jars by hand.
5. External calls? A list of allowed hosts that starts empty. A download starts only on a request for a listed host. The model download is its own job and names huggingface.co.
6. Search and UI? An optional search rule `GET /search?q=` in the contract, and 3 pages: Download, Jobs, Transcripts. Out of scope: Instagram saved posts, account and collection sync, a cookie upload.

Boundary and pattern: the reelbox API owns the jobs, the allowed hosts, and the files in its data folder. OrgMe calls only the HTTP routes, through its server. The UI package calls only the API at `apiBase`.

security: a listener with a token file, a list of allowed hosts for external calls, paths stay inside the downloads folder.
privacy: transcripts and jars stay in the data folder; no log line holds a token or a cookie.
ux-ui-design: 3 pages in German and English; an empty list and each error say what to do.
api-design: new routes in `shared/openapi.json`, checked by `make contract-check`.
observability: a job keeps the last lines of its output and a text for a failure.
performance: search reads the `.txt` files on each request; the archive of one owner is small.

The rule is [ADR-2026-12-14-vyu](../adr/ADR-2026-12-14-vyu.md).

## Develop

`server/subsystem.py` holds the contract facts: `GET /health`, the token file, and the folders of pod mode and of the Mac. `server/allowed_hosts.py` reads and writes the list of allowed hosts. `server/jobs.py` runs one job at a time in a thread and reads the progress from the output. `server/job_commands.py` builds the command of each job: yt-dlp and `transcribe.py` in pod mode, `./reelbox` on the Mac. `server/library.py` lists the media files, reads a transcript, and searches the transcripts. `server/api.py` routes `GET`, `POST`, and `PUT`, checks the token, and answers the error body `{ "error", "code" }`, where `error` is a text for a person.

`transcribe.py` and `./reelbox transcribe` got `--fetch-model`. The entrypoint of the image starts the API when `ORGME_SUBSYSTEM_DIR` is set, and the `Containerfile` copies the API to `/opt/reelbox`. `shared/openapi.json` has 11 new paths, the bearer scheme, and the new error body. The validators in Python and TypeScript accept `number` and `nullable`. The client has a method for each new path.

The UI package is in `ui/`, with the Download, Jobs, and Transcripts pages in German and English. The root `package.json` exports `./ui`. The Makefile runs Prettier, ESLint, the TypeScript compiler, Vitest, and `orgme-contract-check` for `ui/` in the gates, and `make contract-check` runs the check alone. Language skills: `r-python` for `server/` and `tests/`, `r-node` for `ui/` and `client/`, `r-shell` for `server/reelbox` and the Makefile.

## Review

`make gates TOOLS=host` passed: editorconfig, format, lint, test (185 unittest cases, the shell tests, 17 Vitest tests, and the contract check), integration, and coverage. Ruff ran in its pinned version 0.15.2. `make image` did not run, because this machine has no Podman, so the pod mode of the image is not tested in a container. The tests of `shared/contract.test.mjs` have no Make target, so they did not run.

security: every route needs the token when `ORGME_TOKEN_FILE` is set, a download needs a host of the list, a path stays inside the downloads folder (a symbolic link out of it is refused), and yt-dlp gets a copy of the jar.
privacy: no answer and no log line holds the token or a cookie value; transcripts stay in the data folder.
ux-ui-design: each page has a loading text, an empty text that says what to do, and an error with a button to load again.
api-design: `make contract-check` passed; each new path has request and response cases in `shared/contract/cases.json`.
observability: a job keeps its last 200 output lines and a failure text with the exit code and the last line.
performance: the search reads each `.txt` file on each request; at most 2000 media files are listed.

## Release

Not invoked yet.
