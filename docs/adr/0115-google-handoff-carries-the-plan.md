# 0115. The Google hand-off carries the plan's firewall tag, identity and project

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-03

## Context

ADR 0111 gave Google Migrate to Virtual Machines a `computeEngineTargetDefaults` body per
server, written from Google's documentation. Preparing a real run (an AWS EC2 source in
us-east-2, iactranslate's Google network applied without the machine) showed the body left out
three things the plan had decided:

- **The firewall tag.** Every planned Google firewall rule selects machines by network tag (the
  plan's security group). The body had no `networkTags`, so a migrated server would match none
  of them.
- **The identity.** Each tier has its own service account with no roles (ADR 0091 era). The
  body had no `serviceAccount`, so the server would run as the default Compute Engine account,
  which in many projects has Editor on the whole project.
- **The target project.** `targetProject` was the placeholder `PROJECT_ID`.

## Decision

- The body sets `networkTags` to the machine's planned security group.
- The Google outputs gain `service_account_emails` (tier to email), and the body sets
  `serviceAccount` from it. Outputs from before this change have no such map; the body then
  leaves it out, as before.
- `targetProject` is taken from `network_id` (`projects/<id>/global/networks/...`): the network
  is applied in the project the servers move into, and Migrate to Virtual Machines adds its host
  project as a target project under that ID. A `network_id` naming no project is refused.

## Results

Tests check all three fields and the refusal; OpenTofu validates the new output in both the
classic and `for_each` layouts. The run itself stopped before replication (the AWS source was
never added in Google) and both clouds were cleaned up, so the migration is still unproven.

## Consequences

- A plan of the CMDB sample with the machines excluded creates no load balancer: OpenTofu skips
  the instance group, backend service and forwarding rules that depend on them (KI-135). After
  cutover the servers are adopted (ADR 0091) and the load balancer applied around them.
- The auto-added target project's ID equals the host project's: confirmed on the first real run,
  which also found the clone needs the migration agent granted use of the service account
  (KI-138) and that the source OS must be on Google's list (KI-137). See ADR 0117.
