---
id: ab7f31c430b0
kind: enhancement
title: Training stages emit no progress while running (cloud logs/<stage>.out empty)
seq: 49
status: todo
priority: p2
labels:
    - cloud
created: 2026-11-30T17:57:03.967495Z
---

Found 2026-11-30 during the S758 P1 run (pass1-20261130T105030Z-aa97958). logs/pretrain.out and .err stay 0 bytes for the whole ~8.8 h stage; data and tokenizer logs are empty too. Cause: the src/nanopipe/stages/pretrain.py loop prints nothing; the step lives only in .resume/training.pt (1 GB), and core.stage_run writes log.txt only at the end. 12 of 17 stage modules have no print at all. The runner syncs logs/ correctly (tools/cloud/pass1.bsh i_sync). Effect: no step, loss or ETA visible during a cloud run without downloading the resume file. MVP fix: at each checkpoint interval write one flushed line (step/steps, loss, steps/s, ETA) to stderr and a small progress.json beside training.pt; same for the sft, sft_jepa and midtrain loops. Not a regression.
