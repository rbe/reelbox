---
id: H-2026-12-31-look-and-language
title: The pages follow the language of OrgMe and take its look
status: open
adrs: [ADR-2026-12-14-vyu]
skills: [r-plan, r-develop, r-review, r-record, r-node, r-ux-ui-design]
roadmap: []
proposals: []
---

# The pages follow the language of OrgMe and take its look

## Plan

size: normal. The owner said on 2026-12-31: "Yes, all should look the same and integrate seamless with OrgMe!". Out of scope: a new function, and the README in German.

boundary: OrgMe owns the language, the margins, the plain elements, and the `ui-` classes. The page owns its texts and only the styles that the package has no class for. Pattern: rule 9 of rbe/orgme-contract v0.16.0.

- security: no listener, no secret, no new input. Each text is a React text node.
- privacy: the browser keeps only the chosen language.
- ux-ui-design: the empty and the error state stay as they are and are in both languages.
- api-design: `navGroups` and the prop `language` are new and optional, contract rule 9 of v0.16.0. No route changes.
- observability: no new message of the server.
- performance: the texts are in the bundle, no new request. A change of the language loads nothing again.

## Develop

`r-node`. The prop `language` wins over the stored choice and hides the switch. The day and the size of a file now follow the language. Before, the day had the format of the browser.
Decided: English dates are written as in `en-GB`, as OrgMe does. If wrong: change `locale` in `ui/src/language.ts`.

## Review

plan: met. regression: `package.test.tsx` proves the prop, the hidden switch, and the same places in both groups. `DownloadedPage.test.tsx` proves the day and the size.
Looked at in Chromium inside OrgMe: German in light, English in dark, and English at 390 px. No page scrolls sideways. Not looked at on a Mac.
