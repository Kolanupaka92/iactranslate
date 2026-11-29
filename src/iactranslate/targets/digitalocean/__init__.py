"""DigitalOcean target — Droplet/VPC/Firewall via Terraform digitalocean provider.

Capabilities are narrower than AWS/Azure/GCP, like OCI: no live pricing
integration and no Pulumi renderer exist yet, so `capabilities` only
advertises what's actually implemented.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from ...models import IngressRule, SubnetTier, Tier
from ..base import (
    CAP_GITOPS,
    CAP_PRICED,
    CAP_TERRAFORM,
    TEMPLATE_MAP,
    InstanceSpec,
    smallest_fit,
)
from . import mapping
from .catalog import DEDICATED_REGIONS, INSTANCE_CATALOG, KNOWN_REGIONS, index, offered_in


class DigitalOceanTarget:
    name = "digitalocean"
    default_region = "nyc3"
    vpc_cidr = mapping.VPC_CIDR
    template_dir = Path(__file__).parent / "templates"
    capabilities = frozenset({CAP_PRICED, CAP_TERRAFORM, CAP_GITOPS})
    template_map: Dict[str, str] = TEMPLATE_MAP
    default_ingress: Dict[str, List[IngressRule]] = mapping.DEFAULT_INGRESS

    def __init__(self) -> None:
        self._index = index()

    def instance_exists(self, name: str) -> bool:
        return name in self._index

    def instance_names(self) -> List[str]:
        return [i.name for i in INSTANCE_CATALOG]

    def smallest_fit(
        self,
        vcpu: float,
        memory_gib: float,
        steady_cpu: bool = False,
        region: Optional[str] = None,
    ) -> InstanceSpec:
        catalog = [i for i in INSTANCE_CATALOG if offered_in(i, region)]
        return smallest_fit(catalog, vcpu, memory_gib, steady_cpu)

    def offered_in(self, name: str, region: Optional[str]) -> bool:
        """Whether a size can be made in a region: not every size is everywhere."""
        spec = self._index.get(name)
        return spec is None or offered_in(spec, region)

    def regional_note(self, name: str, region: Optional[str], steady_cpu: bool) -> Optional[str]:
        spec = self._index.get(name)
        if steady_cpu and spec and spec.shared_cpu and region in KNOWN_REGIONS and region not in DEDICATED_REGIONS:
            return (f"Dedicated-CPU sizes aren't offered in {region}, so this database or cache is on a "
                    f"shared CPU; for dedicated, use {', '.join(sorted(DEDICATED_REGIONS))}.")
        return None

    def spec_of(self, name: str) -> Optional[InstanceSpec]:
        return self._index.get(name)

    def cost_of(self, instance_name: str) -> float:
        spec = self._index.get(instance_name)
        return spec.monthly_usd if spec else 0.0

    def image_key(self, os: Optional[str]) -> str:
        return mapping.image_key(os)

    def image_reference(self, image_key: str) -> Dict[str, object]:
        return mapping.image_reference(image_key)

    def min_boot_gib(self, image_key: str) -> int:
        return 10  # bundled with the Droplet size; not set by the template

    def subnet_tier_for_tier(self, tier: Tier) -> SubnetTier:
        return mapping.SUBNET_BY_TIER.get(tier, SubnetTier.PRIVATE)

    def sg_for_tier(self, tier: Tier) -> str:
        return mapping.SG_BY_TIER.get(tier, "app-fw")
