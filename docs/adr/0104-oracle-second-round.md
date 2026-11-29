# 0104. Oracle, second round: data volumes of 50 GB, machines across availability domains

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-28

## Context

The first Oracle deployment (ADR 0103) left untested: an internal load balancer,
data disks, more than one availability domain, and the `for_each` layout. Every
machine was also placed in the first availability domain, so the two machines
behind a load balancer could go down together.

The second estate was five machines from an RVTools workbook: two Ubuntu web
machines behind the public load balancer, a Windows Server 2022 and a Red Hat 9
application machine behind an internal load balancer on 8080, and an Ubuntu
database machine. Three data disks of 10, 50 and 20 GB. 49 resources, same
trial tenancy, in a compartment of its own.

## Decision

- **Machines are spread across availability domains,** each taking the domain
  that matches its subnet's index (`element()` wraps it in a region with fewer).
  A machine made before this stays where it is: `availability_domain` is in
  `ignore_changes`, so an existing deployment is not replaced.
- **A data volume is made in its machine's domain** (it read the first domain
  before, which would have failed once machines moved).
- **Data disks under 50 GB are planned at 50 GB on Oracle,** priced as such, with
  a note in the machine's reason. Found applying:
  `400-InvalidParameter, The requested volumeSize 10 GB is not supported. It should be between 50 GB and 32768 GB.`
  (KI-101).

## Results

| Check | Result |
|---|---|
| First apply | The 10 and 20 GB volumes refused (KI-101); everything else made |
| After the fix | All 49 resources; second plan: No changes |
| Availability domains | Machines in domains 1 and 2, alternating; each volume in its machine's |
| Data volumes | Three of 50 GB, attached; the database machine saw its boot disk and two 50 GB disks |
| Public load balancer | Served from both web machines |
| Internal load balancer | Private address only; both web machines reached both application machines through it, Windows (IIS on 8080) and Oracle Linux |
| Out through NAT | The database machine fetched a page |
| Switch to `for_each` against the live state | 11 moved, 0 to add, change or destroy; plan again: No changes |
| A machine's domain changed in the configuration | No changes: not replaced |
| Destroy | 49 destroyed; every resource type listed empty, console captures deleted, the compartment deleted |

Test scripts (web servers, firewall ports, console output) were added by hand to
a copy of the generated code and are not part of it. No Windows password was
created or read.

## Consequences

- Oracle estimates rise slightly where data disks are under 50 GB.
- An existing deployment keeps every machine in the first domain; to spread one,
  replace it on purpose (`terraform apply -replace=<address>`).
- Still not proven on Oracle: port 443 (nothing listened on it), remote state, and
  regions with a single availability domain (the wrap is `element()`'s).
