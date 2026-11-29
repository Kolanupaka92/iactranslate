"""Cloud-inventory source — an existing AWS/Azure fleet export (re-platform / cross-cloud).

Cloud exports usually list an instance *type* (e.g. m5.xlarge, Standard_D4as_v5)
rather than vCPU/memory. We recover the specs by looking the type up in the
existing target catalogs (`targets/aws`, `targets/azure`) — so a company already
in one cloud can be re-sized and translated for any other, unbiased.

A real Azure report (ADR 0108) showed three things the first version missed:

- **Disks as rows of their own** (`ResourceType` `Microsoft.Compute/disks`, or an
  `OSOrDataDisk` value), each naming its machine (`attachedToVM`). They were read
  as machines: 14 workloads for 5 VMs. They are now that machine's disks.
- **Sizes the catalog doesn't sell** (`Standard_D2as_v4`, `Standard_B2ms`,
  `Standard_D2s_v3`), which became 1 vCPU / 1 GiB with nothing said. Azure and
  AWS names say their size; they are now read from the name, and a machine
  whose size can't be read at all is left out and named, not invented.
- The OS in `OsType`.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from .._columns import cell, find_column
from ..base import RawRecord, any_header_contains, headers, is_csv, is_xlsx, read_csv_bounded, read_excel_bounded

# GiB per vCPU by family, for sizes the catalogs don't carry.
_AZURE_GIB_PER_VCPU = {"A": 2.0, "D": 4.0, "E": 8.0, "F": 2.0, "L": 8.0, "M": 28.0, "N": 7.0}
_AZURE_B = {"B1ls": (1, 0.5), "B1s": (1, 1.0), "B1ms": (1, 2.0), "B2s": (2, 4.0), "B2ms": (2, 8.0),
            "B2ts": (2, 1.0), "B2ls": (2, 4.0), "B2ats": (2, 1.0), "B2als": (2, 4.0), "B2as": (2, 8.0),
            "B4ms": (4, 16.0), "B4ls": (4, 8.0), "B4as": (4, 16.0), "B8ms": (8, 32.0), "B8ls": (8, 16.0),
            "B8as": (8, 32.0), "B12ms": (12, 48.0), "B16ms": (16, 64.0), "B16ls": (16, 32.0),
            "B16as": (16, 64.0), "B20ms": (20, 80.0), "B32ls": (32, 64.0), "B32as": (32, 128.0)}
_AWS_GIB_PER_VCPU = {"m": 4.0, "c": 2.0, "r": 8.0, "x": 16.0, "z": 8.0, "i": 8.0, "d": 8.0}
_AWS_SIZE_VCPU = {"medium": 1, "large": 2, "xlarge": 4}


def size_from_name(name: str) -> Optional[Tuple[int, float]]:
    """(vCPU, GiB) from an Azure or AWS size name, or None if it can't be read."""
    name = name.strip()
    m = re.fullmatch(r"(?:Standard_|Basic_)?(B\d+[a-z]*)(?:_v\d+)?", name, re.I)
    if m:
        key = next((k for k in _AZURE_B if k.lower() == m.group(1).lower()), None)
        return _AZURE_B.get(key) if key else None
    m = re.fullmatch(r"(?:Standard_)?([ADEFLMN])(\d+)(?:-\d+)?([a-z]*)(?:_v(\d+))?", name, re.I)
    if m:
        family, vcpu = m.group(1).upper(), int(m.group(2))
        per = _AZURE_GIB_PER_VCPU[family]
        if family == "D" and (m.group(4) or "1") in ("1", "2") and "a" not in m.group(3).lower():
            per = 3.5  # Dv2 / DSv2
        return vcpu, vcpu * per
    m = re.fullmatch(r"([mcrxzid])(\d+)([a-z-]*)\.(\d*)(medium|large|xlarge|metal)", name, re.I)
    if m and m.group(5).lower() != "metal":
        mult = int(m.group(4) or 1)
        base = _AWS_SIZE_VCPU[m.group(5).lower()]
        vcpu = base * mult if m.group(5).lower() == "xlarge" else base
        return vcpu, vcpu * _AWS_GIB_PER_VCPU[m.group(1).lower()]
    return None


def _is_disk_row(row, type_col, kind_col) -> bool:
    rtype = str(cell(row, type_col) or "").lower()
    kind = str(cell(row, kind_col) or "").lower()
    return rtype.endswith("/disks") or "disk" in kind


class CloudSource:
    name = "cloud"
    label = "Cloud inventory (existing AWS / Azure fleet)"
    source_platform = "cloud"

    def detect(self, path: str) -> float:
        if not (is_csv(path) or is_xlsx(path)):
            return 0.0
        hdrs = headers(path)
        if any_header_contains(hdrs, ["instancetype", "instance type", "vmsize", "vm size"]):
            return 0.8
        return 0.0

    def parse(self, path: str, column_map: Optional[Dict[str, str]] = None) -> List[RawRecord]:
        # Imported lazily to avoid any import-time coupling to the target registry.
        from ...targets import get_target

        aws = get_target("aws")
        azure = get_target("azure")

        df = read_csv_bounded(path) if is_csv(path) else read_excel_bounded(path)
        if df.empty:
            return []

        name_col = find_column(df, ["Name", "Instance Name", "InstanceId", "VM Name", "Hostname"])
        type_col = find_column(df, ["InstanceType", "Instance Type", "VMSize", "VM Size", "Size"])
        os_col = find_column(df, ["Platform", "OperatingSystem", "OsType", "OS Type", "OS", "Image"])
        cpu_col = find_column(df, ["vCPUs", "vCPU", "CPUs", "Cores"])
        mem_col = find_column(df, ["Memory GiB", "MemoryGB", "RAM GB", "Memory"])
        disk_col = find_column(df, ["VolumeSize", "Disk GB", "Storage GB", "RootVolumeGB", "diskSize", "Disk Size"])
        # Brownfield: an existing resource id lets us emit Terraform import blocks.
        id_col = find_column(df, ["InstanceId", "Instance ID", "ResourceId", "Resource ID", "VM ID"])
        rtype_col = find_column(df, ["ResourceType", "Resource Type", "Type"])
        kind_col = find_column(df, ["OSOrDataDisk", "Disk Role"])
        owner_col = find_column(df, ["attachedToVM", "ManagedBy", "Attached To", "VM"])

        machines: Dict[str, RawRecord] = {}
        disks: Dict[str, List[Tuple[int, float]]] = {}
        for _, row in df.iterrows():
            name = cell(row, name_col)
            if name is None or not str(name).strip():
                continue
            if (rtype_col or kind_col) and _is_disk_row(row, rtype_col, kind_col):
                owner, size = cell(row, owner_col), cell(row, disk_col)
                if owner is not None and size is not None:
                    is_os = "os" in str(cell(row, kind_col) or "").lower()
                    disks.setdefault(str(owner).strip(), []).append((0 if is_os else 1, float(size)))
                continue

            rec: RawRecord = {"name": str(name).strip(), "os": cell(row, os_col)}
            ext_id = cell(row, id_col)
            if ext_id is not None and str(ext_id).strip():
                rec["external_id"] = str(ext_id).strip()

            itype = cell(row, type_col)
            itype = str(itype).strip() if itype is not None else None
            spec = (aws.spec_of(itype) or azure.spec_of(itype)) if itype else None
            known = (spec.vcpu, spec.memory_gib) if spec else (size_from_name(itype) if itype else None)
            if known is not None:
                rec["cpus"], rec["memory_value"], rec["memory_unit"] = known[0], known[1], "gib"
            elif cell(row, cpu_col) is not None:
                # Fall back to explicit vCPU/memory columns if the type is unknown.
                rec["cpus"] = cell(row, cpu_col)
                gib = cell(row, mem_col)
                if gib is not None:
                    rec["memory_value"], rec["memory_unit"] = gib, "gib"
            else:
                rec["exclude"] = "unknown size"
                rec["size"] = itype

            disk = cell(row, disk_col)
            if disk is not None:
                rec["disk_value"], rec["disk_unit"] = disk, "gib"
            machines[rec["name"]] = rec

        for owner, found in disks.items():
            rec = machines.get(owner)
            if rec is not None:
                rec.pop("disk_value", None)
                rec["disks_mib"] = [gib * 1024 for _, gib in sorted(found, key=lambda d: d[0])]
        return list(machines.values())
