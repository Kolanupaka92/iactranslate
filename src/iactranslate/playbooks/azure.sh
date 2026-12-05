# ---- Azure: Azure Migrate, agent-based (MOP-AZ-MIGRATE, ADR 0114, 0118, 0121) ---------------------
# Sign in first: `az login` and `az account set --subscription <id>`.
# One step can't be scripted: the replication appliance runs on the source side and is registered in
# a browser. The appliance phase prints what to do and waits until Azure sees it.
PHASES=(preflight network appliance replicate test cutover finalize)
EXTRA_PHASES=(cleanup-trial)
SETTINGS='  --migrate-rg <group>    resource group of the Azure Migrate project (required)
  --vault <name>          its Recovery Services vault (required)
  --credential <name>     friendly name of the server credential added on the appliance (required)
  --skip-test yes         go from replication straight to cutover'

ARM=https://management.azure.com
SR_API=2025-01-01
arm() {  # arm <method> <path> [json body]: nothing secret goes through here
  if [ "$1" = GET ]; then az rest --method get --url "$ARM$2" -o json
  else local b="${3:-}"; [ -n "$b" ] || b='{}'
       az rest --method "$1" --url "$ARM$2" --headers Content-Type=application/json --body "$b" -o json; fi
}
vault() { printf '/subscriptions/%s/resourceGroups/%s/providers/Microsoft.RecoveryServices/vaults/%s' \
  "$(az account show --query id -o tsv)" "$(must migrate-rg "the Azure Migrate project's resource group")" \
  "$(must vault "the project's Recovery Services vault")"; }
container() {
  local v f c; v="$(vault)"
  f="$(arm GET "$v/replicationFabrics?api-version=$SR_API" | py '([x["name"] for x in d["value"] if x["properties"].get("customDetails",{}).get("instanceType")=="InMageRcm"] or [""])[0]')"
  [ -n "$f" ] || return 1
  c="$(arm GET "$v/replicationFabrics/$f/replicationProtectionContainers?api-version=$SR_API" | py '(d["value"] or [{"name":""}])[0]["name"]')"
  [ -n "$c" ] && printf '%s/replicationFabrics/%s/replicationProtectionContainers/%s' "$v" "$f" "$c"
}
items() { local b; for b in handoff/azure-replicate/*.json; do basename "$b" .json; done; }
item() { printf '%s/replicationProtectedItems/%s' "$(container)" "$1"; }
# Wait until every replicated server allows an operation (Azure lists what each may do next).
allowed() { local i; for i in $(items); do
  arm GET "$(item "$i")?api-version=$SR_API" | py 'a[0] in d["properties"].get("allowedOperations",[])' "$1" | grep -qx True || return 1
done; }
each() {  # each <operation> <json body>: POST it for every replicated server
  local i; for i in $(items); do arm POST "$(item "$i")/$1?api-version=$SR_API" "$2" >/dev/null; note "$1: $i"; done; }

phase_preflight() {
  need az "Azure"; need python3 "reading API answers"; need "$TF" "the network"
  az account show --query name -o tsv >/dev/null 2>&1 || die "not signed in to Azure: run az login"
  note "subscription $(az account show --query name -o tsv), location $REGION"
  must migrate-rg "the Azure Migrate project's resource group (created in the appliance phase)" >/dev/null
  must vault "its Recovery Services vault" >/dev/null; must credential "the appliance's server credential name" >/dev/null
}

phase_appliance() {
  if container >/dev/null 2>&1; then note "the replication appliance is registered"; else
    cat <<EOF
   By hand, once (MOP-AZ-MIGRATE steps 1, 3 to 6; about an hour):
   1. Each source server: an OS on Microsoft's list, the Azure Linux agent installed (KI-131).
   2. Portal: Azure Migrate > Create project in group $(opt migrate-rg), then Discover > Azure VM >
      "Physical or other" > location $REGION > Create resources. Copy the registration key.
   3. A Windows Server 2022 appliance with 8 cores, 16 GB, 600 GB free, reaching every source on
      443 and 9443. Run Microsoft's DRInstaller.ps1 on it, then https://localhost:44368 (KI-125 to 128).
   4. Add credential '$(opt credential)' and each server below by address, until all are Validated.
EOF
    local m n; for m in "${MACHINES[@]}"; do IFS='|' read -r n _ _ <<<"$m"; note "   - $n"; done
    note "Waiting for the appliance to register (checked every minute; Ctrl-C and run again any time)."
    wait_until "the replication appliance" 720 60 container
  fi
  discovered() {
    local site m n; site="$(az resource list -g "$(opt migrate-rg)" --resource-type Microsoft.OffAzure/serverSites --query "[0].id" -o tsv)"
    [ -n "$site" ] || return 1
    local names; names="$(arm GET "$site/machines?api-version=2023-06-06" | py '"\n".join(x["properties"].get("displayName","") for x in d.get("value",[]))')"
    for m in "${MACHINES[@]}"; do IFS='|' read -r n _ _ <<<"$m"; grep -qxF "$n" <<<"$names" || return 1; done
  }
  wait_until "every server to be discovered by the appliance" 120 60 discovered
  note "all servers discovered"
}

phase_replicate() {
  handoff/azure-replicate.sh "$(opt migrate-rg)" "$(opt vault)" "$(opt credential)"
  protected() { local i; for i in $(items); do
    [ "$(arm GET "$(item "$i")?api-version=$SR_API" | py 'd["properties"].get("protectionState")')" = Protected ] || return 1; done; }
  wait_until "replication (Protected)" 480 60 protected
}

phase_test() {
  [ -z "$(opt skip-test)" ] || { note "skipped (--skip-test)"; return; }
  local vnet; vnet="$(py 'd["vnet_id"]["value"]' < outputs.json)"
  each testFailover "$(python3 -c 'import json,sys; print(json.dumps({"properties": {"failoverDirection": "PrimaryToRecovery",
    "networkType": "VmNetworkAsInput", "networkId": sys.argv[1],
    "providerSpecificDetails": {"instanceType": "InMageRcm", "networkId": sys.argv[1]}}}))' "$vnet")"
  wait_until "the test migration" 120 60 allowed TestFailoverCleanup
  handoff/azure-replicate.sh "$(opt migrate-rg)" "$(opt vault)" "$(opt credential)" --attach-nsg
  note "Test servers are running ('<name>-test'). Check size, subnet, security group and boot now."
  confirm "Clean up the test servers?"
  each testFailoverCleanup '{"properties":{"comments":"iactranslate playbook: test checked"}}'
  wait_until "the test clean-up" 60 30 allowed UnplannedFailover
}

phase_cutover() {
  confirm "Cutover shuts each source server down, copies it a last time and starts it in Azure."
  each unplannedFailover '{"properties":{"failoverDirection":"PrimaryToRecovery","sourceSiteOperations":"Required","providerSpecificDetails":{"instanceType":"InMageRcm","performShutdown":"true"}}}'
  wait_until "the cutover" 120 60 allowed Commit
  each failoverCommit '{}'
  handoff/azure-replicate.sh "$(opt migrate-rg)" "$(opt vault)" "$(opt credential)" --attach-nsg
  note "Servers are in their planned security groups, and load-balanced ones in their pools (KI-133)."
}

phase_finalize() {
  confirm "Stop replication? The Azure servers stay; the copies from the source stop."
  each remove '{"properties":{"disableProtectionReason":"MigrationComplete"}}'
  note "Replication removed. Delete the source servers and the appliance when you are sure."
}

phase_cleanup_trial() {
  confirm "TRIAL ONLY: delete everything this project built in Azure, migrated servers included."
  # shellcheck disable=SC2046
  "$TF" destroy -input=false -auto-approve $(cat handoff/exclude.args)
  note "Then delete the migrated servers' own resources and group $(opt migrate-rg) (MOP-AZ-MIGRATE step 10)."
}

main "$@"
