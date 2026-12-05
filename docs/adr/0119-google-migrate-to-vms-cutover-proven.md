# 0119. Google Migrate to VMs run for real through cutover, with the load balancer and a data disk

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-04

## Context

ADR 0117 ran the Google hand-off up to a test clone of one Ubuntu server. ADR 0118 changed the
hand-off so a load balancer is built around migrated servers after cutover (KI-135) and planned data
disks are not created beside the copied ones (KI-139), without running either. This run tested
them, together with Windows and cutover.

Source: three servers on AWS EC2 in us-east-2, tagged `m2vm-migrate=true`, all `t3.small`:

- `cut-web-01`: Ubuntu 24.04, nginx serving its name, and a 2 GB data disk formatted ext4, labelled
  `data`, mounted at `/data` through `/etc/fstab`, holding a file written on AWS.
- `cut-web-02`: Ubuntu 24.04, nginx serving its name.
- `cut-win-01`: Windows Server 2022.

The plan came from a CSV of the same three servers, with `Disk 1` and `Disk 2` columns for the data
disk, generated for Google us-central1. It put the two web servers behind a target pool with
forwarding rules on 80 and 443.

## What happened

- **Network without the servers.** `exclude.args` left out the three instances, the data disk and
  its attachment. The plan had 13 resources: no instance, no data disk, no target pool or forwarding
  rule. Creating the NAT failed once with a Google internal error after 10 minutes and succeeded on
  retry in 12 seconds.
- **Source.** Adding the AWS source took 7 minutes to reach Active in the API. The inventory listed
  all three servers.
- **Replication.** All three bodies were accepted as written: name, `e2-medium`, subnet, network
  tag and service account. First syncs finished in 22 minutes, in parallel.
- **Cutover.** All three `cutoverJobs` succeeded in 21 minutes, after Google stopped the AWS
  servers. No test clone this time: ADR 0117 proved those.
- **Adoption (KI-135).** `gcp-adopt-migrated.sh` imported the three servers. Its plan was 3 to add
  (target pool, two forwarding rules) and 3 to change in place: three labels, and the access scope
  set to `cloud-platform`, which stops and starts each server. Nothing was replaced or destroyed.
  The apply took about 2 minutes. A plan afterwards showed no changes.

## Results

- **Load balancer.** Both web servers were healthy about a minute after the apply. 40 requests in a
  row to the address all returned 200, split between `cut-web-01` and `cut-web-02`.
- **Data disk (KI-139).** `cut-web-01` has two disks: its 10 GB boot disk and the copied data disk,
  created as 4 GB from the 2 GB source. No empty planned disk was created. The guest mounted
  `/data` from its own `fstab`, and the file written on AWS is there.
- **Windows.** `cut-win-01` booted on Google, the guest agent started, and Windows activated with
  Google's pay-as-you-go licence.
- **Placement.** Every server runs in the planned zone, size, subnet and network tag, under its
  tier's service account, with no external address.
- **Boot disk size.** The plan has 30 GB boot disks; the migrated ones are 10 GB. Because of
  `ignore_changes` (ADR 0118), this caused no change.

## Found

- **KI-140.** The guest agent cannot write to Cloud Logging, because each tier's service account
  has no roles. This affects every generated Google server. It is recorded with a workaround; the
  generator is not changed here.
- **Hand-off message.** "5 machines left to the mover" counted excluded resources, not machines.
  The message now says resources.

## Consequences

- Cutover, Windows, data disks and the load balancer after a mover are proven on Google. Traffic
  between tiers through the planned rules is not.
- KI-133 (Azure pool join) is still not run for real.
