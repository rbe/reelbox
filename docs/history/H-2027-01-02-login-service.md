---
id: H-2027-01-02-login-service
title: The HTTP API asks for a sign-in
adrs: [ADR-0004, ADR-2026-12-14-vyu, ADR-2026-12-23-8ka]
skills: [r-plan, r-record, r-develop, r-python, r-shell, r-review, r-security, r-privacy, r-ux-ui-design, r-api-design, r-observability, r-performance]
roadmap: []
proposals: []
---

# The HTTP API asks for a sign-in

## Plan

The API of `make run` lets the login service `rbe/orgme-login` sign the browser in, when its image is on the machine. Out of scope: pod mode, where OrgMe asks with a token, and the command `./reelbox`.

- rule change: [ADR-2026-12-23-8ka](../adr/ADR-2026-12-23-8ka.md): "Own login service", 2027-01-01. The API of `make run` follows rule 20 of the contract.
- rule change: [ADR-2026-12-14-vyu](../adr/ADR-2026-12-14-vyu.md): "Own login service", 2027-01-01. Outside pod mode, a signed-in browser passes beside the token.
- rule change: [ADR-0004](../adr/ADR-0004.md): "Own login service", 2027-01-01. The API can run without authentication, and it does not always do so.
- size: large, because it changes who may call the API and adds a protocol.
- boundary: `server/login_gate.py` decides who may pass, and only it asks `server/login_service.py`. The routes know nothing of the sign-in.
- pattern: the gate of `rbe/bookmarks`, in Python with the standard library.
- security: two new open routes, one secret read from a folder, one new outbound address on this machine. With the sign-in, the API also checks `Host` and `Origin`.
- privacy: no personal data. No token and no code in the log.
- ux-ui-design: one small page at `/` in German and English, because a sign-in must end on a page. The API has no other page.
- api-design: the codes `foreign_host`, `foreign_origin`, and `login_service_silent`. Each route can answer `403` and `503`. `shared/openapi.json` says so. The pages of the sign-in are a named exception.
- observability: one line for each refused sign-in and for each silence of the service.
- performance: at most one question a minute for each token.
- plan review: `r-reviewer` reads the plan together with the code, see Review.

## Develop

- python: the language skill for the gate, the client of the service, and the tests.
- shell: `scripts/login-service.sh`, the same script as in `rbe/bookmarks`.
- Decided: a program needs the token of `ORGME_TOKEN_FILE` when the login service is on the machine. If wrong: a switch can turn the sign-in off.
- Decided: `make sign-in` prints a new link, as in the other apps. The sign-in is off on a host port other than 8450. If wrong: the login service needs the address of each port.

## Review

`r-reviewer` read the plan and the code, and found no request that reaches a route without a sign-in or the token. It had eight small findings. All are fixed.

- security: 11 methods with 33 forms of addresses, hidden second requests, and 65,536 pages for the way back found no way past the gate. Fixed: a token with other characters is refused, and the documents name the client secret that `/run` can read.
- privacy: no personal data. No token, no code, and no secret in the log.
- ux-ui-design: three small pages in German and English, each with one link. No finding.
- api-design: `shared/openapi.json` has `403` and `503`. The three pages are a named exception. Fixed: [ADR-2026-12-14-vyu](../adr/ADR-2026-12-14-vyu.md) names the open `GET /health`.
- observability: one line for each refused sign-in. The README says that another port has no sign-in.
- performance: 30 requests at the same time asked one question. Fixed: a slow answer of the login service ends after 5 seconds.

Tested with the two images in a real browser: sign-in, sign-out, and a refused request a minute later. Not tested on a Mac.

Gates: `make gates` passed after the last edit.

- plan: proven: a browser signs in, and a request without a sign-in is refused, `tests/test_login.py`.
- plan: proven: a program uses the token file, and pod mode has no sign-in, `tests/test_login.py`.
- plan: proven: `make run` starts the login service only with its image and on port 8450, `tests/test_login_script.py`.
- regression: none, this change fixes no fault.
