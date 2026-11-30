# 0113. The AWS MGN hand-off, run for real

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-30

## Context

ADR 0111 gave iactranslate a hand-off to each cloud's server mover, written from
the providers' documentation and checked only by tests. This run tried it end to
end with AWS Application Migration Service (MGN) in us-east-2, on a Free plan
account. The source was a stand-in "on-premises" server: Ubuntu 22.04 on a Google
Compute Engine e2-small with a 10 GB disk. The inventory was one row: 2 vCPU,
2 GiB.

## What failed, and the fixes

| Seen | Cause | Fix |
|---|---|---|
| Import `FAILED`, nothing created: "LI licensing is not supported for Linux" | Every row set `operating-system-licensing` to `LI` | `LI` for Windows only; Linux rows leave it empty (KI-120) |
| MGN "Account not initialized" after `initialize-service` succeeded | Service roles and a replication template missing | Roles and template made by hand; MOP step 1 (KI-121) |
| Agent install failed at its last step: `ExpiredTokenException` | An 18-minute install; the sign-in credentials last 15 | One-hour credentials from an installation role (KI-122) |
| Test launch `FAILED`: "not eligible for Free Tier" | MGN's own Conversion Server is an `m5.large` | Needs a Paid plan (KI-123) |
| Agent could not reach the replication server | The test's template used private routing from outside AWS | Test set-up only: `PUBLIC_IP` routing |

## Results

| Step | Result |
|---|---|
| Network without the machine | `tofu apply $(cat handoff/exclude.args)`: 17 resources, no instance; plan again: no changes |
| Import of `handoff/mgn-import.csv` | `SUCCEEDED`: 1 wave, 1 application, 1 source server |
| Launch settings MGN stored | t3.small, the planned private subnet and app security group, Name and MigratedBy tags; right-sizing `NONE`, so MGN keeps the planned size |
| Agent install with `--user-provided-id` | Joined the imported server (the same `s-` ID); no second server made |
| Replication | `READY_FOR_TEST`, continuous; 10 GB initial sync in about 20 minutes |
| Test launch | Not reached: stopped at MGN's Conversion Server (above) |
| Clean-up | MGN server, job, wave, application and templates; network (17 destroyed); replication server, snapshots, launch template, groups, roles; bucket; Google VM. Both accounts listed empty afterwards |

The account used under $1 of its credits.

## Not proven, and why

- **The test instance booting from the replicated disk.** The Free plan does not
  allow MGN's conversion server. MGN's launch template already held the planned
  type, subnet, security group and tags, so what remains is MGN's own launch.
- **Azure Migrate and Google Migrate to Virtual Machines.** Still written from
  their documentation only (ADR 0111).

## Consequences

- MGN imports from `iactranslate handoff` now succeed for Linux estates. Before
  the fix, a single Linux row made the whole import fail, with nothing created.
- MOP-AWS-MGN is the runbook. An estate that will test or cut over needs a Paid
  plan before replication starts.
