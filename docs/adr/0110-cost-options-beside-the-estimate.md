# 0110. Cost options beside the estimate: commitments, own licences, on-premises

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

The scorecard ranked the cost model second: business-case tools show what a
commitment or the customer's own licences would cost, and compare with what the
estate costs today. iactranslate priced on-demand list price only, and said in
the report that commitments "typically reduce compute 30–60%", a figure no one
had checked for the plan in hand.

Published discount figures disagree (Google's pages give both 28%/46% and
37%/55% for the same machine families), so a static table would be a guess.

## Decision

- **The estimate stays on-demand.** A discount the customer has not bought is not
  their price (unchanged).
- **Commitment prices are shown beside it, from the cloud's own price API,** for
  the exact size and region, 1 and 3 years: Azure Reserved VM Instances (retail
  prices API) and AWS EC2 Reserved Instances, standard, no upfront (the Price
  List API's `Reserved` terms). Same cache and circuit breaker as live pricing.
  A machine with no commitment price stays on-demand, and the option says how many
  were priced. Google's committed-use prices are separate catalog entries, not
  looked up yet: Google shows a note, not a number. Without live pricing, a note.
- **Own Windows licences:** on Azure, Hybrid Benefit removes the licence line on
  shared hosts. On AWS and Google, bringing Windows Server licences needs dedicated
  hosts, and the option says so instead of showing a saving.
- **On-premises:** `--onprem-monthly` sets what the estate costs today beside the
  cloud estimate. The tool still never invents an on-premises cost.
- Shown in the CLI, the API's `cost_breakdown`, and the executive report ("Ways to
  pay less, priced, not applied"), which no longer quotes the unchecked 30–60%.

## Results

Ten Azure Migrate servers to Azure eastus, priced live:

| Option | Monthly |
|---|---|
| On-demand list price | $2,567.31 |
| 1-year Reserved VM Instances | $2,086.71 (38.3% off compute) |
| 3-year Reserved VM Instances | $1,807.54 (60.5% off compute) |
| Own Windows licences (Hybrid Benefit) | $1,492.75 |

Azure's API gave Standard_D2as_v5 at $0.086 an hour on demand, $0.0531 for 1
year, $0.0340 for 3 years.

## Consequences

- The AWS lookup is written to the Price List API's documented shape and is
  **not yet verified against AWS** (no credentials on the machine that wrote it).
- Google committed use discounts are priced from its catalog (ADR 0116).
- Not done: Savings Plans (as opposed to Reserved
  Instances), Windows commitment prices, and SQL Server licences.
