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

### Run for real on Google, 4 Dec 2026

The same three AWS servers as ADR 0119 (two Ubuntu web servers, one with a 2 GB data disk, and
Windows Server 2022). One command, after `gcloud` and `aws` sign-ins:

```bash
handoff/playbook.sh --yes --aws-region us-east-2 --aws-profile iactranslate
```

Every phase ran unattended in 56 minutes:

| Phase | Started | Took |
|---|---|---|
| preflight, network | 20:01 | 1 minute: 17 resources, the telemetry bindings of ADR 0120 included |
| prepare | 20:01 | seconds |
| source | 20:01 | 5 minutes: servers tagged, limited user and key made, source Active |
| replicate | 20:07 | 19 minutes |
| test | 20:25 | 4 minutes: three clones checked, then deleted |
| cutover | 20:30 | 22 minutes |
| adopt | 20:52 | 2 minutes: 3 added, 3 changed in place, nothing replaced |
| finalize | 20:54 | 2 minutes: migrations closed, source deleted, AWS user and key deleted |

Afterwards:

- The load balancer answered 30 requests out of 30, 15 from each web server.
- `/data` on `cut-web-01` mounted from the copied disk. No empty planned disk was created.
- Windows activated. Its serial log had no "logEntries.create denied", so KI-140 is fixed on a
  real server.
- A plan afterwards showed no changes. `--list` showed every phase done.
- `handoff/playbook.sh --yes cleanup-trial` then destroyed all 23 resources in the state, the
  adopted servers and load balancer included, in 2 minutes. Nothing was left in the Google project
  but its default network.

One fix came out of the run, before any phase started. OpenTofu's Google provider found no
credentials without a second, application-default sign-in. The playbook now passes it a fresh
token from your `gcloud` sign-in on every call, so one sign-in is enough and a run longer than an
hour doesn't fail.

### Run for real on AWS, 4 Dec 2026, up to replication

Two Ubuntu 22.04 servers on Google Compute Engine stood in for an on-premises estate, one with a
2 GB data disk, reached over ssh. The AWS project is on the Free plan, so the run stopped at
replication: MGN's test and cutover launches need a Paid plan (KI-123).

```bash
handoff/playbook.sh --yes --profile iactranslate --hosts hosts preflight network mgn-setup import agents replicate
```

| Phase | Took | Result |
|---|---|---|
| network | 3 minutes | 17 resources, no servers; hand-off written |
| mgn-setup | 1 minute | six service roles and the replication template made, MGN answering (KI-121) |
| import | 15 seconds | both servers imported with the planned type, subnet and security group |
| agents | 35 minutes | agent installed over ssh on each; each joined its imported server, data disk included |
| replicate | 22 minutes | both `READY_FOR_TEST`, replicating continuously |

Three things broke, and are fixed, each with a fake-tools test that fails on the old playbook:

- OpenTofu found no credentials: an `aws login` session isn't one it can read. The playbook now
  gives it short-lived keys from the CLI on every call, in a subshell's environment only.
- `mgn-setup` stopped at KI-121, as the hand run did. It now makes MGN's six service roles itself,
  then the replication template, and only then waits for MGN, which doesn't answer before it.
- The import wait never ended: `start-import` answers with `importTask`, not `import`, so the
  playbook waited on an empty ID. Fixed.

Cleanup found KI-141: `cleanup-trial` before `finalize` leaves MGN's pieces behind. They were
removed by hand, then `cleanup-trial` destroyed the network (21 resources).
`cleanup-trial` now removes them itself, first, for this project only (KI-141). That is checked
against fake tools, not yet on a real account.

## Consequences

- The Google playbook is proven for an AWS source, cleanup-trial included.
- These calls are written from the APIs' documentation and have never been made:
  - Azure: `testFailover`, `testFailoverCleanup`, `unplannedFailover`, `failoverCommit` and
    `remove`.
  - AWS: test, cutover and finalize (they need a Paid plan, KI-123). Agents over ssh and
    replication are proven.
- Adoption into OpenTofu after cutover is automatic on Google only. AWS points to MOP-AWS-ADOPT.
  Azure servers stay outside the state.
