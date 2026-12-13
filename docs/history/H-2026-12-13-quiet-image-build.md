---
id: H-2026-12-13-quiet-image-build
title: Package installs in the image build print no package lines
status: started
adrs: []
skills: [r-github-pipeline, r-record]
roadmap: []
proposals: []
---

# Package installs in the image build print no package lines

## Plan

`r-plan` was not invoked. On 13 December 2026 the owner accepted proposal P8 of the RalfSkills token cost report. RalfSkills states it as rule R-209 (rbe/ralfskills#122): a package install in a Containerfile sends its standard output to `/dev/null`, and errors stay on standard error.

## Develop

`Containerfile`: the three `pip install` lines run with `-q`.

## Review

`make gates` passed in a cloud session on 13 December 2026. `make image` failed there at `pip install`, because the image does not trust the proxy certificate of the session. The pip error still showed with `-q`. CI builds the image.
