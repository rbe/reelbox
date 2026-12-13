---
id: H-2026-12-13-api-https-only
title: The HTTP API speaks HTTPS only
status: closed
adrs: [ADR-2026-12-13-43x]
skills: [r-develop, r-python, r-security, r-record]
roadmap: []
proposals: []
---

# The HTTP API speaks HTTPS only

## Plan

`r-plan` was not invoked. On 2026-12-13 the owner set the rule "https only" for every project. [ADR-2026-12-13-43x](../adr/ADR-2026-12-13-43x.md) holds it.

## Develop

`server/tls.py` finds or writes `cert.pem` and `key.pem` with `openssl`. `make_server` wraps the socket with TLS. The contract server URL, the README, and the client README say `https`.

## Review

`tests/test_api.py` proves the pair, the folder, an HTTPS answer, and no answer to plain HTTP.

## Release

The merge of the branch `claude/project-thread-liuxgr` into `main` ships this slice.
