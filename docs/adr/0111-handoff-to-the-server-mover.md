# 0111. Hand-off to the cloud's own server mover

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

The scorecard's largest gap: iactranslate plans the target and writes its
infrastructure, but does not move servers, which is what customers pay most for.
Each hyperscaler has a free, mature mover: AWS Application Migration Service
(MGN), Azure Migrate, Google Migrate to Virtual Machines. Building replication
would compete with them for years. Handing them iactranslate's decisions does not.

## Decision

`iactranslate handoff <project>` reads the generated project's `graph.json`
(each machine's size, subnet and security group) and `waves.json`, and:

1. **Without `--outputs`**, writes `handoff/exclude.args`: OpenTofu `-exclude`
   arguments for every machine, so `tofu apply $(cat handoff/exclude.args)`
   creates the network, security, load balancers and NAT, and leaves the
   machines to the mover. Both layouts (classic and `for_each`).
2. **With `--outputs`** (`terraform output -json` of that apply), writes the
   mover's own input with the real IDs:
   - **AWS:** `handoff/mgn-import.csv`, MGN's import format, columns from its
     import parameters page: `mgn:wave:name`, `mgn:app:name`,
     `mgn:server:user-provided-id`, `mgn:server:platform`,
     `mgn:launch:instance-type`, `mgn:launch:nic:0:subnet-id`,
     `mgn:launch:nic:0:security-group-id:0`, `mgn:launch:operating-system-licensing`,
     `mgn:launch:boot-mode`, `mgn:launch:tag:instance:*`.
   - **Azure:** `handoff/azure-migrate-replicate.ps1`, one
     `New-AzMigrateServerReplication` per discovered server, with
     `-TargetVMSize`, `-TargetResourceGroupId`, `-TargetNetworkId`,
     `-TargetSubnetName`, `-TargetVMName`, `-LicenseType`.
   - **Google:** `handoff/migrating-vms/<vm>.json`, a `computeEngineTargetDefaults`
     body per server for the VM Migration API (`vmName`, `machineType`,
     `networkInterfaces`, `diskType`, `licenseType`).

New outputs carry the IDs the movers need: `security_group_ids` (AWS),
`resource_group_id` and `subnet_names` (Azure). Outputs from before the network is
applied are refused with what to do. Oracle, DigitalOcean and the on-premises
targets have no hand-off.

## Results

Tests generate a project per cloud and check each mover file carries the planned
size, subnet, security group, platform, licence and wave. OpenTofu accepts the
`-exclude` arguments (a plan stopped only at missing credentials).

## Consequences

- **AWS MGN run for real up to the test launch (ADR 0113)**. **Azure Migrate run for
  real up to a test migration (ADR 0114)**: the PowerShell script above works for VMware
  only, so physical and other-cloud servers now get `azure-replicate.sh`. Google's body now
  carries the plan's firewall tag, service account and project (ADR 0115); **Google Migrate to
  VMs run for real up to a test clone (ADR 0117)**.
- MGN requires the source server's IP address or FQDN on a server row; the import
  matches by `mgn:server:user-provided-id`, the inventory name, and the replication
  agent supplies the address.
- Google's `targetProject` is the project in `network_id` (ADR 0115).
- After cutover, the migrated servers can be adopted into Terraform with the
  brownfield path (ADR 0091).
