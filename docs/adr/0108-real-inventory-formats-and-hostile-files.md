# 0108. Real inventory formats, and hostile inventory files

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

Only RVTools had been read from real exports (ADR 0102). Six public files in the
formats migration teams use were read next, kept out of the repository:

| File | Format | Path |
|---|---|---|
| Microsoft training lab, a migration lab | Azure Migrate import | generic |
| Two Google labs | Google Migration Center `vmInfo` | generic |
| A course repository | AWS Application Discovery Service import | generic |
| A PowerShell sample's output | Azure VM-and-disk report | cloud |

No public real Hyper-V `Get-VM` export or `kubectl` output was found; those two
sources are still unproven on real data.

Every one was misread (KI-111, KI-112). Separately, an inventory is untrusted: its
text becomes code, documents and spreadsheets someone opens.

## Decision

**Generic source: headers are matched on words.** A header is split into words
(camelCase, dots, `*`, a byte order mark, "(optional)"); a synonym matches only as
whole words. The unit is the header's (MB, MiB, GB, GiB, TB). A column measuring
use or traffic (used, read, per second, ops, average) is never an allocation.
Numbered `Disk N size` columns are the disk list. Peak use is preferred over the
average, logical cores over cores, and an OS version in its own column is joined
to the name. Detection keeps the header's case.

**Cloud source.** Disk rows (`ResourceType` ending in `/disks`, or an
`OSOrDataDisk` value) are their machine's disks, the OS disk first. Azure and AWS
size names are decoded when the catalog lacks them (`Standard_D2as_v4` is 2 vCPU,
8 GiB). A size that can't be read leaves the machine out, named, instead of
becoming 1 vCPU / 1 GiB.

**Checks.** More than 128 GiB per vCPU is called a unit error (KI-113); the file is
not changed. Oracle Linux takes a Red Hat compatible image and is not Oracle
Database (KI-114).

**Hostile files.**

- The one name cleaner that every renderer reads from (ADR 0002) now also replaces
  `[`, `]`, `|` and `://`, and drops a leading `=`, `+` or `@`. A name had become a
  clickable phishing link in the README (KI-115). A hostile inventory through every
  target and renderer added no resource, provisioner, live interpolation or code;
  the CSV backlogs had no formula cell; no markup reached the HTML or the SVG.
- An `.xlsx` is checked before anything opens it: a zip, at most 100 times
  expansion per part, 512 MB and 10,000 parts in all (KI-116). Real RVTools exports
  expand 10 to 12 times.
- Already in place and confirmed: allowed types, the upload size limit, the row
  cap before reading, `defusedxml` for the spreadsheet XML, and an upload never
  included in the download (macros in an `.xlsm` are never run and never served).

## Results

| File | Before | After |
|---|---|---|
| Azure Migrate (10 servers) | 4,096 GiB each; one disk of the space in use | 4 vCPU, 4 GiB, both 128 GB disks, peak use |
| Google Migration Center (6) | 1 vCPU, no OS | 4 to 16 vCPU, OS and version, disks to 4 TB |
| Google lab (19) | Detected as RVTools, 0 workloads | Read; the MiB-in-GiB column flagged on all 19 |
| AWS Discovery (1) | OS a UUID, 12,000 GiB, a disk from I/O | 16 vCPU, 11.7 GiB, peak use 98% CPU, 50% memory |
| Azure report (5 VMs) | 14 machines of 1 vCPU / 1 GiB | 5 machines, 2 vCPU / 8 GiB, disks attached |

## Consequences

- Estimates from these formats change, most by a lot: they were wrong.
- A machine whose name holds `[`, `]`, `|` or `://` is renamed by the cleaner, and
  Terraform replaces a renamed machine; real hostnames hold none of them.
- Hyper-V and Kubernetes still need a real export to be proven.
