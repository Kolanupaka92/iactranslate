"""Generic "bring-your-own-inventory" source — the universal ingest path.

Reads *any* company's CSV/XLSX (ServiceNow/Device42/Lansweeper CMDB export,
Azure Migrate, Google Migration Center and AWS Application Discovery import
files, a hand-rolled spreadsheet). With no configuration it finds the canonical
fields itself; with an explicit `column_map` it maps arbitrary headers to them.

Canonical fields a column_map may set:
    name, cpu, memory_gib | memory_mib, disk_gib | disk_mib, os, network, ip, cluster

**Headers are matched on words, not characters** (ADR 0108). Each header is
split into words (camelCase, dots, `*`, a byte order mark and "(optional)"
handled), and a synonym matches only as whole words in a row. Matching on
characters read Google Migration Center's `HostingLocation` and AWS's `SMBiosId`
as the operating system, `Memory (In MB)` as GiB, and its I/O columns as disks.
The unit comes from the header (MB, MiB, GB, GiB, TB); a column that counts
use or traffic (used, read, per second, ops) is never an allocation.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple

from .._columns import cell, find_column
from ..base import RawRecord, is_csv, is_xlsx, raw_headers, read_csv_bounded, read_excel_bounded

# --- words of a header ---------------------------------------------------------------


def words(header: object) -> Tuple[str, ...]:
    """`*Memory (In MB)` -> (memory, in, mb); `AllocatedProcessorCoreCount` ->
    (allocated, processor, core, count); `RAM.TotalSizeInMB` -> (ram, total, size, in, mb)."""
    text = str(header).replace("﻿", "").replace("(optional)", " ")
    # `MemoryGiB`: keep GiB whole, or the split below makes it "Gi B" (bytes).
    text = re.sub(r"(KiB|MiB|GiB|TiB)", lambda m: f" {m.group(1).lower()} ", text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    return tuple(w for w in re.split(r"[^a-z0-9%]+", text.lower()) if w)


def _has(ws: Sequence[str], phrase: str) -> bool:
    p = tuple(phrase.split())
    return any(tuple(ws[i:i + len(p)]) == p for i in range(len(ws) - len(p) + 1))


_UNITS = {"b": "bytes", "bytes": "bytes", "kb": "kib", "kib": "kib", "mb": "mib", "mib": "mib",
          "gb": "gib", "gib": "gib", "tb": "tib", "tib": "tib"}
_TO_GIB = {"bytes": 1 / 1024 ** 3, "kib": 1 / 1024 ** 2, "mib": 1 / 1024, "gib": 1.0, "tib": 1024.0}


def unit_of(ws: Sequence[str], default: str = "gib") -> str:
    return next((_UNITS[w] for w in ws if w in _UNITS), default)


# Words that make a column a measure of use or traffic, never an allocation.
_NOT_ALLOCATION = {"used", "use", "usage", "utilization", "util", "pct", "percent", "percentage", "%",
                   "avg", "average", "max", "peak", "min", "free", "available", "read", "write", "reads",
                   "writes", "throughput", "ops", "per", "second", "iops", "latency", "queue", "ready",
                   "mhz", "ghz", "speed", "number", "count", "type", "id", "sku", "caching", "name"}

# Field -> (synonym phrases, most specific first; words that rule a header out).
_FIELDS: Dict[str, Tuple[List[str], set]] = {
    "name": (["server name", "machine name", "host name", "hostname", "vm name", "ci name", "device name",
              "computer name", "display name", "name", "host", "vm", "server", "device", "asset", "system"],
             {"os", "operating", "resource", "group", "subscription", "publisher", "cluster", "network",
              "image", "disk", "type", "id"}),
    "cpu": (["vcpus", "vcpu", "logical cores", "logical processors", "logical processor count",
             "virtual processors", "processor core count", "core count", "cpu cores", "cores", "num cpu",
             "cpus", "processor count", "processorcount", "processors", "cpu"],
            _NOT_ALLOCATION - {"number", "count"}),
    "memory": (["memory", "ram", "mem"], _NOT_ALLOCATION),
    "disk": (["total disk allocated", "disk allocated", "provisioned", "total disk", "disk size", "disk",
              "total storage", "storage", "capacity", "hdd"], _NOT_ALLOCATION),
    "os": (["os name", "operating system", "guest os", "os", "platform"],
           {"version", "architecture", "arch", "type", "publisher", "family", "license"}),
    "os_version": (["os version"], set()),
    # The export's own id for a machine: what a performance file joins on (ADR 0109).
    "machine_id": (["machine id", "vm id", "server id", "vm uuid", "uuid", "external id"], {"bios", "mac"}),
    "os_type": (["os type", "os family"], set()),
    "network": (["port group", "network", "vlan", "subnet"], {"adapters", "in", "out", "throughput"}),
    "ip": (["primary ip address", "primary ip", "ip addresses", "ip address", "ipv4", "ip"],
           {"public", "mac", "list"}),
    "cluster": (["cluster", "datacenter", "site", "location"], set()),
}


def _find(hdrs: Sequence[str], field: str, claimed: set) -> Optional[str]:
    syns, banned = _FIELDS[field]
    for syn in syns:
        for exact in (True, False):
            for h in hdrs:
                ws = words(h)
                if h in claimed or (banned & set(ws)):
                    continue
                if (ws == tuple(syn.split())) if exact else _has(ws, syn):
                    return h
    return None


def _measure(hdrs: Sequence[str], subject: str, kinds: Sequence[str], claimed: set) -> Optional[str]:
    """A use column for `subject` (cpu, memory): the peak if there is one, then the average."""
    def ok(ws):
        return any(_has(ws, s) for s in subject.split("|")) and any(_has(ws, k) for k in kinds)
    found = [h for h in hdrs if h not in claimed and ok(words(h))]
    for preferred in (("max", "peak", "95", "p95"), ("avg", "average", "mean"), ()):
        for h in found:
            if not preferred or set(preferred) & set(words(h)):
                return h
    return None


def _disk_columns(hdrs: Sequence[str]) -> List[str]:
    """Azure Migrate's `Disk 1 size (In GB)`, `Disk 2 size (In GB)`: one column per disk."""
    numbered = []
    for h in hdrs:
        ws = words(h)
        if len(ws) >= 3 and ws[0] == "disk" and ws[1].isdigit() and ws[2] == "size":
            numbered.append((int(ws[1]), h))
    return [h for _, h in sorted(numbered)]


class GenericSource:
    name = "generic"
    label = "Generic CMDB / spreadsheet (bring your own inventory)"
    source_platform = "cmdb"

    def detect(self, path: str) -> float:
        if not (is_csv(path) or is_xlsx(path)):
            return 0.0
        hdrs = raw_headers(path)
        if not hdrs:
            return 0.0
        # Floor source: eligible whenever we can find a name-ish column plus a
        # cpu- or memory-ish column. Never outbids a specific source.
        found = self._auto_map(hdrs)
        if "name" in found and ("cpu" in found or "memory" in found):
            return 0.35
        if "name" in found:
            return 0.2
        return 0.1

    def _auto_map(self, hdrs: Sequence[str]) -> Dict[str, str]:
        """Canonical field -> header. A header is claimed by at most one field."""
        mapping: Dict[str, str] = {}
        claimed: set = set()
        for field in _FIELDS:
            h = _find(hdrs, field, claimed)
            if h is not None:
                mapping[field] = h
                claimed.add(h)
        for field, subject, kinds in (
            ("cpu_util_pct", "cpu", ("utilization", "util", "usage", "percent", "percentage", "pct", "%")),
            ("mem_util_pct", "memory|ram|mem", ("utilization", "util", "percent", "percentage", "pct", "%")),
            ("mem_used", "memory|ram|mem", ("used",)),
        ):
            h = _measure(hdrs, subject, kinds, claimed | ({mapping.get("mem_util_pct")} - {None}))
            if h is not None:
                mapping[field] = h
                claimed.add(h)
        return mapping

    def parse(self, path: str, column_map: Optional[Dict[str, str]] = None) -> List[RawRecord]:
        df = read_csv_bounded(path) if is_csv(path) else read_excel_bounded(path)
        if df.empty:
            return []

        cols = list(df.columns)
        auto = self._auto_map(cols)
        units: Dict[str, str] = {}
        column_map = dict(column_map or {})
        # An explicit map wins; its memory_* / disk_* key names the unit.
        for key, unit_field, unit in (("memory_gib", "memory", "gib"), ("memory_mib", "memory", "mib"),
                                      ("disk_gib", "disk", "gib"), ("disk_mib", "disk", "mib")):
            if key in column_map:
                column_map[unit_field] = column_map.pop(key)
                units[unit_field] = unit
        resolved: Dict[str, Optional[str]] = {}
        for field in list(_FIELDS) + ["cpu_util_pct", "mem_util_pct", "mem_used"]:
            if field in column_map:
                resolved[field] = find_column(df, [column_map[field]])
            else:
                resolved[field] = auto.get(field)
        for field in ("memory", "disk", "mem_used"):
            if resolved.get(field) and field not in units:
                units[field] = unit_of(words(resolved[field]))
        disk_cols = [] if "disk" in column_map else _disk_columns(cols)

        records: List[RawRecord] = []
        for _, row in df.iterrows():
            name = cell(row, resolved["name"])
            if name is None or not str(name).strip():
                continue
            rec: RawRecord = {
                "name": str(name).strip(),
                "cpus": cell(row, resolved["cpu"]),
                "os": _os(row, resolved),
                "network": cell(row, resolved["network"]),
                "ip": cell(row, resolved["ip"]),
                "cluster": cell(row, resolved["cluster"]),
                "uuid": cell(row, resolved["machine_id"]),
            }
            memory = _gib(cell(row, resolved["memory"]), units.get("memory"))
            if memory is not None:
                rec["memory_value"], rec["memory_unit"] = memory, "gib"
            sizes = [g for g in (_gib(cell(row, c), unit_of(words(c))) for c in disk_cols) if g]
            if sizes:
                rec["disks_mib"] = [g * 1024 for g in sizes]
            else:
                disk = _gib(cell(row, resolved["disk"]), units.get("disk"))
                if disk is not None:
                    rec["disk_value"], rec["disk_unit"] = disk, "gib"

            # Utilization — enables right-sizing to actual demand.
            cpu_u = cell(row, resolved["cpu_util_pct"])
            if cpu_u is not None:
                rec["cpu_util_pct"] = cpu_u
            mem_u = cell(row, resolved["mem_util_pct"])
            if mem_u is not None:
                rec["mem_util_pct"] = mem_u
            else:
                used = _gib(cell(row, resolved["mem_used"]), units.get("mem_used"))
                if used is not None and memory:
                    rec["mem_util_pct"] = round(100.0 * used / memory, 2)
            records.append(rec)
        return records


def _gib(value, unit: Optional[str]) -> Optional[float]:
    v = _to_float(value)
    if v is None or unit is None:
        return v if unit is None else None
    return round(v * _TO_GIB[unit], 4)


def _os(row, resolved) -> Optional[object]:
    """The OS name, with its version when that is a column of its own (Google
    Migration Center: `UbuntuServer` + `22.04 LTS`), else the OS type."""
    name = cell(row, resolved.get("os"))
    version = cell(row, resolved.get("os_version"))
    if name is not None and version is not None and str(version).strip() not in str(name):
        return f"{str(name).strip()} {str(version).strip()}"
    if name is not None:
        return name
    return cell(row, resolved.get("os_type"))


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
