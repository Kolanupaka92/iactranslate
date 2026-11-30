"""Hand-off to the cloud's own server mover (ADR 0111).

Author: Sai Kolanupaka

iactranslate plans the target and writes the infrastructure; it does not copy
disks. Each hyperscaler has a free, mature service that does: AWS Application
Migration Service (MGN), Azure Migrate, and Google Migrate to Virtual Machines.
They need, per server, the size, subnet, security group and licence to launch
with, which this tool has already decided. This module writes those decisions
in each mover's own input format, with the real IDs from the applied network.

The flow:

1. Apply the generated network and security without the machines (the mover
   creates them): OpenTofu `apply` with the `-exclude` arguments in
   `handoff/exclude.args`.
2. `terraform output -json > outputs.json`.
3. `iactranslate handoff <project> --outputs outputs.json` writes, per cloud:

   - AWS: `handoff/mgn-import.csv`, columns from MGN's import parameters
     (`mgn:wave:name`, `mgn:launch:instance-type`, `mgn:launch:nic:0:subnet-id`, ...).
   - Azure: `handoff/azure-migrate-replicate.ps1`, one
     `New-AzMigrateServerReplication` per server.
   - Google: `handoff/migrating-vms/<vm>.json`, a `computeEngineTargetDefaults`
     body per server for the VM Migration API.

Inputs are the project's `graph.json` and `waves.json`, which carry each
machine's size, subnet, security group and wave.
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Dict, List

SUPPORTED = ("aws", "azure", "gcp")


class HandoffError(ValueError):
    """A project or output file the hand-off can't use."""


def _load(project: Path) -> dict:
    try:
        graph = json.loads((project / "graph.json").read_text())
        waves = json.loads((project / "waves.json").read_text())
    except FileNotFoundError as e:
        raise HandoffError(f"not a generated project (no {Path(e.filename).name}): {project}") from e
    nodes = {n["id"]: n for n in graph["nodes"]}
    edge = {(e["source"], e["kind"]): e["target"] for e in graph["edges"]}
    wave_of = {vm: w["name"] for w in waves.get("waves", []) for vm in w.get("workloads", [])}
    machines = []
    for n in graph["nodes"]:
        if n["kind"] != "instance":
            continue
        a = n["attributes"]
        subnet = nodes.get(edge.get((n["id"], "placed_in")), {}).get("name")
        sg = nodes.get(edge.get((n["id"], "secured_by")), {}).get("name")
        machines.append({
            "name": n["name"], "label": n["id"].split(":", 1)[1], "size": a["instance_type"],
            "windows": a["image_key"].startswith("windows"), "subnet": subnet, "security_group": sg,
            "wave": wave_of.get(n["name"], "wave-1"), "tier": a.get("tier"),
        })
    return {"target": graph["target"], "region": graph["region"], "project": graph["project"], "machines": machines}


def _outputs(path: Path) -> Dict[str, object]:
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise HandoffError(f"cannot read the Terraform outputs ({e}); use `terraform output -json`") from e
    return {k: (v["value"] if isinstance(v, dict) and "value" in v else v) for k, v in raw.items()}


def _need(outputs: Dict[str, object], key: str, item: str) -> str:
    try:
        return outputs[key][item]  # type: ignore[index]
    except (KeyError, TypeError) as e:
        raise HandoffError(f"the outputs have no {key}[{item!r}]; apply the network first and export "
                           "`terraform output -json`") from e


def _aws(p: dict, out: Dict[str, object]) -> Dict[str, str]:
    cols = ["mgn:region", "mgn:wave:name", "mgn:app:name", "mgn:server:user-provided-id", "mgn:server:platform",
            "mgn:launch:instance-type", "mgn:launch:nic:0:subnet-id", "mgn:launch:nic:0:security-group-id:0",
            "mgn:launch:operating-system-licensing", "mgn:launch:boot-mode", "mgn:launch:tag:instance:Name",
            "mgn:launch:tag:instance:MigratedBy"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for m in p["machines"]:
        w.writerow([p["region"], m["wave"], f"{p['project']}-{m['tier'] or 'app'}", m["name"],
                    "Windows" if m["windows"] else "Linux", m["size"],
                    _need(out, "subnet_ids", m["subnet"]), _need(out, "security_group_ids", m["security_group"]),
                    # MGN: "LI licensing is not supported for Linux" (ADR 0113); Linux rows leave it empty.
                    "LI" if m["windows"] else "", "USE_SOURCE", m["name"], "iactranslate"])
    return {"mgn-import.csv": buf.getvalue()}


def _ps(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _azure(p: dict, out: Dict[str, object]) -> Dict[str, str]:
    rg_id = out.get("resource_group_id")
    vnet = out.get("vnet_id")
    if not rg_id or not vnet:
        raise HandoffError("the outputs have no resource_group_id or vnet_id; apply the network first")
    lines = [
        "# Generated by IaCTranslate: replicate each server into the planned network with Azure Migrate.",
        "# Requires the Az.Migrate module and the servers already discovered by the Azure Migrate appliance.",
        "param([Parameter(Mandatory)] [string] $MigrateProject, [Parameter(Mandatory)] [string] $MigrateResourceGroup)",
        "$ErrorActionPreference = 'Stop'",
        "",
    ]
    for m in p["machines"]:
        subnet = _need(out, "subnet_names", m["subnet"])
        lines += [
            f"# {m['name']} ({m['wave']})",
            f"$s = Get-AzMigrateDiscoveredServer -ProjectName $MigrateProject -ResourceGroupName $MigrateResourceGroup "
            f"-DisplayName {_ps(m['name'])}",
            "New-AzMigrateServerReplication -InputObject $s "
            f"-TargetResourceGroupId {_ps(str(rg_id))} -TargetNetworkId {_ps(str(vnet))} "
            f"-TargetSubnetName {_ps(subnet)} -TargetVMName {_ps(m['label'].replace('_', '-')[:64])} "
            f"-TargetVMSize {_ps(m['size'])} -LicenseType NoLicenseType "
            "-OSDiskID $s.Disk[0].Uuid -DiskType 'StandardSSD_LRS'",
            "",
        ]
    return {"azure-migrate-replicate.ps1": "\n".join(lines)}


def _gcp(p: dict, out: Dict[str, object]) -> Dict[str, str]:
    network = out.get("network_id")
    if not network:
        raise HandoffError("the outputs have no network_id; apply the network first")
    files = {}
    for m in p["machines"]:
        body = {"displayName": m["name"], "computeEngineTargetDefaults": {
            "vmName": m["label"].replace("_", "-")[:63],
            "targetProject": "projects/PROJECT_ID/locations/global/targetProjects/PROJECT_ID",
            "zone": f"{p['region']}-a",
            "machineType": m["size"],
            "networkInterfaces": [{"network": network, "subnetwork": _need(out, "subnet_ids", m["subnet"])}],
            "diskType": "COMPUTE_ENGINE_DISK_TYPE_BALANCED",
            "licenseType": "COMPUTE_ENGINE_LICENSE_TYPE_DEFAULT",
            "labels": {"migrated-by": "iactranslate", "wave": m["wave"][:63].lower().replace(" ", "-")},
        }}
        files[f"migrating-vms/{m['label']}.json"] = json.dumps(body, indent=2) + "\n"
    return files


_WRITERS = {"aws": _aws, "azure": _azure, "gcp": _gcp}


def exclude_args(project: Path) -> List[str]:
    """OpenTofu `-exclude` arguments that leave every machine to the mover."""
    p = _load(project)
    compute = (project / "compute.tf").read_text() if (project / "compute.tf").exists() else ""
    for_each = 'for_each = local.vms' in compute
    kinds = {"aws": ["aws_instance"], "gcp": ["google_compute_instance"],
             "azure": ["azurerm_linux_virtual_machine", "azurerm_windows_virtual_machine"]}.get(p["target"], [])
    args = []
    for m in p["machines"]:
        for kind in kinds:
            if kind == "azurerm_windows_virtual_machine" and not m["windows"]:
                continue
            if kind == "azurerm_linux_virtual_machine" and m["windows"]:
                continue
            args.append(f'-exclude={kind}.vm["{m["label"]}"]' if for_each else f"-exclude={kind}.{m['label']}")
    return args


def build_handoff(project: Path, outputs: Path) -> Dict[str, str]:
    """The mover's input files for `project`, keyed by path under `handoff/`."""
    p = _load(project)
    if p["target"] not in SUPPORTED:
        raise HandoffError(f"no server mover hand-off for {p['target']} (only {', '.join(SUPPORTED)})")
    if not p["machines"]:
        raise HandoffError("the project has no machines")
    files = _WRITERS[p["target"]](p, _outputs(outputs))
    files["exclude.args"] = "\n".join(exclude_args(project)) + "\n"
    return files


def write_handoff(project: Path, outputs: Path) -> List[Path]:
    written = []
    for rel, text in build_handoff(project, outputs).items():
        path = project / "handoff" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        written.append(path)
    return written
