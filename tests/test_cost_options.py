"""Cost options beside the on-demand estimate (ADR 0110).

Author: Sai Kolanupaka
"""
from __future__ import annotations

import pytest

from iactranslate import pricing
from iactranslate.agents import build_migration_plan
from iactranslate.costing import compare_onprem, estimate_costs
from iactranslate.models import NormalizedVM
from iactranslate.targets import get_target


def _plan(target="azure", live=True, os_="Windows Server 2022", n=2):
    vms = [NormalizedVM(vm_name=f"app-{i}", cpu=2, memory_gib=8, os=os_, disks_gib=[64]) for i in range(n)]
    plan = build_migration_plan(vms, "p", get_target(target))
    return plan.model_copy(update={"live_pricing_requested": live})


@pytest.fixture
def commitments(monkeypatch):
    """Commitment prices as Azure's API gave them for Standard_D2as_v5 in eastus."""
    rates = {1: 0.053082, 3: 0.03398}
    monkeypatch.setattr(pricing, "live_commitment_hourly",
                        lambda cloud, itype, region, years: rates[years] if cloud == "azure" else None)


def test_commitments_are_shown_beside_the_estimate_never_applied(commitments):
    costs = estimate_costs(_plan())
    one, three = costs.commitments
    assert (one.years, three.years) == (1, 3) and one.instrument == "Reserved VM Instances"
    assert three.saving_pct > one.saving_pct > 0 and three.total_monthly < one.total_monthly < costs.total
    assert costs.total == round(costs.compute + costs.storage + costs.windows_licensing
                                + costs.load_balancers + costs.nat, 2)  # on-demand, unchanged
    assert one.machines_priced == one.machines_total == 2


def test_no_commitments_without_live_pricing_and_none_invented(commitments):
    costs = estimate_costs(_plan(live=False))
    assert costs.commitments == [] and "IACTRANSLATE_PRICING=live" in costs.commitments_note
    gcp = estimate_costs(_plan("gcp"))
    assert gcp.commitments == [] and "not priced yet" in gcp.commitments_note


def test_a_size_with_no_commitment_price_stays_on_demand(monkeypatch):
    monkeypatch.setattr(pricing, "live_commitment_hourly", lambda *a: None)
    costs = estimate_costs(_plan())
    assert costs.commitments == [] and "returned no" in costs.commitments_note


def test_own_windows_licences_on_azure_and_dedicated_hosts_elsewhere():
    azure = estimate_costs(_plan(live=False))
    assert azure.own_licences.applies
    assert azure.own_licences.total_monthly == round(azure.total - azure.windows_licensing, 2)
    aws = estimate_costs(_plan("aws", live=False))
    assert not aws.own_licences.applies and "dedicated hosts" in aws.own_licences.note
    assert estimate_costs(_plan(live=False, os_="Ubuntu 22.04")).own_licences is None  # nothing to bring


def test_on_premises_cost_is_compared_not_assumed():
    costs = estimate_costs(_plan(live=False))
    assert costs.onprem is None
    cmp = compare_onprem(costs, 100.0).onprem
    assert cmp.difference_monthly == round(costs.total - 100.0, 2) and "more than on-premises" in cmp.note
