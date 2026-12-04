# 0117. Google Migrate to VMs hand-off run for real up to a test clone

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-03

## Context

ADR 0115 made the Google hand-off body carry the plan's firewall tag, service account and project,
but the migration itself had not been run. This run used an AWS EC2 source in us-east-2 and
iactranslate's Google network in us-central1, applied without the machine
(`tofu apply $(cat handoff/exclude.args)`, 9 resources).

What happened:

- **Source and inventory.** An AWS source with an IAM user limited to Google's documented policy
  and the inventory tag `m2vm-migrate=true` listed the tagged server.
- **The body.** `POST migratingVms` with `handoff/migrating-vms/<vm>.json` plus `sourceVmId` was
  accepted unchanged: subnet, network tag, service account, labels, machine type and target
  project all stored as written. The target project ID equals the host project's, as ADR 0115
  assumed; Google's console created that target project when the source was added.
- **Amazon Linux 2023 refused (KI-137).** The first copy finished, then OS adaptation failed:
  "Unsupported operating system: amazonlinux2023". Google's list has Amazon Linux 2 only, through
  an experimental conversion to Rocky Linux 8. The API has no setting to skip adaptation.
- **Ubuntu 24.04 replicated.** A second server on Ubuntu 24.04 (1.8 GB used of 8 GB) copied in
  seconds; the first sync took about 14 minutes, most of it Google's post-processing.
- **The clone needed a grant (KI-138).** The test clone failed: Migrate to VMs' service agent
  "does not have access to service account" for the tier's account the body names. After granting
  it `roles/iam.serviceAccountUser` on that account the clone succeeded in two minutes.

## Decision

- The Google hand-off also writes `handoff/gcp-grant-migrate-agent.sh`: one
  `add-iam-policy-binding` per planned service account the bodies use, granting the migration
  service agent `roles/iam.serviceAccountUser` on that account and nothing else. It finds the
  project number itself, since the agent's address is built from it.
- No OS check in the hand-off: the plan records only whether a server runs Windows, not its
  distribution. MOP-GCP-M2VM step 1 checks each source OS against Google's list instead.

## Results

The test clone, from the hand-off body as generated:

- Running in `us-central1-a`, `e2-medium`, subnet `m2vm-private-0`, no external address.
- Network tag `app-fw`, selected by the planned rule `m2vm-app-fw` (tcp 8080 from the VPC).
- Service account `m2vm-other@…`, the tier's own account with no roles, not the default
  Compute Engine account.
- Labels `migrated-by` and `wave` as planned.
- Serial log: Ubuntu 24.04.5 LTS booted to a login prompt; Google's guest agent started.

## Consequences

- Not proven: Windows sources, cutover (`cutoverJobs`), data disks, the load balancer after
  cutover (KI-135), and traffic through the planned rules.
- The source OS decides whether Google can move a server at all; check it first (KI-137).
