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
   - Azure: `handoff/azure-replicate.sh` and `handoff/azure-replicate/<vm>.json`, a Site
     Recovery (InMageRcm) replication per server through the replication appliance, for
     physical servers and VMs in other clouds; `--attach-nsg` afterwards puts each migrated
     server in its planned security group (ADR 0114). `handoff/azure-migrate-replicate.ps1`
     is for VMware VMs only (Az.Migrate's discovery takes VMware or Hyper-V).
   - Google: `handoff/migrating-vms/<vm>.json`, a `computeEngineTargetDefaults`
     body per server for the VM Migration API, with the planned network tag, service
     account and project (ADR 0115), and `handoff/gcp-grant-migrate-agent.sh`, which lets
     the migration service agent attach those service accounts (ADR 0117). After cutover,
     `handoff/gcp-adopt-migrated.sh` adopts the servers so their load balancer is built (ADR 0118).

The planned data disks are left out too: each mover copies the servers' own (ADR 0118).

`handoff/playbook.sh` (playbook.py, ADR 0121) runs all of this, and the mover's own steps, in phases.

Inputs are the project's `graph.json` and `waves.json`, which carry each
machine's size, subnet, security group and wave.
"""
from __future__ import annotations

import csv
import io
import json
import re
import shlex
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, List

from .generator.renderer import machine_slugs
from .landing_zone import gcp_labels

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
    # Which load balancer fronts each machine (by the load balancer's planned name).
    lb_of = {e["target"]: nodes[e["source"]]["name"] for e in graph["edges"]
             if e["kind"] == "fronts" and e["source"] in nodes}
    instances = [n for n in graph["nodes"] if n["kind"] == "instance"]
    # The name the generated Terraform gives each machine, so a mover can create it under that
    # name and the server can later be adopted into the same address (KI-135).
    slugs = machine_slugs([SimpleNamespace(vm_name=n["name"], resource_name=n["id"].split(":", 1)[1])
                           for n in instances])
    machines = []
    for n in instances:
        a = n["attributes"]
        label = n["id"].split(":", 1)[1]
        subnet = nodes.get(edge.get((n["id"], "placed_in")), {}).get("name")
        sg = nodes.get(edge.get((n["id"], "secured_by")), {}).get("name")
        machines.append({
            "name": n["name"], "label": label, "slug": slugs[label], "size": a["instance_type"],
            "windows": a["image_key"].startswith("windows"), "subnet": subnet, "security_group": sg,
            "wave": wave_of.get(n["name"], "wave-1"), "tier": a.get("tier"),
            "volumes": len(a.get("extra_volumes_gib") or []), "lb": lb_of.get(n["id"]),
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


_AZURE_REPLICATE = r'''#!/usr/bin/env bash
# Generated by IaCTranslate: replicate physical servers, Hyper-V and VMs from other clouds (AWS, Google)
# into the planned network with Azure Migrate's replication appliance (agent-based, ADR 0114).
#
# Before running: the replication appliance says "Completed appliance configuration successfully",
# its physical server details list every server below as Validated, and `az login` is done.
# Az.Migrate's New-AzMigrateServerReplication can't do this: its discovery takes VMware or Hyper-V only.
# This calls the Site Recovery API the portal uses (an InMageRcm replicated item) instead.
#
# Usage: azure-replicate.sh <migrate-resource-group> <vault-name> <credential-name> [--dry-run | --attach-nsg]
#   credential-name: the friendly name of the server credential added on the appliance.
#   --attach-nsg: after a test migration or cutover, put each migrated server's network interface in
#   its planned security group. Site Recovery makes its own interfaces with none (ADR 0114). After
#   cutover it also puts a load-balanced server in its planned backend pool (KI-133); test servers
#   (<name>-test) stay out of the pool, so they never take production traffic.
set -euo pipefail
[ $# -ge 3 ] || { sed -n '2,16p' "$0"; exit 2; }
RG="$1"; VAULT="$2"; CRED="$3"; DRY="${4:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
field() { sed -n "s/.*\"$1\": \"\\(.*\\)\".*/\\1/p" "$2"; }

if [ "$DRY" = --attach-nsg ]; then
  for body in "$HERE"/azure-replicate/*.json; do
    name="$(basename "$body" .json)"; nsg="$(field __nsg_id "$body")"; rgid="$(field targetResourceGroupId "$body")"
    pool="$(field __lb_pool_id "$body")"
    for vm in "$name" "$name-test"; do
      nics="$(az vm show --ids "$rgid/providers/Microsoft.Compute/virtualMachines/$vm" \
        --query "networkProfile.networkInterfaces[].id" -o tsv 2>/dev/null || true)"
      for nic in $nics; do
        az network nic update --ids "$nic" --network-security-group "$nsg" --only-show-errors -o none
        echo "$vm: $(basename "$nic") is in $(basename "$nsg")"
        if [ -n "$pool" ] && [ "$vm" = "$name" ]; then
          cfg="$(az network nic show --ids "$nic" --query "ipConfigurations[0].id" -o tsv)"
          az network nic ip-config update --ids "$cfg" --lb-address-pools "$pool" --only-show-errors -o none
          echo "$vm: $(basename "$nic") is in load balancer pool $(echo "$pool" | cut -d/ -f9)/$(basename "$pool")"
        fi
      done
    done
  done
  exit 0
fi
API=2025-01-01; SITES_API=2023-06-06
SUB="$(az account show --query id -o tsv)"
V="/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.RecoveryServices/vaults/$VAULT"
get() { az rest --method get --url "https://management.azure.com$1" --query "$2" -o tsv; }
need() { [ -n "$2" ] && [ "$2" != None ] || { echo "Not found: $1" >&2; exit 1; }; }

FABRIC="$(get "$V/replicationFabrics?api-version=$API" \
  "value[?properties.customDetails.instanceType=='InMageRcm'] | [0].name")"
need "a replication appliance fabric (InMageRcm) in vault $VAULT" "$FABRIC"
CONTAINER="$(get "$V/replicationFabrics/$FABRIC/replicationProtectionContainers?api-version=$API" "value[0].name")"
need "a protection container in $FABRIC" "$CONTAINER"
CONTAINER_PATH="$V/replicationFabrics/$FABRIC/replicationProtectionContainers/$CONTAINER"
POLICY="$(get "$CONTAINER_PATH/replicationProtectionContainerMappings?api-version=$API" \
  "value[?properties.targetProtectionContainerId=='Microsoft Azure'] | [0].properties.policyId")"
need "a replication policy mapped to Azure (the appliance's setup creates one)" "$POLICY"
PROCESS_SERVER="$(get "$V/replicationFabrics/$FABRIC?api-version=$API" \
  "properties.customDetails.processServers[?health=='Normal'] | [0].id")"
need "a healthy process server on the appliance" "$PROCESS_SERVER"
SITE="$(az resource list -g "$RG" --resource-type Microsoft.OffAzure/serverSites --query "[0].id" -o tsv)"
need "the appliance's server site in $RG" "$SITE"
RUN_AS="$(get "$SITE/runasaccounts?api-version=$SITES_API" "value[?properties.displayName=='$CRED'] | [0].id")"
need "credential '$CRED' on the appliance" "$RUN_AS"
CACHE="$(az storage account list -g "$RG" --query "[0].id" -o tsv)"
need "the project's storage account in $RG (replication cache)" "$CACHE"

# The project's cache account refuses key-based access, so Site Recovery writes to it as the vault's
# managed identity (error 28176 without it; ADR 0114). Give the vault one and grant it on that account only.
if [ "$DRY" = --dry-run ]; then
  echo "Would give vault $VAULT a system-assigned identity with Contributor and Storage Blob Data Contributor on $CACHE"
else
  PRINCIPAL="$(az rest --method patch --headers Content-Type=application/json \
    --url "https://management.azure.com$V?api-version=2024-04-01" \
    --body '{"identity":{"type":"SystemAssigned"}}' --query identity.principalId -o tsv)"
  need "the vault's managed identity" "$PRINCIPAL"
  GRANTED=""
  for role in "Contributor" "Storage Blob Data Contributor"; do
    # Filter by principal ID, not --assignee: a new identity isn't in Microsoft Graph for a minute or two.
    query="[?principalId=='$PRINCIPAL' && roleDefinitionName=='$role'].id"
    if [ -z "$(az role assignment list --scope "$CACHE" --query "$query" -o tsv)" ]; then
      az role assignment create --assignee-object-id "$PRINCIPAL" --assignee-principal-type ServicePrincipal \
        --role "$role" --scope "$CACHE" --only-show-errors >/dev/null
      GRANTED=yes
    fi
  done
  echo "Vault identity $PRINCIPAL can use the replication cache $CACHE"
  if [ -n "$GRANTED" ]; then
    # Replication started 10 seconds after the grants still failed with 28176; 3 minutes later it worked.
    echo "Waiting 5 minutes for the new role assignments to take effect..."
    sleep 300
  fi
fi

for body in "$HERE"/azure-replicate/*.json; do
  name="$(basename "$body" .json)"
  display="$(field __display_name "$body")"
  MACHINE="$(get "$SITE/machines?api-version=$SITES_API" "value[?properties.displayName=='$display'] | [0].id")"
  need "discovered server '$display' (add it on the appliance and wait for Validated)" "$MACHINE"
  out="$(mktemp)"
  sed -e "s|__POLICY__|$POLICY|" -e "s|__MACHINE__|$MACHINE|" -e "s|__PROCESS_SERVER__|$PROCESS_SERVER|" \
      -e "s|__RUN_AS__|$RUN_AS|" -e "s|__CACHE__|$CACHE|" \
      -e '/"__display_name"/d' -e '/"__nsg_id"/d' -e '/"__lb_pool_id"/d' "$body" > "$out"
  if [ "$DRY" = --dry-run ]; then echo "== $display"; cat "$out"; rm -f "$out"; continue; fi
  az rest --method put --headers Content-Type=application/json --body "@$out" \
    --url "https://management.azure.com$CONTAINER_PATH/replicationProtectedItems/$name?api-version=$API"
  rm -f "$out"
  echo "Replication requested: $display -> $name (watch: Azure Migrate > Replications)"
done
'''


def _azure_agent(p: dict, rg_id: str, vnet: str, out: Dict[str, object]) -> Dict[str, str]:
    """Agent-based replication bodies (InMageRcm) for physical and other-cloud servers (ADR 0114)."""
    files = {"azure-replicate.sh": _AZURE_REPLICATE}
    for m in p["machines"]:
        name = m["label"].replace("_", "-")[:64]
        body = {"__display_name": m["name"],
                "__nsg_id": _need(out, "security_group_ids", m["security_group"])}
        if m["lb"]:
            # Site Recovery's interface isn't the planned one, so the planned pool link never applies
            # to it; --attach-nsg adds it after cutover (KI-133).
            body["__lb_pool_id"] = _need(out, "lb_backend_pool_ids", m["lb"])
        body["properties"] = {
            "policyId": "__POLICY__",
            "providerSpecificDetails": {
                "instanceType": "InMageRcm",
                "fabricDiscoveryMachineId": "__MACHINE__",
                "processServerId": "__PROCESS_SERVER__",
                "runAsAccountId": "__RUN_AS__",
                "targetResourceGroupId": rg_id,
                "targetNetworkId": vnet,
                "targetSubnetName": _need(out, "subnet_names", m["subnet"]),
                "targetVmName": name,
                "targetVmSize": m["size"],
                "licenseType": "NoLicenseType",
                "linuxLicenseType": "NoLicenseType",
                "disksDefault": {"diskType": "StandardSSD_LRS", "logStorageAccountId": "__CACHE__"},
            }}
        files[f"azure-replicate/{name}.json"] = json.dumps(body, indent=1) + "\n"
    return files


def _azure(p: dict, out: Dict[str, object]) -> Dict[str, str]:
    rg_id = out.get("resource_group_id")
    vnet = out.get("vnet_id")
    if not rg_id or not vnet:
        raise HandoffError("the outputs have no resource_group_id or vnet_id; apply the network first")
    files = _azure_agent(p, str(rg_id), str(vnet), out)
    lines = [
        "# Generated by IaCTranslate: replicate each VMware VM into the planned network with Azure Migrate.",
        "# VMware (agentless) only: Az.Migrate discovers VMware or Hyper-V servers, not physical ones or",
        "# VMs in other clouds. For those use azure-replicate.sh (ADR 0114).",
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
            f"-SourceMachineType VMware -DisplayName {_ps(m['name'])}",
            "New-AzMigrateServerReplication -InputObject $s "
            f"-TargetResourceGroupId {_ps(str(rg_id))} -TargetNetworkId {_ps(str(vnet))} "
            f"-TargetSubnetName {_ps(subnet)} -TargetVMName {_ps(m['label'].replace('_', '-')[:64])} "
            f"-TargetVMSize {_ps(m['size'])} -LicenseType NoLicenseType "
            "-OSDiskID $s.Disk[0].Uuid -DiskType 'StandardSSD_LRS'",
            "",
        ]
    files["azure-migrate-replicate.ps1"] = "\n".join(lines)
    return files


def _gcp(p: dict, out: Dict[str, object]) -> Dict[str, str]:
    network = out.get("network_id")
    if not network:
        raise HandoffError("the outputs have no network_id; apply the network first")
    # The network's own ID names the project it was applied in; Migrate to Virtual Machines adds the
    # host project as a target project under its own ID (ADR 0115).
    found = re.match(r"projects/([^/]+)/", str(network))
    if not found:
        raise HandoffError(f"network_id does not name a project: {network}")
    project_id = found.group(1)
    accounts = out.get("service_account_emails") or {}
    files = {}
    for m in p["machines"]:
        defaults = {
            # Terraform's own name for it, so it can be adopted after cutover (KI-135).
            "vmName": m["slug"],
            "targetProject": f"projects/{project_id}/locations/global/targetProjects/{project_id}",
            "zone": f"{p['region']}-a",
            "machineType": m["size"],
            "networkInterfaces": [{"network": network, "subnetwork": _need(out, "subnet_ids", m["subnet"])}],
            # The planned firewall rules select machines by this tag; without it none of them apply.
            "networkTags": [m["security_group"]] if m["security_group"] else [],
            "diskType": "COMPUTE_ENGINE_DISK_TYPE_BALANCED",
            "licenseType": "COMPUTE_ENGINE_LICENSE_TYPE_DEFAULT",
            "labels": gcp_labels({"migrated-by": "iactranslate", "wave": m["wave"]}),
        }
        if isinstance(accounts, dict) and accounts.get(m["tier"]):
            defaults["serviceAccount"] = accounts[m["tier"]]
        body = {"displayName": m["name"], "computeEngineTargetDefaults": defaults}
        files[f"migrating-vms/{m['label']}.json"] = json.dumps(body, indent=2) + "\n"
    used = sorted({accounts[m["tier"]] for m in p["machines"]
                   if isinstance(accounts, dict) and accounts.get(m["tier"])})
    if used:
        files["gcp-grant-migrate-agent.sh"] = _gcp_grant(project_id, used)
    files["gcp-adopt-migrated.sh"] = _gcp_adopt(p, project_id, _for_each(p["dir"]))
    return files


def _gcp_adopt(p: dict, project_id: str, for_each: bool) -> str:
    """After cutover: import the migrated servers into OpenTofu state, then plan the rest of the project
    around them, so the load balancers `-exclude` skipped are built (KI-135). Stops before applying if
    the plan would replace or destroy anything."""
    zone = f"{p['region']}-a"
    lines = [
        "#!/usr/bin/env bash",
        "# Generated by IaCTranslate: after cutover, bring the migrated servers under OpenTofu so the parts",
        "# of the plan that depend on them, such as load balancers (KI-135), are built around them.",
        "# Run from the project directory, with the same state as the network apply. It imports each",
        "# server, then saves a plan; it applies nothing, and refuses a plan that replaces or destroys.",
        "# The planned data disks stay out: the mover copied the servers' own (ADR 0118).",
        "set -euo pipefail",
        'TF="${TF:-tofu}"',
        f"PROJECT={project_id}",
        f"ZONE={zone}",
        'adopt() {',
        '  if "$TF" state list | grep -qxF "$1"; then echo "$1 is already in the state"',
        '  else "$TF" import "$1" "projects/$PROJECT/zones/$ZONE/instances/$2"; fi',
        '}',
    ]
    for m in p["machines"]:
        lines.append(f"adopt '{_addr('google_compute_instance', m['label'], for_each)}' {m['slug']}")
    disks = [a for m in p["machines"] for a in _disk_excludes("gcp", m, for_each)]
    lines += [
        f'"$TF" plan -input=false -out=adopt.tfplan {" ".join(shlex.quote(a) for a in disks)}'.rstrip(),
        'if "$TF" show -no-color adopt.tfplan | grep -E "must be replaced|will be destroyed"; then',
        '  rm -f adopt.tfplan',
        '  echo "Stopped: the plan above would replace or destroy a migrated server. Nothing was applied." >&2',
        '  exit 1',
        'fi',
        'echo "No server is replaced or destroyed. Check the plan above, then run: $TF apply adopt.tfplan"',
    ]
    return "\n".join(lines) + "\n"


def _gcp_grant(project_id: str, accounts: List[str]) -> str:
    """The clone runs as Migrate to VMs' service agent, which must be allowed to attach each
    planned service account, or the clone fails with "does not have access to service account" (KI-138)."""
    lines = [
        "#!/usr/bin/env bash",
        "# Generated by IaCTranslate: let Migrate to Virtual Machines' service agent attach the planned",
        "# service accounts to the servers it creates (KI-138). Run once, after the API is enabled",
        "# (the agent exists from then on), before the first clone.",
        "set -euo pipefail",
        f"PROJECT={project_id}",
        'NUMBER=$(gcloud projects describe "$PROJECT" --format="value(projectNumber)")',
        'AGENT="serviceAccount:service-${NUMBER}@gcp-sa-vmmigration.iam.gserviceaccount.com"',
    ]
    for sa in accounts:
        lines.append(f'gcloud iam service-accounts add-iam-policy-binding {sa} --project "$PROJECT" '
                     '--member "$AGENT" --role roles/iam.serviceAccountUser --condition=None >/dev/null')
        lines.append(f'echo "granted on {sa}"')
    return "\n".join(lines) + "\n"


_WRITERS = {"aws": _aws, "azure": _azure, "gcp": _gcp}


def _for_each(project: Path) -> bool:
    compute = (project / "compute.tf").read_text() if (project / "compute.tf").exists() else ""
    return 'for_each = local.vms' in compute


def _addr(kind: str, key: str, for_each: bool, many: str = "vm") -> str:
    return f'{kind}.{many}["{key}"]' if for_each else f"{kind}.{key}"


_DISKS = {"aws": ("aws_ebs_volume", "aws_volume_attachment"),
          "azure": ("azurerm_managed_disk", "azurerm_virtual_machine_data_disk_attachment"),
          "gcp": ("google_compute_disk", "google_compute_attached_disk")}


def _disk_excludes(target: str, m: dict, for_each: bool) -> List[str]:
    """The mover copies each server's data disks; the planned empty ones would sit beside them (ADR 0118)."""
    keys = [f"{m['label']}_data_{i + 1}" for i in range(m["volumes"])]
    return [f"-exclude={_addr(kind, key, for_each, 'data')}" for key in keys for kind in _DISKS.get(target, ())]


def exclude_args(project: Path) -> List[str]:
    """OpenTofu `-exclude` arguments that leave every machine, and its data disks, to the mover."""
    p = _load(project)
    for_each = _for_each(project)
    # Azure Migrate makes each server's network interface itself, so the planned one (and its group link)
    # would be left unused (ADR 0114); `azure-replicate.sh --attach-nsg` puts the new one in the group.
    kinds = {"aws": ["aws_instance"], "gcp": ["google_compute_instance"],
             "azure": ["azurerm_linux_virtual_machine", "azurerm_windows_virtual_machine",
                       "azurerm_network_interface", "azurerm_network_interface_security_group_association"],
             }.get(p["target"], [])
    args = []
    for m in p["machines"]:
        for kind in kinds:
            if kind == "azurerm_windows_virtual_machine" and not m["windows"]:
                continue
            if kind == "azurerm_linux_virtual_machine" and m["windows"]:
                continue
            args.append(f"-exclude={_addr(kind, m['label'], for_each)}")
        args += _disk_excludes(p["target"], m, for_each)
    return args


def build_handoff(project: Path, outputs: Path) -> Dict[str, str]:
    """The mover's input files for `project`, keyed by path under `handoff/`."""
    p = _load(project)
    if p["target"] not in SUPPORTED:
        raise HandoffError(f"no server mover hand-off for {p['target']} (only {', '.join(SUPPORTED)})")
    if not p["machines"]:
        raise HandoffError("the project has no machines")
    p["dir"] = project
    files = _WRITERS[p["target"]](p, _outputs(outputs))
    files["exclude.args"] = "\n".join(exclude_args(project)) + "\n"
    return files


def write_handoff(project: Path, outputs: Path) -> List[Path]:
    written = []
    for rel, text in build_handoff(project, outputs).items():
        path = project / "handoff" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if path.suffix == ".sh":
            path.chmod(0o755)
        written.append(path)
    return written
