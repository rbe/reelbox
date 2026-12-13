---
id: H-2026-12-13-cookie-expiry
title: Check the expiry of the Instagram sessionid
status: started
adrs: [ADR-0001]
skills: [r-develop, r-shell, r-security, r-privacy, r-record]
roadmap: [W-3]
proposals: []
---

# Check the expiry of the Instagram sessionid

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner asked that `reelbox doctor` read the expiry column of `sessionid` in the Instagram jar, and that the download commands do the same.

Decisions:

- The expiry column is the 5th field of a jar line, in epoch seconds. `0` is a session cookie and has no date, so nothing is checked.
- An expired `sessionid` fails `doctor` and stops each download command with a message to export new cookies.
- If the date is less than `COOKIE_WARN_DAYS` days away, `doctor` and each download command print one warning with the UTC date and go on. The default is 14. `0` turns the warning off.
- `COOKIE_WARN_DAYS` is a setting of the config env file. A value that is not a whole number turns the warning off and prints one line that says so.
- An expired cookie stops even with `COOKIE_WARN_DAYS=0`, because the session is gone and a download would fail later with a less clear error. This is my reading of "0 = off", which the owner wrote for the warning.
- YouTube jars are not checked, because the owner asked for the Instagram jar only.

## Develop

`check_provider_cookies` in `server/reelbox` is the one function that `doctor`, `instagram-saved`, `instagram-account`, `instagram-collections`, `download`, and `run` call. It now takes the expiry of `sessionid` from the same `awk` pass that checks the required cookies. The `awk` script prints only the number, never a value. The new function `check_cookie_expiry` reports the result. `format_epoch_date` tries GNU `date -d` and falls back to BSD `date -r`, so it works on Linux and macOS.

The new tests are in `tests/test_reelbox.sh`. They use fixture jars with fake values and an expiry computed from the clock of the test. They cover doctor with an expired, a near, a distant, and a session cookie, `COOKIE_WARN_DAYS` from the environment and from the config env file, a value that is not a number, the stop of `instagram-saved` and `download`, and the single warning of a download. They also check that no value is printed. I ran the new tests against the old script, and the first one failed, as it should.

`README.md`, `.env.example`, the `help` text, and `ADR-0001` name the check.

## Review

`make gates` passed after the last edit, in container mode (the shell tests ran in Podman). `make test-changed` passed. The `r-security` and `r-privacy` checks: the check reads the jar and prints no cookie value, and the tests assert this. I did not run a separate review of those two skills.

## Release

Not invoked yet.
