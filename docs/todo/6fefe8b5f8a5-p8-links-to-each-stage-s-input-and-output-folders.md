---
id: 6fefe8b5f8a5
kind: feature
title: 'P8: links to each stage''s input and output folders and files (view/open)'
seq: 57
status: done
priority: p1
created: 2026-11-30T20:53:59.115535Z
assignee: claude-opus5.5
sprint: 758
sprint_id: dc94e64d-1887-5ef9-a67b-c72e2d85cdc1
sprint_title: 'nanopipe: LLM-JEPA as a swappable SFT implementation'
closed: 2026-11-30T22:15:01.57534Z
closed_by: claude-opus5.5
---

Owner shaping 2026-11-30: 'pipeline ui enhancement: add links to the input/output folder/files so one could view/open'.

## Acceptance
1. **CLI first.**
   - `nanopipe files STAGE [--json] [--profile P]` lists the stage's input and output (run directory) paths and their files: relative path, size, modified time.
   - `nanopipe open STAGE [--input|--output]` opens the folder in the OS file manager.
   - Both take `--json` and use distinct exit codes, for example 3 when the folder does not exist yet.
2. **The page.**
   - The details panel shows the input and output folders as links, plus a short file list for each, each file a link.
   - A link opens a read-only view served by the console's own loopback bridge:
     - a directory listing;
     - text files inline (UTF-8, capped at 256 KiB, with a 'truncated' note);
     - other files offered as a download.
   - An 'Open folder' button runs `nanopipe open` through the bridge, the same code path as the CLI.
3. **Safety.**
   - The bridge serves GET only, from inside NANOPIPE_HOME (and the stage's resolved input, when that lies inside the repository's data or the home).
   - It resolves real paths and refuses '..', absolute paths and symlinks that leave those roots (403).
   - It binds to loopback only, as the console already does.
   - hf: inputs show as text, not links.
4. **Parity and spec.**
   - docs/ui.md parity rows for each new field and action.
   - New numbered ui and pipeline assertions, red on the previous build; no existing assertion edited.
   - Tests for the listing, the text cap and path-escape refusal.

**Owner intent (2026-11-30):** "all the changes are for humans: easier to understand: acronym/explanation; easier to navigate: links to input/output". The console is the human surface; agents use the CLI.
