# 0114. The Azure Migrate hand-off, run for real

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-12-01

## Context

ADR 0111 gave Azure a hand-off script, `azure-migrate-replicate.ps1`: one
`New-AzMigrateServerReplication` per server, written from Microsoft's documentation and checked
only by tests. This run tried it end to end. The source was a stand-in "on-premises" server
outside Azure: Red Hat Enterprise Linux 9.7 on a Google Compute Engine e2-small. The target was
iactranslate's Azure network in westus2, on a Free Trial subscription.

## What the run showed

**The PowerShell script could never work for this server.** With Az.Migrate 3.2.0,
`Get-AzMigrateDiscoveredServer -SourceMachineType Physical` is refused: the parameter accepts
`VMware` or `HyperV` only, and `New-AzMigrateServerReplication -InputObject` takes a VMware
machine. Physical servers and VMs in AWS or Google migrate through Azure Migrate's replication
appliance (agent-based, Site Recovery's `InMageRcm`), which the module doesn't cover (KI-124).

**What works is the Site Recovery API the portal itself calls**: one `InMageRcm` replicated item
per server, which takes the planned size, resource group, network and subnet.

## Decision

`iactranslate handoff` now writes, for Azure:

- `handoff/azure-replicate/<vm>.json`: the replicated item for each server, with the planned
  `targetVmSize`, `targetResourceGroupId`, `targetNetworkId`, `targetSubnetName` and
  `targetVmName` from the outputs.
- `handoff/azure-replicate.sh <migrate-rg> <vault> <credential> [--dry-run | --attach-nsg]`,
  which looks up the rest live with `az`: the vault's `InMageRcm` fabric and container, the
  policy the appliance's set-up maps to Azure, a healthy process server, each discovered server
  by name, and the appliance credential by name. Then it creates the replicated items.
- The vault needs a managed identity on the replication cache: the project's storage account
  refuses key-based access, so without it replication fails with error 28176. The script gives
  the vault a system-assigned identity and grants it Contributor and Storage Blob Data
  Contributor on that account only. New grants take a few minutes to apply, so it then waits
  five minutes (KI-130).
- `--attach-nsg`, run after a test migration or cutover, puts each migrated server's network
  interface in its planned security group. Site Recovery creates its own interfaces, with no
  security group, and its replication input has no field for one (KI-132). The planned
  interface and its group link are now left out of the network apply too, so none sit unused.
- A new output, `security_group_ids`, gives the script each group's ID.
- `azure-migrate-replicate.ps1` stays, for VMware VMs only, and now says so and asks for
  `-SourceMachineType VMware`.

## Results

| Step | Result |
|---|---|
| Network without the machine | Applied: 15 resources (13 with the new exclusions), no VM |
| Replication appliance on Google (Windows Server 2022, 16 vCPU, 16 GB, 80 + 620 GB) | Installed, registered, process server healthy, after the fixes in KI-125 to KI-129 |
| Source discovered | `azmig-src-01`, RHEL 9, one 20 GB disk, validated over SSH |
| `azure-replicate.sh --dry-run` | Every live lookup matched the body that worked |
| `azure-replicate.sh` | Replicated item created; Mobility agent 9.67.7849.1 pushed to the source; first copy done; state `Protected`, health Normal |
| Test migration | Succeeded: `azmig-src-01-test`, `Standard_D2as_v5`, subnet `azmig-private-0`, private IP only, booted into Linux |
| `azure-replicate.sh --attach-nsg` | The test VM's interface put in `azmig-app-nsg` |
| Clean-up | Test VM, replication, container mappings, fabrics, both resource groups; Google VMs, disks and firewall rules |

The run cost about $5 on Google and cents of Azure credit.

## Not proven, and why

- **Networking inside the migrated guest.** It booted, but Google's RHEL image has no Azure VM
  agent, so run-command couldn't reach it, and the serial log was filled by Google's guest agent
  failing every few seconds (KI-131). Install `WALinuxAgent` and remove Google's guest
  environment on the source before replicating.
- **Load-balanced servers.** Site Recovery's interfaces aren't in the planned backend pool either;
  `--attach-nsg` does not add them (KI-133).
- **Windows sources and cutover.** Only a Linux server and a test migration were run.
- **Google Migrate to Virtual Machines.** Still written from its documentation only (ADR 0111).

## Consequences

- Physical servers and VMs from AWS or Google can now be handed to Azure Migrate. Before, the
  generated script failed at its first line for them.
- Azure Migrate's own set-up needs several manual steps no script can take: the device-code sign-in
  (blocked by security defaults, KI-127), the appliance's 8 physical cores (KI-125), and its
  restart during install (KI-126). MOP-AZ-MIGRATE lists them in order.
