---
id: H-2026-12-13-cookie-expiry
title: Check the expiry of the Instagram sessionid
status: closed
adrs: [ADR-0001]
skills: [r-develop, r-shell, r-security, r-privacy, r-record]
roadmap: [W-3]
proposals: []
---

# Check the expiry of the Instagram sessionid

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner asked for a warning before the Instagram cookie expires.

## Develop

`check_provider_cookies` in `server/reelbox` reads the expiry column of `sessionid` and never prints a value. An expired cookie stops `doctor` and every command that mounts the Instagram jar. A cookie that expires within `COOKIE_WARN_DAYS` (default 14, `0` turns the warning off) prints one warning. The tests in `tests/test_reelbox.sh` use jars of fake values.

## Review

`make gates` passed after the last edit, in container mode.

## Release

The merge of the branch `claude/project-thread-7otgov-cookie-expiry` into `main` ships this slice.
