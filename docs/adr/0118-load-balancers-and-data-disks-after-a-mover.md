# 0118. Load balancers and data disks when a server mover creates the machines

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-04

## Context

The hand-off (ADR 0111) builds the network with `tofu apply $(cat handoff/exclude.args)`, which
leaves out every machine because the cloud's mover creates it. Three things were left broken:

- **Azure (KI-133).** The load balancer, its pool, probes and rules are built, since none of them
  refers to a machine. But the pool link refers to the planned network interface, which is left out
  because Site Recovery makes its own. A migrated server never joined its pool.
- **Google (KI-135).** The target pool and the internal load balancer's instance group list their
  machines, so OpenTofu skipped them and everything built on them: no load balancer at all.
- **Data disks on Google and Azure (KI-139).** A planned data disk doesn't refer to its machine, so
  the network apply created it empty, while the mover copied the server's own disks. AWS was
  spared: its volumes take the machine's availability zone, so they were skipped with it.

## Decision

- **Azure:** the network outputs gain `lb_backend_pool_ids`. Each replication body of a
  load-balanced server carries its pool, and `azure-replicate.sh --attach-nsg`, already run after a
  test migration and after cutover, also puts the cutover server's interface in that pool. A test
  server (`<name>-test`) gets its security group but stays out of the pool, so it never takes
  production traffic.
- **Google:** after cutover the servers are adopted into OpenTofu, and the rest of the plan is built
  around them. `handoff/gcp-adopt-migrated.sh` imports each migrated server into the address the
  project gives it, plans with the data disks still left out, and saves the plan. It applies
  nothing, and it stops if the plan would replace or destroy anything. To make that adoption
  possible:
  - each body's `vmName` is now the name the generated Terraform gives the machine, not its
    resource label, so the import lands on a matching configuration;
  - the boot disk's size joins its image in `ignore_changes`. A migrated server keeps its source
    disk's size, and Google can only set that size at creation: a difference would otherwise
    replace the server.
- **Data disks:** `exclude.args` also leaves out each machine's data disks and their attachments, on
  every cloud.

Adoption rather than rewriting the load balancer: the load balancer stays in the project's code,
and the migrated servers end up managed like servers the project built itself.

## Consequences

- Not run for real. Proving it needs a migration with two load-balanced servers on each cloud.
- On Google, adoption may still show in-place changes: labels, metadata, and the planned service
  account scopes. Some of them stop and start the server (`allow_stopping_for_update`), so apply
  the adoption plan in the cutover window. The script prints the plan for review first.
- Existing Google projects: the new `ignore_changes` entry changes no resource, so the next plan
  has no changes. Regenerate the hand-off to get the new names and script.
- Azure: projects generated before this have no `lb_backend_pool_ids` output. The hand-off refuses
  a load-balanced server without it, so regenerate the project and apply again; nothing is replaced.
