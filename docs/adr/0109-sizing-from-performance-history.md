# 0109. Sizing from performance history

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

The scorecard against the leading migration tools ranked sizing first: Azure
Migrate sizes to a percentile (the 95th by default) of a period of samples and
reports how complete the history is; Google Migration Center imports a
`perfInfo` file of samples per machine. iactranslate sized to allocation, or to
one utilization figure per machine, and RVTools' own figures are one moment,
which it rightly does not use (ADR 0102, KI-095).

## Decision

- **A performance history is a second file**, given with `--perf` (CLI) or
  `POST /projects/{id}/performance` (API), one row per machine per sample.
  Columns are found by the generic source's word matcher (ADR 0108), so Google
  Migration Center's `perfInfo.csv` and a monitoring export with `hostname`,
  `time`, `cpu %`, `memory %` both work. Memory use comes from a percent
  column, or from available memory and the machine's allocation.
- **A machine is matched by its id, then its name.** The generic source now
  keeps the export's machine id (`MachineId`, `VM UUID`, `ExternalId`).
- **Sizing uses the p-th percentile** (nearest rank; `--percentile`, default 95)
  of each machine's samples as its CPU and memory use, then the existing
  headroom to `TARGET_UTILIZATION`. Nothing else in sizing changes.
- **Every decision says what it rests on:** the reason ("the 95th percentile of
  30 days of performance history (8,640 samples)"), and the evidence record,
  where the use is sourced to the performance history and a thin history is an
  unknown.
- **Coverage is reported, as Azure Migrate does.** Against `--history-days`
  (default 30), a machine with less than 80% of it is "thin"; one with no
  samples is "missing". Both are assessment findings naming the machines.
- The file is stored encrypted like the inventory, read at upload so a file
  with no machine or use columns fails there, bounded like any input, and an
  `.xlsx` passes the zip-bomb check (ADR 0108). Its path is never returned.

## Results

Tests reproduce the Migration Center format: a machine idle 90% of the time and
busy 10% sizes to the busy level at the 95th percentile and to the idle level at
the 50th; a quiet machine costs less than its allocation; memory use is derived
from available bytes; missing and thin histories are named.

## Consequences

- Estimates fall for machines whose history shows they are over-provisioned,
  and are only as good as the history: a quiet month sizes too small. The
  coverage findings and the evidence record say so.
- The console uploads the performance file under step 2, with the percentile
  and period, and comparing clouds, the assessment and the report size from it
  as the run does (ADR 0116, KI-136).
- Not done: disk IOPS and throughput (Azure Migrate also sizes disks from
  them), and a comfort factor beyond the target-utilization headroom.
