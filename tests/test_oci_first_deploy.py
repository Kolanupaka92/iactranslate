"""What the first real Oracle Cloud deployment refused or left unreachable (ADR 0103).

Author: Sai Kolanupaka
"""
from __future__ import annotations

import re

import pytest

from iactranslate.agents import build_migration_plan
from iactranslate.graph import assign_subnets
from iactranslate.models import NormalizedVM
from iactranslate.renderers import render
from iactranslate.targets import get_target

OCI = get_target("oci")
LAYOUTS = ["terraform", "terraform-foreach"]


def _vm(name, cpu=2, memory=8, os="Ubuntu 22.04"):
    return NormalizedVM(vm_name=name, cpu=cpu, memory_gib=memory, disks_gib=[30], os=os)


ESTATE = [_vm("prod-web-01", memory=4), _vm("prod-web-02", os="Windows Server 2022"),
          _vm("prod-app-01"), _vm("prod-app-02"), _vm("prod-db-01", memory=16)]


def _plan(*vms):
    return build_migration_plan(list(vms or ESTATE), "ocitest", OCI)


@pytest.mark.parametrize("cpu,memory", [(2, 4), (2, 8), (4, 16), (8, 64), (16, 256), (128, 1024)])
def test_every_size_is_a_shape_a_new_tenancy_can_run(cpu, memory):  # its E4 limit is 0
    c = _plan(_vm("x", cpu, memory)).compute[0]
    assert c.instance_type.startswith("VM.Standard.E5.Flex-")


def test_machines_behind_the_public_load_balancer_are_private():
    plan = _plan()
    web = {c.vm_name for c in plan.compute if c.tier.value == "web"}
    private = {s.resource_name for s in plan.network.subnets if s.tier.value == "private"}
    assert web and all(assign_subnets(plan)[vm] in private for vm in web)
    assert plan.network.nat_gateway


def test_web_machines_alone_still_get_a_way_out():
    plan = _plan(_vm("prod-web-01"), _vm("prod-web-02"))
    assert all(c.tier.value == "web" for c in plan.compute)
    assert plan.network.nat_gateway
    assert 'resource "oci_core_nat_gateway" "main"' in render("terraform", plan, OCI)["networking.tf"]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_each_load_balancer_lets_in_its_own_listeners(layout):
    plan = _plan()
    text = render(layout, plan, OCI)["loadbalancer.tf"]
    for lb in plan.network.load_balancers:
        body = re.search(rf'"oci_load_balancer_load_balancer" "{lb.resource_name}" {{(.*?)^}}', text, re.S | re.M)
        assert f"oci_core_network_security_group.{lb.resource_name}.id" in body.group(1)
        source = "0.0.0.0/0" if lb.internet_facing else plan.network.vpc_cidr
        for listener in lb.listeners:
            rule = re.search(rf'"{lb.resource_name}_in_{listener.listener_port}" {{(.*?)^}}', text, re.S | re.M)
            assert rule and f'source                    = "{source}"' in rule.group(1)
            assert f"min = {listener.listener_port}" in rule.group(1)
    assert any(not lb.internet_facing for lb in plan.network.load_balancers)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_default_security_list_lets_nothing_in_but_icmp(layout):  # Oracle's opens SSH to all
    text = render(layout, _plan(), OCI)["networking.tf"]
    block = re.search(r'resource "oci_core_default_security_list" "main" \{(.*?)^}', text, re.S | re.M).group(1)
    assert "manage_default_resource_id = oci_core_vcn.main.default_security_list_id" in block
    ingress = re.findall(r"ingress_security_rules \{(.*?)\n  }", block, re.S)
    assert ingress and all('protocol = "1"' in r for r in ingress)
    assert 'protocol    = "all"' in block  # all traffic out


# --- second round (ADR 0104) ---------------------------------------------------------


def _disks(*disks):
    return NormalizedVM(vm_name="db-01", cpu=2, memory_gib=16, os="Ubuntu 22.04", disks_gib=list(disks))


def test_data_disks_are_at_least_the_50_gb_oracle_makes():
    c = _plan(_disks(50, 10, 20, 80)).compute[0]
    assert c.extra_volumes_gib == [50, 50, 80]
    assert "2 data disks of 10, 20 GiB planned at 50 GiB" in c.reason
    assert not c.disk_too_large
    assert "size_in_gbs          = 10" not in render("terraform", _plan(_disks(50, 10)), OCI)["storage.tf"]


def test_other_clouds_keep_small_data_disks():
    aws = get_target("aws")
    assert build_migration_plan([_disks(50, 10)], "p", aws).compute[0].extra_volumes_gib == [10]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_machines_spread_across_availability_domains_and_disks_follow(layout):
    plan = _plan()
    files = render(layout, plan, OCI)
    compute, storage = files["compute.tf"], files["storage.tf"]
    if layout == "terraform":
        picks = re.findall(r"availability_domains, (\d+)\)\.name", compute)
        assert len(picks) == len(plan.compute) and set(picks) == {"0", "1"}
        assert "availability_domains[0]" not in storage
    else:
        picks = re.findall(r"^ +ad_index +=\s+(\d+)$", compute, re.M)
        assert len(picks) == len(plan.compute) and set(picks) == {"0", "1"}
        assert "availability_domains, each.value.ad_index).name" in compute
    assert compute.count("ignore_changes = [source_details[0].source_id, availability_domain]") == (
        len(plan.compute) if layout == "terraform" else 1)
