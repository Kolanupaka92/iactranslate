"""Hand-off to the cloud's own server mover (ADR 0111).

Author: Sai Kolanupaka
"""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess

import pytest

from iactranslate.cli import main
from iactranslate.handoff import HandoffError, build_handoff, exclude_args, write_handoff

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
        **({"security_group_ids": {g: f"/subscriptions/0000/nsg/acme-{g}" for g in names["security_group"]}}
           if graph["target"] == "azure" else {}),
        "resource_group_id": "/subscriptions/0000/resourceGroups/acme-rg",
        "vnet_id": "/subscriptions/0000/resourceGroups/acme-rg/providers/Microsoft.Network/virtualNetworks/acme",
        "network_id": "projects/p/global/networks/acme",
        "service_account_emails": {t: f"acme-{t}@p.iam.gserviceaccount.com"
                                   for t in ("web", "app", "database", "cache", "other")},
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


def test_azure_vmware_script_asks_for_vmware_servers_only(tmp_path):
    project = _project(tmp_path, "azure")
    script = build_handoff(project, _outputs(tmp_path, project))["azure-migrate-replicate.ps1"]
    assert script.count("New-AzMigrateServerReplication") == 3
    # Az.Migrate's discovery takes VMware or HyperV only (ADR 0114); physical servers use azure-replicate.sh.
    assert script.count("-SourceMachineType VMware") == 3 and "azure-replicate.sh" in script
    assert "-DisplayName 'prod-db-01'" in script and "-TargetSubnetName 'acme-private-" in script
    assert "-TargetResourceGroupId '/subscriptions/0000/resourceGroups/acme-rg'" in script


def test_azure_agent_based_replication_carries_the_plan(tmp_path):
    project = _project(tmp_path, "azure")
    files = build_handoff(project, _outputs(tmp_path, project))
    bodies = {k: json.loads(v) for k, v in files.items() if k.startswith("azure-replicate/")}
    assert sorted(bodies) == ["azure-replicate/prod-db-01.json", "azure-replicate/prod-web-01.json",
                              "azure-replicate/prod-web-02.json"]
    db = bodies["azure-replicate/prod-db-01.json"]
    d = db["properties"]["providerSpecificDetails"]
    assert db["__display_name"] == "prod-db-01" and d["instanceType"] == "InMageRcm"
    assert d["targetResourceGroupId"] == "/subscriptions/0000/resourceGroups/acme-rg"
    assert d["targetNetworkId"].endswith("/virtualNetworks/acme") and d["targetSubnetName"].startswith("acme-private-")
    assert d["targetVmName"] == "prod-db-01" and d["targetVmSize"]
    # Site Recovery's interfaces have no security group; --attach-nsg puts them in the planned one.
    assert db["__nsg_id"].startswith("/subscriptions/0000/nsg/acme-")
    # Looked up live by the script: the appliance's machine, process server, credential, policy and cache.
    assert {d["fabricDiscoveryMachineId"], d["processServerId"], d["runAsAccountId"],
            db["properties"]["policyId"], d["disksDefault"]["logStorageAccountId"]} == {
        "__MACHINE__", "__PROCESS_SERVER__", "__RUN_AS__", "__POLICY__", "__CACHE__"}
    script = files["azure-replicate.sh"]
    assert script.startswith("#!/usr/bin/env bash") and "--dry-run" in script
    assert "instanceType=='InMageRcm'" in script and "replicationProtectedItems" in script
    # Seen on Azure (error 28176): the cache account refuses keys, so the vault needs its own identity there.
    assert '"type":"SystemAssigned"' in script and '"Storage Blob Data Contributor"' in script
    assert "principalId=='$PRINCIPAL'" in script and "--assignee \"" not in script
    assert "--attach-nsg" in script and "--network-security-group" in script and '"$name-test"' in script


def test_the_azure_replicate_script_is_written_executable(tmp_path):
    project = _project(tmp_path, "azure")
    paths = {p.name: p for p in write_handoff(project, _outputs(tmp_path, project))}
    assert paths["azure-replicate.sh"].stat().st_mode & 0o111


def test_azure_replication_dry_run_resolves_payloads_without_writes(tmp_path):
    project = _project(tmp_path, "azure")
    paths = {p.name: p for p in write_handoff(project, _outputs(tmp_path, project))}
    az = tmp_path / "az"
    az.write_text(r"""#!/usr/bin/env bash
case "$*" in
  'account show '*) echo test-subscription ;;
  'resource list '*) echo /test/site ;;
  'storage account list '*) echo /test/cache ;;
  'rest --method get '*replicationProtectionContainerMappings*) echo /test/policy ;;
  'rest --method get '*replicationProtectionContainers*) echo container ;;
  'rest --method get '*processServers*) echo /test/process-server ;;
  'rest --method get '*replicationFabrics*) echo fabric ;;
  'rest --method get '*runasaccounts*) echo /test/credential ;;
  'rest --method get '*machines*) printf '/test/%s\n' "$(printf '%s' "$*" | cut -d "'" -f 2)" ;;
  *) echo "Unexpected Azure call: $*" >&2; exit 1 ;;
esac
""")
    az.chmod(0o755)
    result = subprocess.run(
        ["bash", str(paths["azure-replicate.sh"]), "acme-rg", "vault", "credential", "--dry-run"],
        env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    bodies = {}
    for section in result.stdout.split("== ")[1:]:
        name, body = section.split("\n", 1)
        bodies[name] = json.loads(body)
    assert set(bodies) == {"prod-db-01", "prod-web-01", "prod-web-02"}
    for name, body in bodies.items():
        assert set(body) == {"properties"}
        props = body["properties"]
        details = props["providerSpecificDetails"]
        assert props["policyId"] == "/test/policy"
        assert details["fabricDiscoveryMachineId"] == f"/test/{name}"
        assert details["processServerId"] == "/test/process-server"
        assert details["runAsAccountId"] == "/test/credential"
        assert details["disksDefault"]["logStorageAccountId"] == "/test/cache"


def test_google_writes_a_target_defaults_body_per_server(tmp_path):
    project = _project(tmp_path, "gcp")
    (project / "waves.json").write_text(json.dumps({"waves": [{
        "name": "Unknown — foundational (data/cache) tier", "workloads": ["prod-db-01"],
    }]}))
    files = build_handoff(project, _outputs(tmp_path, project))
    body = json.loads(files["migrating-vms/prod_db_01.json"])["computeEngineTargetDefaults"]
    assert body["vmName"] == "prod-db-01" and body["machineType"]
    assert body["networkInterfaces"][0]["network"] == "projects/p/global/networks/acme"
    assert body["labels"] == {"migrated-by": "iactranslate", "wave": "unknown-foundational-data-cache-tier"}
    # Seen on Google (ADR 0115): without these the planned firewall rules and identity never apply,
    # and the target project was a placeholder.
    assert body["targetProject"] == "projects/p/locations/global/targetProjects/p"
    graph = json.loads((project / "graph.json").read_text())
    db = next(n for n in graph["nodes"] if n["name"] == "prod-db-01")
    assert body["networkTags"] and body["networkTags"][0] in (project / "security.tf").read_text()
    assert body["serviceAccount"] == f"acme-{db['attributes']['tier']}@p.iam.gserviceaccount.com"


def test_google_lets_the_migration_agent_attach_each_planned_service_account(tmp_path):
    # Seen on Google (KI-138): the clone runs as the vmmigration service agent and failed with
    # "does not have access to service account" until it had serviceAccountUser on the tier's account.
    project = _project(tmp_path, "gcp")
    files = build_handoff(project, _outputs(tmp_path, project))
    script = files["gcp-grant-migrate-agent.sh"]
    used = {json.loads(v)["computeEngineTargetDefaults"]["serviceAccount"]
            for k, v in files.items() if k.startswith("migrating-vms/")}
    assert used and all(f"add-iam-policy-binding {sa} " in script for sa in used)
    assert script.count("add-iam-policy-binding") == len(used)
    assert "gcp-sa-vmmigration.iam.gserviceaccount.com" in script
    assert "roles/iam.serviceAccountUser" in script and "PROJECT=p" in script


def test_google_outputs_carry_each_tiers_service_account(tmp_path):
    outputs = (_project(tmp_path, "gcp") / "outputs.tf").read_text()
    assert 'output "service_account_emails"' in outputs and "google_service_account." in outputs


def test_google_refuses_a_network_without_a_project(tmp_path):
    project = _project(tmp_path, "gcp")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"network_id": {"value": "acme"}, "subnet_ids": {"value": {}}}))
    with pytest.raises(HandoffError, match="does not name a project"):
        build_handoff(project, bad)


def test_the_machines_are_left_out_of_the_apply(tmp_path):
    aws = exclude_args(_project(tmp_path, "aws"))
    assert aws == ["-exclude=aws_instance.prod_web_01", "-exclude=aws_instance.prod_web_02",
                   "-exclude=aws_instance.prod_db_01"]
    azure = exclude_args(_project(tmp_path, "azure"))
    assert "-exclude=azurerm_windows_virtual_machine.prod_db_01" in azure
    # Azure Migrate makes its own network interfaces; the planned ones would be left unused (ADR 0114).
    assert "-exclude=azurerm_network_interface.prod_db_01" in azure
    assert "-exclude=azurerm_network_interface_security_group_association.prod_db_01" in azure
    assert len(azure) == 9


def test_outputs_from_before_the_apply_are_refused(tmp_path):
    project = _project(tmp_path, "aws")
    empty = tmp_path / "o.json"
    empty.write_text("{}")
    with pytest.raises(HandoffError, match="apply the network first"):
        build_handoff(project, empty)


def test_a_cloud_with_no_mover_is_refused(tmp_path):
    with pytest.raises(HandoffError, match="no server mover"):
        build_handoff(_project(tmp_path, "digitalocean"), tmp_path / "x.json")
