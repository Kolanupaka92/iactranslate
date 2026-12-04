# 0116. Usage history in the console; Google committed use priced

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-03

## Context

Two gaps left by the scorecard work:

- ADR 0109 sized machines from a performance history, but only from the CLI and the API. The
  console had no way to upload one. Building the upload showed a second gap: the API applied
  the history to the run only. **Compare clouds**, **Assess** and the executive report priced
  allocation, so their figures disagreed with the generated project's (KI-136).
- ADR 0110 priced 1- and 3-year commitments for Azure and AWS from their price APIs. Google
  showed a note, because its committed-use prices are separate catalog entries.

## Decision

**Console.** Step 2 gains an optional "Size from usage history" box after the inventory is
uploaded: a `.csv`/`.xlsx` file, the percentile (default 95) and the days of history (default
30), sent to `POST /projects/{id}/performance`. It shows what it is sizing from, with a
Remove button (`DELETE`). Step 2 stays open so the box can be reached after the inventory is
in. Uploading or removing a history clears the assessment, comparison and result shown,
which no longer match. Switching cloud carries the history to the new project. The result
says how many workloads were sized from the history.

**API.** The inventory parse behind compare, assess and the report applies the stored
history with the run's percentile and period.

**Google committed use.** Resource-based committed use discounts, from the Cloud Billing
Catalog: the `Commit1Yr`/`Commit3Yr` entries named `Commitment v1: <family> Cpu|Ram in <area>
for N Year(s)`, served in the plan's region, times the machine's vCPUs and GB. Shown beside
the on-demand estimate, never applied, as on the other clouds. Not priced, so left at
on-demand and counted in "machines priced":

- shared-core sizes (`e2-micro`, `e2-small`, `e2-medium`), which take no commitment;
- M1, which the catalog publishes as `Memory-optimized` with no family name, so it is not
  matched by guesswork.

## Results

- A browser test uploads an inventory and a history, sees "Sizing from perfInfo.csv (1
  machine) at the 95th percentile over 30 days", generates, and sees "1 of 2 workloads sized
  from the uploaded usage history". An API test shows the AWS comparison falling once a quiet
  history is uploaded.
- Google's catalog read on 3 Dec 2026 (33,721 Compute Engine entries) gave E2, N2, C3 and N4
  in us-central1 and europe-west1 at 37% off for 1 year and 55% for 3, Google's published
  resource-based rates. The CMDB sample (seven E2 machines) prices at $1,124.93 a month of
  compute on demand, $708.83 on 1 year and $506.30 on 3, all seven priced.

## Consequences

- Google's live prices need `IACTRANSLATE_GCP_BILLING_API_KEY`; the hosted service does not
  set live pricing, so it shows the "needs live pricing" note on every cloud.
- Not done: spend-based (flexible) committed use discounts, and M1 commitments.
