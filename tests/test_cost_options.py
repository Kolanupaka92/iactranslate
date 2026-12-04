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
    oracle = estimate_costs(_plan("oci"))
    assert oracle.commitments == [] and "No commitment pricing" in oracle.commitments_note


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


def _sku(desc, usage, group, price, region="us-central1"):
    units, nanos = int(price), round((price - int(price)) * 1e9)
    return {"description": desc, "serviceRegions": [region],
            "category": {"usageType": usage, "resourceFamily": "Compute", "resourceGroup": group},
            "pricingInfo": [{"pricingExpression": {
                "tieredRates": [{"unitPrice": {"units": str(units), "nanos": nanos}}]}}]}


#: As Google's Cloud Billing Catalog gave them for us-central1 on 3 Dec 2026.
CATALOG = [
    _sku("E2 Instance Core running in Americas", "OnDemand", "CPU", 0.021811),
    _sku("E2 Instance Ram running in Americas", "OnDemand", "RAM", 0.002923),
    _sku("Commitment v1: E2 Cpu in Americas for 1 Year", "Commit1Yr", "CPU", 0.013741),
    _sku("Commitment v1: E2 Ram in Americas for 1 Year", "Commit1Yr", "RAM", 0.001842),
    _sku("Commitment v1: E2 Cpu in Americas for 3 Year", "Commit3Yr", "CPU", 0.009815),
    _sku("Commitment v1: E2 Ram in Americas for 3 Year", "Commit3Yr", "RAM", 0.001316),
    _sku("Commitment v1: Memory-optimized Cpu in Americas for 1 Year", "Commit1Yr", "CPU", 0.0198),
    _sku("Commitment v1: Memory-optimized Ram in Americas for 1 Year", "Commit1Yr", "RAM", 0.0029),
    _sku("Commitment v1: E2 Cpu in Europe for 1 Year", "Commit1Yr", "CPU", 0.015120, region="europe-west1"),
]


@pytest.fixture
def google_catalog(monkeypatch):
    monkeypatch.setenv("IACTRANSLATE_GCP_BILLING_API_KEY", "test-key")
    monkeypatch.setattr(pricing, "_gcp_fetch_skus", lambda key: CATALOG)


def test_google_committed_use_is_priced_from_the_catalog(google_catalog):
    # e2-standard-2: 2 vCPU, 8 GB.
    on_demand = pricing._gcp_hourly("e2-standard-2", "us-central1")
    one = pricing._gcp_commitment("e2-standard-2", "us-central1", 1)
    three = pricing._gcp_commitment("e2-standard-2", "us-central1", 3)
    assert one == pytest.approx(2 * 0.013741 + 8 * 0.001842, abs=1e-6)
    assert three == pytest.approx(2 * 0.009815 + 8 * 0.001316, abs=1e-6)
    # Google's published resource-based discounts: 37% for 1 year, 55% for 3.
    assert round(1 - one / on_demand, 2) == 0.37 and round(1 - three / on_demand, 2) == 0.55


def test_google_commitments_need_the_region_and_skip_shared_core(google_catalog):
    assert pricing._gcp_commitment("e2-standard-2", "asia-south1", 1) is None   # no price there
    assert pricing._gcp_commitment("e2-standard-2", "europe-west1", 1) is None  # Cpu but no Ram
    assert pricing._gcp_commitment("e2-medium", "us-central1", 1) is None       # shared core


def test_google_memory_optimised_stays_on_demand(google_catalog):
    # Published as "Memory-optimized", without the M1 family name: not matched by guesswork.
    assert pricing._gcp_commitment("m1-ultramem-40", "us-central1", 1) is None


def test_google_commitments_reach_the_estimate(monkeypatch):
    monkeypatch.setattr(pricing, "live_commitment_hourly",
                        lambda cloud, itype, region, years: {1: 0.05, 3: 0.03}[years] if cloud == "gcp" else None)
    one, three = estimate_costs(_plan("gcp", os_="Ubuntu 22.04")).commitments
    assert one.instrument == "Committed use discounts (resource-based)" and three.saving_pct > one.saving_pct
