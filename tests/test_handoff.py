"""Hand-off to the cloud's own server mover (ADR 0111).

Author: Sai Kolanupaka
"""
from __future__ import annotations

import csv
import io
import json

import pytest

from iactranslate.cli import main
from iactranslate.handoff import HandoffError, build_handoff, exclude_args

INVENTORY = ("hostname,cpu,memory gb,disk gb,os\n"
             "prod-web-01,2,8,50,Ubuntu 22.04\nprod-web-02,2,8,50,Ubuntu 22.04\n"
             "prod-db-01,4,32,200,Windows Server 2022\n")


def _project(tmp_path, target):
    inv = tmp_path / "inv.csv"
    inv.write_text(INVENTORY)
    out = tmp_path / target
    assert main(["translate", str(inv), "--target", target, "--name", "acme", "--out", str(out)]) == 0
    return out


def _outputs(tmp_path, project):
    graph = json.loads((project / "graph.json").read_text())
    names = {k: [n["name"] for n in graph["nodes"] if n["kind"] == k] for k in ("subnet", "security_group")}
    values = {
        "subnet_ids": {s: f"subnet-{s}" for s in names["subnet"]},
        "security_group_ids": {g: f"sg-{g}" for g in names["security_group"]},
        "subnet_names": {s: f"acme-{s}" for s in names["subnet"]},
        "resource_group_id": "/subscriptions/0000/resourceGroups/acme-rg",
        "vnet_id": "/subscriptions/0000/resourceGroups/acme-rg/providers/Microsoft.Network/virtualNetworks/acme",
        "network_id": "projects/p/global/networks/acme",
    }
    path = tmp_path / f"outputs-{graph['target']}.json"
    path.write_text(json.dumps({k: {"value": v, "type": "x", "sensitive": False} for k, v in values.items()}))
    return path


def test_aws_writes_an_mgn_import_with_the_planned_size_subnet_and_group(tmp_path):
    project = _project(tmp_path, "aws")
    rows = list(csv.DictReader(io.StringIO(build_handoff(project, _outputs(tmp_path, project))["mgn-import.csv"])))
    assert [r["mgn:server:user-provided-id"] for r in rows] == ["prod-web-01", "prod-web-02", "prod-db-01"]
    db = rows[2]
    assert db["mgn:server:platform"] == "Windows" and db["mgn:launch:operating-system-licensing"] == "LI"
    assert db["mgn:launch:instance-type"] and db["mgn:launch:nic:0:subnet-id"].startswith("subnet-private")
    assert db["mgn:launch:nic:0:security-group-id:0"].startswith("sg-") and db["mgn:wave:name"]
    assert {r["mgn:launch:boot-mode"] for r in rows} == {"USE_SOURCE"}
    # Seen on MGN: "LI licensing is not supported for Linux".
    assert {r["mgn:launch:operating-system-licensing"] for r in rows[:2]} == {""}


def test_azure_writes_one_replication_per_server(tmp_path):
    project = _project(tmp_path, "azure")
    script = build_handoff(project, _outputs(tmp_path, project))["azure-migrate-replicate.ps1"]
    assert script.count("New-AzMigrateServerReplication") == 3
    assert "-DisplayName 'prod-db-01'" in script and "-TargetSubnetName 'acme-private-" in script
    assert "-TargetResourceGroupId '/subscriptions/0000/resourceGroups/acme-rg'" in script


def test_google_writes_a_target_defaults_body_per_server(tmp_path):
    project = _project(tmp_path, "gcp")
    files = build_handoff(project, _outputs(tmp_path, project))
    body = json.loads(files["migrating-vms/prod_db_01.json"])["computeEngineTargetDefaults"]
    assert body["vmName"] == "prod-db-01" and body["machineType"]
    assert body["networkInterfaces"][0]["network"] == "projects/p/global/networks/acme"


def test_the_machines_are_left_out_of_the_apply(tmp_path):
    aws = exclude_args(_project(tmp_path, "aws"))
    assert aws == ["-exclude=aws_instance.prod_web_01", "-exclude=aws_instance.prod_web_02",
                   "-exclude=aws_instance.prod_db_01"]
    azure = exclude_args(_project(tmp_path, "azure"))
    assert "-exclude=azurerm_windows_virtual_machine.prod_db_01" in azure and len(azure) == 3


def test_outputs_from_before_the_apply_are_refused(tmp_path):
    project = _project(tmp_path, "aws")
    empty = tmp_path / "o.json"
    empty.write_text("{}")
    with pytest.raises(HandoffError, match="apply the network first"):
        build_handoff(project, empty)


def test_a_cloud_with_no_mover_is_refused(tmp_path):
    with pytest.raises(HandoffError, match="no server mover"):
        build_handoff(_project(tmp_path, "digitalocean"), tmp_path / "x.json")
