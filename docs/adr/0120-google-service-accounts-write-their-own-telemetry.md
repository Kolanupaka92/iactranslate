# 0120. Google service accounts may write their own logs and metrics

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-04

## Context

ADR 0057 gives every tier an identity with no permissions, because what a workload may reach
can't be derived from an inventory. On Google the real run of ADR 0119 showed the cost of that:
Google's guest agent on every server failed with "Permission 'logging.logEntries.create' denied",
and nothing from the servers reached Cloud Logging (KI-140). Google recommends
`roles/logging.logWriter` and `roles/monitoring.metricWriter` for every VM's service account.

## Decision

Each tier's Google service account is granted those two roles on the project, in Terraform
(`google_project_iam_member.<tier>_telemetry`, one per tier over the two roles) and in Pulumi
(`gcp.projects.IAMMember`). Nothing else is granted.

This is a narrow exception to ADR 0057, not a reversal. Both roles only let the server write its
own telemetry; neither reads anything, and neither reaches the customer's data. The README says so.
AWS and Azure are unchanged: their agents don't need a role on the instance identity to start.

## Results

- `tofu validate` passes for the generated project; the Pulumi program compiles.
- On Google the two accounts and four bindings were created by `tofu apply`, listed on the project's
  policy, and removed by `tofu destroy`. No server was run with them.

## Consequences

- Generated Google servers send their guest-agent logs, and an Ops Agent if installed, without any
  manual grant. Projects generated before need regenerating or the two grants by hand.
- The bindings don't depend on a machine, so a hand-off's network apply creates them before cutover.
