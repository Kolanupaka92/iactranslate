"""DigitalOcean Droplet size catalog (approx nyc3 on-demand USD/hr).

Unlike OCI's Flex shapes, DigitalOcean Droplet sizes are real, stable, named
slugs (`s-2vcpu-4gb`, `m-4vcpu-32gb`) that have existed unchanged for years —
no synthetic catalog key needed here, `name` is the actual Terraform `size`
value. "s-" is Basic (shared CPU, general purpose); "g-" is General Purpose and "m-"
Memory-Optimized, both with dedicated CPU. 40 vCPU and 256 GiB are the most any
of them offers.

Pricing: converted from DigitalOcean's published monthly rates (/730 hours) —
ballpark, like every other catalog in this codebase. Production sizing should
use DigitalOcean's own pricing page.

**Not every size is sold in every region** (ADR 0107). Read from the sizes API
on 29 Nov 2026: the dedicated-CPU sizes up to 4 vCPU were in blr1, lon1, nyc1,
sfo2 and sfo3 only, not in nyc3, the default. A new account was offered nothing
larger than 8 vCPU / 32 GiB, so the larger sizes below were not seen there:
they are taken on trust.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from ..base import InstanceSpec

_BASIC = frozenset({"ams3", "blr1", "fra1", "lon1", "nyc1", "nyc2", "nyc3", "sfo2", "sfo3", "sgp1", "syd1", "tor1"})
#: Where the dedicated-CPU sizes up to 4 vCPU are offered.
DEDICATED_REGIONS = frozenset({"blr1", "lon1", "nyc1", "sfo2", "sfo3"})
#: Regions per size, as the sizes API listed them on 29 Nov 2026. A size not
#: here was not offered to the account that read it: a dedicated one is taken to
#: be where the others are.
SIZE_REGIONS: Dict[str, frozenset] = {
    **{n: _BASIC for n in ("s-1vcpu-1gb", "s-1vcpu-2gb", "s-2vcpu-2gb", "s-2vcpu-4gb", "s-4vcpu-8gb", "s-8vcpu-16gb")},
    **{n: DEDICATED_REGIONS for n in ("c-2", "c-4", "g-2vcpu-8gb", "g-4vcpu-16gb", "m-2vcpu-16gb", "m-4vcpu-32gb")},
}
#: Every region the API listed; a region outside it is taken on trust.
KNOWN_REGIONS = frozenset({"ams3", "atl1", "blr1", "fra1", "lon1", "mem1", "mkc1", "nyc1", "nyc2",
                           "nyc3", "ric1", "sfo2", "sfo3", "sgp1", "syd1", "tor1"})

INSTANCE_CATALOG: List[InstanceSpec] = [
    # Basic (shared CPU, general purpose).
    InstanceSpec("s-1vcpu-1gb", 1, 1.0, "s", 0.0082, shared_cpu=True),
    InstanceSpec("s-1vcpu-2gb", 1, 2.0, "s", 0.0164, shared_cpu=True),
    InstanceSpec("s-2vcpu-2gb", 2, 2.0, "s", 0.0247, shared_cpu=True),
    InstanceSpec("s-2vcpu-4gb", 2, 4.0, "s", 0.0329, shared_cpu=True),
    InstanceSpec("s-4vcpu-8gb", 4, 8.0, "s", 0.0658, shared_cpu=True),
    InstanceSpec("s-8vcpu-16gb", 8, 16.0, "s", 0.1315, shared_cpu=True),
    # Dedicated CPU, the smallest that are (CPU-optimized, then general purpose).
    InstanceSpec("c-2", 2, 4.0, "c", 0.0575),
    InstanceSpec("c-4", 4, 8.0, "c", 0.1151),
    InstanceSpec("g-2vcpu-8gb", 2, 8.0, "g", 0.0863),
    InstanceSpec("g-4vcpu-16gb", 4, 16.0, "g", 0.1726),
    # Memory-optimized (database/cache tiers).
    InstanceSpec("m-2vcpu-16gb", 2, 16.0, "m", 0.1151),
    InstanceSpec("m-4vcpu-32gb", 4, 32.0, "m", 0.2301),
    InstanceSpec("m-8vcpu-64gb", 8, 64.0, "m", 0.4603),
    InstanceSpec("m-16vcpu-128gb", 16, 128.0, "m", 0.9205),
    InstanceSpec("m-24vcpu-192gb", 24, 192.0, "m", 1.3808),
    InstanceSpec("m-32vcpu-256gb", 32, 256.0, "m", 1.8411),
    # General purpose (dedicated CPU), for what the Basic sizes can't hold.
    InstanceSpec("g-16vcpu-64gb", 16, 64.0, "g", 0.6904),
    InstanceSpec("g-32vcpu-128gb", 32, 128.0, "g", 1.3808),
    InstanceSpec("g-40vcpu-160gb", 40, 160.0, "g", 1.7260),
]


def offered_in(spec: InstanceSpec, region: Optional[str]) -> bool:
    """Whether a size is sold in a region, as far as the sizes API showed."""
    if not region or region not in KNOWN_REGIONS:
        return True
    # A dedicated size the API did not show is taken to be where the others are:
    # counting it as everywhere put a 2 GiB database in nyc3 on a 64 GiB machine.
    regions = SIZE_REGIONS.get(spec.name) or (None if spec.shared_cpu else DEDICATED_REGIONS)
    return regions is None or region in regions


def index() -> Dict[str, InstanceSpec]:
    return {i.name: i for i in INSTANCE_CATALOG}
