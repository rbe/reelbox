---
id: H-2026-12-30-generated-ui-types
title: The pages use the generated API types
adrs: [ADR-0004, ADR-2026-12-14-vyu]
skills: [r-develop, r-node, r-python, r-review]
roadmap: [W-2026-12-30-zu8]
proposals: []
---

# The pages use the generated API types

## Plan

`r-plan` was not invoked: the owner chose this change on a decision card.

## Develop

`ui/src/api.ts` names the types of `shared/types.ts` instead of a copy. `package.json` ships that file. [ADR-0004](../adr/ADR-0004.md) states the rule. `r-node` and `r-python` apply.

## Review

`make gates TOOLS=host` passed. `make integration` did not run; CI runs it.

security: no input, no secret. privacy: no new data. ux-ui: no visible change. api: no route changes. observability: no message changes. performance: the JavaScript bundle is the same.

regression: none, this change fixes no fault.

Left alone: `startModel` takes a string, because the contract types a listed model name as a string.
