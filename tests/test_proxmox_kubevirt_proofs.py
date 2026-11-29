"""What the first real Proxmox VE and KubeVirt deployments showed (ADR 0112).

Author: Sai Kolanupaka
"""
from __future__ import annotations

import json
import re

import pytest

from iactranslate.agents import build_migration_plan
from iactranslate.models import NormalizedVM
from iactranslate.renderers import render
from iactranslate.targets import get_target

PVE = get_target("proxmox")


def _vms(*names):
    return [NormalizedVM(vm_name=n, cpu=1, memory_gib=1, os="Ubuntu 22.04", disks_gib=[8]) for n in names]


def _plan(target=PVE, names=("prod-web-01", "prod-web-02", "prod-app-01")):
    return build_migration_plan(_vms(*names), "small", target)


@pytest.mark.parametrize("layout", ["terraform", "terraform-foreach"])
def test_every_vm_firewall_is_on_and_drops_what_its_group_does_not_allow(layout):
    # Seen: rules created, firewall off, a web VM answered SSH and ping.
    files = render(layout, _plan(), PVE)
    compute = files["compute.tf"]
    opts = re.findall(r'resource "proxmox_virtual_environment_firewall_options" "\w+" \{(.*?)^}', compute, re.S | re.M)
    assert opts and all('enabled       = true' in o and 'input_policy  = "DROP"' in o for o in opts)
    assert len(opts) == (3 if layout == "terraform" else 1)


def test_the_datacenter_firewall_is_on_without_closing_the_hosts():
    files = render("terraform", _plan(), PVE)
    dc = re.search(r'resource "proxmox_virtual_environment_cluster_firewall" "main" \{(.*?)^}',
                   files["security.tf"], re.S | re.M).group(1)
    assert "count         = var.manage_datacenter_firewall ? 1 : 0" in dc
    assert 'enabled       = true' in dc and 'input_policy  = "ACCEPT"' in dc  # host management unchanged
    assert 'variable "manage_datacenter_firewall"' in files["variables.tf"]


@pytest.mark.parametrize("target", ["proxmox", "nutanix"])
@pytest.mark.parametrize("cpu,gib,shape", [(1, 1, "small-1x1"), (1, 2, "small-1x2"), (2, 4, "small-2x4"),
                                           (1, 4, "std-1x4")])
def test_small_vms_keep_their_memory_on_a_hypervisor(target, cpu, gib, shape):  # 1 GiB was planned at 4
    vm = NormalizedVM(vm_name="prod-web-01", cpu=cpu, memory_gib=gib, os="Ubuntu 22.04", disks_gib=[40])
    assert build_migration_plan([vm], "p", get_target(target)).compute[0].instance_type == shape


def test_a_raised_boot_disk_names_the_rule_that_raised_it():
    reason = _plan(names=("prod-web-01",)).compute[0].reason
    assert "Boot disk raised from 8 to 30 GiB: the smallest this tool plans (the image needs at least 10 GiB)" \
        in reason


def test_kubevirt_vms_use_a_run_strategy_not_the_deprecated_running():
    # Seen: "Warning: spec.running is deprecated, please use spec.runStrategy instead."
    aws = get_target("aws")
    vms = json.loads(render("kubernetes", _plan(aws), aws)["virtualmachines.json"])["items"]
    assert vms and all(v["spec"]["runStrategy"] == "Always" and "running" not in v["spec"] for v in vms)
