"""Sizing from performance history (ADR 0109).

Author: Sai Kolanupaka

An inventory says what a machine was *given*; one utilization figure says what
it used at one moment. The assessment services size from a time series instead:
Azure Migrate takes a percentile (the 95th by default) of a period of samples
and says how complete the series is; Google Migration Center imports a
`perfInfo` file of samples per machine. This module does the same, for any
time series an export can produce.

Input: a CSV or XLSX with one row per machine per sample. Columns are found by
the generic source's word matcher, so these all work:

- Google Migration Center `perfInfo.csv`: `MachineId`, `TimeStamp`,
  `CpuUtilizationPercentage`, `MemoryUtilizationPercentage(optional)`,
  `AvailableMemoryBytes`
- a monitoring export: `hostname`, `time`, `cpu %`, `memory %`

A machine is matched by its id (`MachineId`, `VM UUID`) or, failing that, its
name. Memory use comes from a memory-percent column, or from available memory
and the machine's allocation.

The result is written onto each machine as `cpu_util_pct` / `mem_util_pct`,
the fields sizing already uses, plus how many samples over how many days and
which percentile, so every decision can say what it rests on.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import pandas as pd

from .models import NormalizedVM
from .sources.base import check_spreadsheet, is_csv, is_xlsx, read_excel_bounded
from .sources.generic import unit_of, words

DEFAULT_PERCENTILE = 95
DEFAULT_HISTORY_DAYS = 30
#: Below this share of the history asked for, a machine's figures are called thin.
COVERAGE_WARN = 0.8

_ID = ["machine id", "vm id", "server id", "instance id", "vm uuid", "uuid", "external id"]
_NAME = ["machine name", "server name", "host name", "hostname", "vm name", "vm", "name", "host"]
_TIME = ["timestamp", "time stamp", "date time", "datetime", "time", "date"]


class PerformanceFileError(ValueError):
    """A performance file this module can't use."""


@dataclass
class MachinePerf:
    cpu: List[float] = field(default_factory=list)
    mem: List[float] = field(default_factory=list)
    available_gib: List[float] = field(default_factory=list)
    times: List[pd.Timestamp] = field(default_factory=list)

    @property
    def days(self) -> float:
        if len(self.times) < 2:
            return 0.0
        return (max(self.times) - min(self.times)).total_seconds() / 86400.0


def _pick(cols: Sequence[str], phrases: Sequence[str], banned: set = frozenset()) -> Optional[str]:
    for phrase in phrases:
        p = tuple(phrase.split())
        for c in cols:
            ws = words(c)
            if banned & set(ws):
                continue
            if any(tuple(ws[i:i + len(p)]) == p for i in range(len(ws) - len(p) + 1)):
                return c
    return None


def _measure(cols: Sequence[str], subject: Sequence[str]) -> Optional[str]:
    """A percent-of-capacity column for cpu or memory."""
    for c in cols:
        ws = set(words(c))
        if ws & set(subject) and ws & {"utilization", "util", "usage", "percent", "percentage", "pct", "%"}:
            return c
    return None


def _number(value) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def read_performance(path: str) -> Dict[str, MachinePerf]:
    """Samples per machine key (its id, or its name), lower-cased."""
    if is_xlsx(path):
        check_spreadsheet(path)
        df = read_excel_bounded(path, aux=True)
    elif is_csv(path):
        # One row per sample: allow as many as the auxiliary sheets of an export.
        from .sources.base import _AUX_ROW_LIMIT, _check_rows
        df = _check_rows(pd.read_csv(path, nrows=_AUX_ROW_LIMIT), _AUX_ROW_LIMIT, "The performance file")
    else:
        raise PerformanceFileError("a performance file must be .csv or .xlsx")
    cols = [str(c) for c in df.columns]
    key_col = _pick(cols, _ID) or _pick(cols, _NAME, banned={"os"})
    time_col = _pick(cols, _TIME)
    cpu_col = _measure(cols, ["cpu", "processor"])
    mem_col = _measure(cols, ["memory", "mem", "ram"])
    avail_col = next((c for c in cols if {"available"} & set(words(c)) and {"memory", "mem", "ram"} & set(words(c))),
                     None)
    if key_col is None or (cpu_col is None and mem_col is None and avail_col is None):
        raise PerformanceFileError(
            "no machine column and CPU or memory use found; expected e.g. MachineId, TimeStamp, "
            "CpuUtilizationPercentage, MemoryUtilizationPercentage")
    avail_unit = unit_of(words(avail_col), default="bytes") if avail_col else None
    to_gib = {"bytes": 1 / 1024 ** 3, "kib": 1 / 1024 ** 2, "mib": 1 / 1024, "gib": 1.0, "tib": 1024.0}

    out: Dict[str, MachinePerf] = {}
    times = pd.to_datetime(df[time_col], errors="coerce", utc=True) if time_col else None
    for i, row in df.iterrows():
        key = row[key_col]
        if key is None or (isinstance(key, float) and math.isnan(key)) or not str(key).strip():
            continue
        m = out.setdefault(str(key).strip().lower(), MachinePerf())
        cpu = _number(row[cpu_col]) if cpu_col else None
        mem = _number(row[mem_col]) if mem_col else None
        avail = _number(row[avail_col]) if avail_col else None
        if cpu is not None and 0 <= cpu <= 100:
            m.cpu.append(cpu)
        if mem is not None and 0 <= mem <= 100:
            m.mem.append(mem)
        if avail is not None and avail >= 0:
            m.available_gib.append(avail * to_gib[avail_unit])
        if times is not None and not pd.isna(times.iloc[i]):
            m.times.append(times.iloc[i])
    return out


def percentile(values: Sequence[float], p: int) -> Optional[float]:
    """The p-th percentile, nearest-rank: the sample at or above p% of the others."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100.0 * len(ordered)))
    return round(ordered[rank - 1], 2)


def apply_performance(
    vms: List[NormalizedVM],
    perf: Dict[str, MachinePerf],
    pct: int = DEFAULT_PERCENTILE,
    history_days: float = DEFAULT_HISTORY_DAYS,
) -> List[NormalizedVM]:
    """Each matched machine with its percentile use and what that rests on."""
    if not 1 <= pct <= 100:
        raise PerformanceFileError("the percentile must be between 1 and 100")
    out = []
    for vm in vms:
        m = None
        for key in (vm.source_uuid, vm.external_id, vm.vm_name, vm.hostname):
            if key and key.strip().lower() in perf:
                m = perf[key.strip().lower()]
                break
        if m is None:
            out.append(vm)
            continue
        mem_series = m.mem or [max(0.0, min(100.0, 100.0 * (1 - a / vm.memory_gib))) for a in m.available_gib]
        cpu_p, mem_p = percentile(m.cpu, pct), percentile(mem_series, pct)
        samples = max(len(m.cpu), len(mem_series))
        out.append(vm.model_copy(update={
            "cpu_util_pct": cpu_p if cpu_p is not None else vm.cpu_util_pct,
            "mem_util_pct": mem_p if mem_p is not None else vm.mem_util_pct,
            "perf_samples": samples,
            "perf_days": round(m.days, 2),
            "perf_percentile": pct,
            "perf_coverage": round(min(1.0, m.days / history_days), 2) if history_days else None,
        }))
    return out


def with_performance(vms, path: Optional[str], pct: int = DEFAULT_PERCENTILE,
                     history_days: float = DEFAULT_HISTORY_DAYS):
    """`vms` sized from the performance file at `path`, keeping what was left out."""
    if not path:
        return vms
    from .normalize import Inventory
    applied = apply_performance(list(vms), read_performance(path), pct, history_days)
    return Inventory(applied, getattr(vms, "excluded", {}))
