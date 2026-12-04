"""Sizing from performance history (ADR 0109).

Author: Sai Kolanupaka
"""
from __future__ import annotations

import pytest

from iactranslate.agents import build_migration_plan
from iactranslate.assessment.analyzer import assess
from iactranslate.normalize import normalize
from iactranslate.parsers import parse
from iactranslate.performance import PerformanceFileError, percentile, read_performance, with_performance
from iactranslate.targets import get_target

VMINFO = (
    "MachineId,MachineName,TotalDiskAllocatedGiB,AllocatedProcessorCoreCount,MemoryGiB,OsName\n"
    "vm-101,web-1,100,8,32,Ubuntu 22.04\n"
    "vm-102,web-2,100,8,32,Ubuntu 22.04\n"
    "vm-103,db-1,200,8,32,Ubuntu 22.04\n"
)


def _perf(rows, header="MachineId,TimeStamp,CpuUtilizationPercentage,MemoryUtilizationPercentage(optional),"
                       "AvailableMemoryBytes"):
    return header + "\n" + "\n".join(rows) + "\n"


def _series(machine, cpus, mems=None, avail=None, days=30):
    step = days * 24 / max(1, len(cpus) - 1)
    out = []
    for i, cpu in enumerate(cpus):
        h = int(i * step)
        stamp = f"2026-10-{1 + h // 24:02d} {h % 24:02d}:00:00+00:00"
        mem = "" if mems is None else mems[i]
        av = "" if avail is None else avail[i]
        out.append(f"{machine},{stamp},{cpu},{mem},{av}")
    return out


def _load(tmp_path, perf_text, **kw):
    inv, perf = tmp_path / "vmInfo.csv", tmp_path / "perfInfo.csv"
    inv.write_text(VMINFO)
    perf.write_text(perf_text)
    return with_performance(normalize(parse(str(inv))), str(perf), **kw)


def test_percentile_is_nearest_rank():
    assert percentile(list(range(1, 101)), 95) == 95 and percentile([5.0], 95) == 5.0
    assert percentile([], 95) is None


def test_a_machine_is_sized_from_the_percentile_of_its_history(tmp_path):
    busy = [10.0] * 90 + [90.0] * 10  # mostly idle, a busy tenth
    vms = _load(tmp_path, _perf(_series("vm-101", busy, mems=[40.0] * 100)))
    web = next(v for v in vms if v.vm_name == "web-1")
    assert (web.cpu_util_pct, web.mem_util_pct, web.perf_samples, web.perf_percentile) == (90.0, 40.0, 100, 95)
    assert web.perf_days == pytest.approx(30, abs=0.1) and web.perf_coverage == 1.0
    plan = build_migration_plan(list(vms), "p", get_target("aws"))
    c = next(c for c in plan.compute if c.vm_name == "web-1")
    assert "95th percentile of 30 days of performance history (100 samples)" in c.reason
    median = _load(tmp_path, _perf(_series("vm-101", busy, mems=[40.0] * 100)), pct=50)
    assert next(v for v in median if v.vm_name == "web-1").cpu_util_pct == 10.0


def test_a_percentile_sizes_smaller_than_allocation(tmp_path):
    quiet = _perf(_series("vm-101", [12.0] * 60, mems=[30.0] * 60))
    sized = build_migration_plan(list(_load(tmp_path, quiet)), "p", get_target("aws"))
    plain = build_migration_plan(list(normalize(parse(str(tmp_path / "vmInfo.csv")))), "p", get_target("aws"))
    pick = {c.vm_name: c for c in sized.compute}["web-1"]
    was = {c.vm_name: c for c in plain.compute}["web-1"]
    assert pick.estimated_monthly_cost_usd < was.estimated_monthly_cost_usd


def test_memory_use_comes_from_available_bytes_when_there_is_no_percent(tmp_path):
    free_8_of_32 = [8 * 1024 ** 3] * 20
    vms = _load(tmp_path, _perf(_series("vm-102", [20.0] * 20, avail=free_8_of_32)))
    assert next(v for v in vms if v.vm_name == "web-2").mem_util_pct == 75.0


def test_machines_without_history_and_thin_history_are_named(tmp_path):
    text = _perf(_series("vm-101", [20.0] * 30, mems=[30.0] * 30, days=30)
                 + _series("vm-102", [20.0] * 10, mems=[30.0] * 10, days=3))
    found = {f.id: f for f in assess(list(_load(tmp_path, text))).findings}
    assert found["perf-history-missing"].affected == ["db-1"]
    assert found["perf-history-thin"].affected == ["web-2"]
    assert "3 days" in found["perf-history-thin"].detail


def test_a_name_matches_when_there_is_no_id(tmp_path):
    text = "hostname,time,cpu %,memory %\n" + "\n".join(
        f"db-1,2026-10-01 {h:02d}:00,{50 + h},60" for h in range(20)) + "\n"
    vms = _load(tmp_path, text)
    assert next(v for v in vms if v.vm_name == "db-1").cpu_util_pct == 68.0  # the 19th of 20


def test_a_file_with_no_use_columns_is_refused(tmp_path):
    bad = tmp_path / "perf.csv"
    bad.write_text("MachineId,TimeStamp,Color\nvm-101,2026-10-01,red\n")
    with pytest.raises(PerformanceFileError, match="CPU or memory"):
        read_performance(str(bad))


def test_the_cli_sizes_from_history(tmp_path, capsys):
    from iactranslate.cli import main
    inv, perf = tmp_path / "vmInfo.csv", tmp_path / "perfInfo.csv"
    inv.write_text(VMINFO)
    perf.write_text(_perf(_series("vm-101", [12.0] * 60, mems=[30.0] * 60)))
    assert main(["assess", str(inv), "--perf", str(perf)]) == 0
    assert "No performance history for 2 machines" in capsys.readouterr().out


def test_the_api_takes_a_performance_file_and_sizes_from_it(tmp_path):
    from fastapi.testclient import TestClient

    from iactranslate.api.main import app
    client = TestClient(app)
    pid = client.post("/projects", json={"name": "perf", "target": "aws"}).json()["id"]
    assert client.post(f"/projects/{pid}/upload", files={"file": ("vmInfo.csv", VMINFO)}).status_code == 200
    bad = client.post(f"/projects/{pid}/performance", files={"file": ("perf.csv", "MachineId,Color\nvm-101,red\n")})
    assert bad.status_code == 400 and "CPU or memory" in bad.json()["detail"]
    good = _perf(_series("vm-101", [12.0] * 60, mems=[30.0] * 60))
    r = client.post(f"/projects/{pid}/performance", files={"file": ("perfInfo.csv", good)},
                    data={"percentile": "90", "history_days": "30"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["performance"] == {"machines": 1, "percentile": 90, "history_days": 30.0}
    assert "path" not in str(body)
    run = client.post(f"/projects/{pid}/run")
    assert run.status_code == 200, run.text
    summary = run.json()["result"]
    assert summary["sized_from_history_count"] == 1
    web = next(i for i in summary["instances"] if i["vm"] == "web-1")
    assert web["sized_from_history"] and web["basis"] == "observed"
    assert client.delete(f"/projects/{pid}/performance").json()["performance"] is None


def test_comparing_clouds_sizes_from_the_history_as_the_run_does(tmp_path):
    from fastapi.testclient import TestClient

    from iactranslate.api.main import app
    client = TestClient(app)
    pid = client.post("/projects", json={"name": "perf-compare", "target": "aws"}).json()["id"]
    assert client.post(f"/projects/{pid}/upload", files={"file": ("vmInfo.csv", VMINFO)}).status_code == 200

    def aws_cost():
        rec = client.post(f"/projects/{pid}/recommend")
        assert rec.status_code == 200, rec.text
        return next(s for s in rec.json()["ranked"] if s["cloud"] == "aws")["total_monthly_cost_usd"]

    allocated = aws_cost()
    quiet = _perf(_series("vm-101", [3.0] * 60, mems=[10.0] * 60))
    assert client.post(f"/projects/{pid}/performance", files={"file": ("perfInfo.csv", quiet)}).status_code == 200
    # Before ADR 0109's follow-up the comparison ignored the history and priced allocation.
    assert aws_cost() < allocated
    assert client.post(f"/projects/{pid}/assess").status_code == 200
