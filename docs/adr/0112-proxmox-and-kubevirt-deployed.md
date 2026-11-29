# 0112. Proxmox VE and KubeVirt deployed for real

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

Proxmox VE and Kubernetes (KubeVirt) were two of the targets never deployed. Both
need hardware virtualization, so each ran on a Google Compute Engine VM with
nested virtualization: Proxmox VE 8.4.21 on Debian 12 (n2-standard-8), and k3s
1.37 with KubeVirt v1.10.0 and CDI v1.66.1 on Ubuntu 22.04 (n2-standard-4). The
estate was three 1 vCPU / 1 GiB Ubuntu machines: two web, one app.

## What failed, and the fixes

| Seen | Cause | Fix |
|---|---|---|
| Proxmox firewall `disabled/running`; a web VM answered SSH and ping | The firewall is off for the datacenter and each VM on a fresh install; the code turned on neither | Each VM's firewall on (input DROP); the datacenter's on (input ACCEPT: host access unchanged) (KI-117) |
| 1 GiB VMs created with 4,096 MB | The on-premises size grid started at 1 x 4 | Small shapes 1x1, 1x2, 2x2, 2x4 (KI-118) |
| `spec.running is deprecated` | KubeVirt v1.10 | `runStrategy: Always` (KI-119) |
| "Boot disk raised from 8 to 30 GiB: this image needs at least 10 GiB" | The reason named the image's minimum, not the tool's 30 GiB one | It names the rule that set the size |

## Results

| Check | Proxmox | KubeVirt |
|---|---|---|
| Apply as generated | 8 resources: 3 VMs cloned from a template, 2 firewall groups, 3 rule sets | 3 VMs, 2 services, 2 network policies |
| Machines | Running; the guest agent reported the planned static address on the planned VLAN | `Running`; DataVolumes `Succeeded`, 30 GiB volumes bound |
| Plan again / re-apply | No changes | Re-applied with the fix: no warning, no restart |
| Routing | VLAN gateway reachable from every VM | The load-balancer service reached both web VMs, the app service the app VM |
| Firewall, after the fix | Enabled; SSH and ping blocked, port 80 (allowed) open; host API 200; added in place | Policies created, matched by each VM pod's group label |
| Destroy | 12 destroyed; the datacenter firewall left on, by design | Host deleted |

The Google project ended with no instances, disks, addresses or snapshots; the
hosts ran 45 minutes, well under $1.

## Not proven, and why

- **Outbound internet from the Proxmox VMs.** On the nested test host, NAT on the
  VM bridge never matched (the rule's counter stayed at 0); a real Proxmox site
  routes its own VLANs. The generated gateways were right.
- **An OS booting under KubeVirt.** The generated root disks are blank by design:
  the migrated disk image is imported into them with CDI.
- Test-host only, not product findings: Google's Debian image pulled in `grub-pc`
  on a UEFI host; `ifupdown2` failed its lock without `/run/network`; Google's agent
  resets the hostname, so the node keeps the instance's name.

## Consequences

- An existing Proxmox deployment gains its firewall on the next apply: traffic its
  groups do not allow stops. Read the plan.
- Small on-premises VMs keep their memory; Nutanix plans change the same way.
- Nutanix AHV is now the one target never deployed.
