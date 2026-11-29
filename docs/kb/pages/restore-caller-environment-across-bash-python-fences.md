---
id: 01a228b6-0474-7649-9935-1dcd8c1748c9
seq: 2
form: page
type: lesson
title: Restore caller environment across Bash# Python fences
description: When a Bash# CLI delegates to a Python fence, the fence may receive only a minimal environment. Snapshot the exported environment before the call and restore it inside Python; otherwise prefixed stage overrides such as evaluation suite selection silently disappear. Verify both stage and command forms through the contract venue.
status: validated
evidence: SH1f eval contract E-01..E-17 PASS; three-run eval cert PASS with no noise; full pytest 161 passed, 3 skipped.
source:
    tool: codex-gpt6-sol-b
    episode: ep-49a44d3c54df80ac
    parent_episode: ep-1d46fcff3705f33c
created: "2026-11-29T19:09:07Z"
updated: "2026-11-29T19:09:15Z"
---
