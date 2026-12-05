# 0121. Migration playbooks: the whole server move after one sign-in

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-04

## Context

The deploy runbooks for the three server movers (MOP-AWS-MGN, MOP-AZ-MIGRATE, MOP-GCP-M2VM) are 10
to 12 steps each. The real runs (ADR 0113, 0114, 0117, 0119) were done by hand, step by step:
sign in to each cloud, apply the network, write the hand-off, create the source, replicate, wait,
test, cut over, adopt, clean up. Users asked for one command that does all of it after they sign in.

## Decision

`iactranslate handoff <project>` also writes `handoff/playbook.sh`, a bash playbook for the
project's target cloud. It runs the runbook in phases:

| Target | Phases |
|---|---|
| Google (Migrate to VMs) | preflight, network, prepare, source, replicate, test, cutover, adopt, finalize |
| Azure (Azure Migrate) | preflight, network, appliance, replicate, test, cutover, finalize |
| AWS (MGN) | preflight, network, mgn-setup, import, agents, replicate, test, cutover, finalize |

Every target also has `cleanup-trial`, run only when named.

- **One sign-in.** You sign in to each cloud involved with its own CLI first (`gcloud auth login`,
  `az login`, `aws login`). The playbook only uses those sign-ins; it never asks for a password.
- **Resumable.** A finished phase is recorded in `handoff/.playbook-done` and skipped next time.
  Waits have time limits and say to run again. Settings such as `--aws-region` are remembered.
- **Stops before changes.** It asks before applying the network, before cutover and before any
  deletion, unless run with `--yes`. Without a terminal and without `--yes` it stops instead of
  going on. Plans that would replace or destroy are refused, as in ADR 0118.
- **Keys.** Where one cloud needs a key for another (Google reading AWS servers; MGN's agent), the
  playbook makes an identity limited to the documented policy, and pipes the key from the cloud
  that issues it to the one that needs it. It is never written to disk, put in shell history or
  passed on your own command lines. `finalize` deletes the identities it made. The MGN agent
  installer still receives its one-hour session key as arguments on the source server (KI-122).
- **What stays manual**, because it can't be done from the target cloud's API:
  - Azure: the replication appliance, which is installed on the source side and registered in a
    browser. The appliance phase prints the steps and waits until Azure sees it and every server.
  - Google: Azure and VMware sources, which are added in the console. Then
    `--source existing --source-id <id>`.
  - AWS: Windows sources, and any source when `--source manual`. The agent is installed by hand
    and the playbook waits for it. MGN's own service roles, if missing, as KI-121.
- **Plain bash over each cloud's CLI**, not Ansible or Terraform. The movers' APIs are reached
  through their CLIs or REST anyway, and bash runs wherever the network was applied from. The
  scripts live in `src/iactranslate/playbooks/`; Python adds a header with the project's machines.

## Results

- All three playbooks pass `bash -n`, and `--help` and `--list` work.
- Against fake cloud tools, the Google playbook ran preflight, network, prepare, source and
  replicate:
  - It applied the network and wrote the hand-off.
  - It tagged the AWS servers, made the limited user, and created the source.
  - It created one migrating VM per server with its AWS ID, and started replication.
  - The AWS secret key appeared in no command line, only in the request body sent to Google.
  - A second run skipped the finished phases and kept the region setting.

## Consequences

- Not run on a real cloud yet. The Google steps are the ones run by hand in ADR 0119.
- These calls are written from the APIs' documentation and have never been made:
  - Azure: `testFailover`, `testFailoverCleanup`, `unplannedFailover`, `failoverCommit` and
    `remove`.
  - AWS: the steps after the import (agents over ssh, test, cutover, finalize).
- Adoption into OpenTofu after cutover is automatic on Google only. AWS points to MOP-AWS-ADOPT.
  Azure servers stay outside the state.
