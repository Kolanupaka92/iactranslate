"""Render a validated MigrationPlan into Terraform files via Jinja2.

No AI writes Terraform — templates do, deterministically. `build_files` returns
a mapping of {filename: content} which the packager writes to disk / zips.
"""
from __future__ import annotations

import hashlib
import os
import re
from collections import OrderedDict, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from ..costing import estimate_costs
from ..graph import NodeKind, assign_subnets, build_graph, public_instances
from ..hybrid import SUMMARY_PREFIX, HybridPlan
from ..identity import (
    SSM_MANAGED_POLICY,
    IdentityMode,
    roles_for,
)
from ..identity import notes as identity_notes
from ..identity import supported as identity_supported
from ..landing_zone import LandingZone, gcp_labels
from ..models import ComputePlan, MigrationPlan, SubnetTier, resource_prefix, terraform_safe_name
from ..state import StateBackend, resolve_backend
from ..targets.base import Target
from .hclfmt import format_hcl, is_hcl


def _rfc1035_slug(value: str) -> str:
    """Lower-case, hyphenated, RFC1035-safe name (for GCP resource names)."""
    slug = re.sub(r"[^a-z0-9-]+", "-", value.lower()).strip("-")
    if not slug or not slug[0].isalpha():
        slug = f"n-{slug}" if slug else "resource"
    return slug[:60].rstrip("-")


def machine_slugs(compute) -> Dict[str, str]:
    """Each machine's cloud name, keyed by its resource name, never shared (ADR 0099).

    A name keeps its usual slug; one that would repeat an earlier machine's
    ("DEV_WEB_01" and "dev web 01" are both "dev-web-01") takes its own unique
    resource name instead, so names that never clashed don't change.
    """
    taken: Dict[str, str] = {}
    for c in compute:
        slug = _rfc1035_slug(c.vm_name)
        if slug in taken.values():
            slug = _rfc1035_slug(c.resource_name)
        base, n = slug, 2
        while slug in taken.values():
            slug, n = f"{base[:57]}-{n}", n + 1
        taken[c.resource_name] = slug
    return taken


def windows_computer_name(vm_name: str) -> str:
    """A Windows computer name Azure accepts: at most 15 characters (ADR 0099).

    Longer names keep their first 10 characters and gain a short hash, so two
    long names that start alike still differ.
    """
    slug = _rfc1035_slug(vm_name)
    if len(slug) <= 15:
        return slug
    digest = hashlib.md5(slug.encode()).hexdigest()[:4]  # nosec B324: a name, not security
    return f"{slug[:10].rstrip('-')}-{digest}"


def _env(template_dir: Path) -> Environment:
    # Autoescaping is deliberately off, and turning it on would be a bug: these
    # templates emit Terraform HCL, not HTML. HTML-escaping the output would
    # corrupt every `&`, `<` and `"` in generated configuration.
    #
    # Injection is defended at a different layer — `normalize.sanitize_identifier`
    # strips the characters that let a hostile inventory value escape into
    # generated code, once, for all six renderers (ADR 0031). Escaping here would
    # be both wrong and redundant. (nosec: B701 assumes a web template.)
    return Environment(  # nosec B701
        loader=FileSystemLoader(str(template_dir)),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )


# Placement is decided once, in `graph.assign_subnets`. This module used to hold
# a second implementation that built the graph and read the answer back out of
# its `placed_in` edges — the same mapping, obtained by a round trip. Verified
# identical on every fixture and target before removing it.
#
# It also meant Pulumi imported a *private* name across a module boundary, so a
# rename here would have broken that renderer silently.
_assign_subnets = assign_subnets


def _sg_resource_map(plan: MigrationPlan) -> Dict[str, str]:
    """Map each security-group name -> its resource name, via the graph."""
    graph = build_graph(plan)
    return {n.name: n.id.split(":", 1)[1] for n in graph.nodes_of(NodeKind.SECURITY_GROUP)}


def _image_keys(compute: List[ComputePlan]) -> List[str]:
    return sorted({c.image_key for c in compute})


def data_volumes(compute: List[ComputePlan]) -> List[dict]:
    """Flatten extra disks into aws_ebs_volume/attachment render records."""
    volumes: List[dict] = []
    for c in compute:
        for i, size in enumerate(c.extra_volumes_gib):
            device = f"/dev/sd{chr(ord('f') + i)}"  # sdf, sdg, ...
            volumes.append(
                {
                    "resource_name": f"{c.resource_name}_data_{i + 1}",
                    "instance_resource": c.resource_name,
                    "vm_name": c.vm_name,
                    "size": size,
                    "device": device,
                    "lun": i,
                    "is_windows": c.image_key.startswith("windows"),
                }
            )
    return volumes


def split_threshold() -> int:
    """Workload count above which `compute.tf` is split. 0 disables splitting."""
    try:
        return int(os.getenv("IACTRANSLATE_SPLIT_COMPUTE_ABOVE", "50"))
    except ValueError:
        return 50


def _compute_split(
    filename: str, compute: List[ComputePlan]
) -> Optional[List[Tuple[str, List[ComputePlan]]]]:
    """Group compute resources into per-file slices, or None to keep one file.

    A 5,000-VM estate otherwise renders a single ~95,000-line `compute.tf`.
    That is valid Terraform and completely unreviewable — and "reviewable IaC"
    is the product's whole claim, so a file nobody opens is a real defect.

    Splitting is **purely organizational**: Terraform loads every `.tf` in a
    directory as one configuration, so this changes no resource address, no
    dependency, and no state. Nothing needs migrating, and small projects are
    left as a single file because one short file is genuinely nicer to read
    than six tiny ones.

    Grouping is by environment then tier, which is the conventional split
    (by environment, then by component) and happens to match how migrations
    are actually executed and reviewed — the same two signals the wave planner
    sequences on (ADR 0024).
    """
    threshold = split_threshold()
    if not filename.startswith("compute") or threshold <= 0 or len(compute) <= threshold:
        return None

    grouped: "OrderedDict[str, List[ComputePlan]]" = OrderedDict()
    for c in sorted(compute, key=lambda x: (x.environment.value, x.tier.value, x.vm_name)):
        grouped.setdefault(f"{c.environment.value}-{c.tier.value}", []).append(c)
    return list(grouped.items())


#: Output layouts. `classic` is one resource block per machine; `for_each` is
#: one resource over a per-machine map (ADR 0073), opt-in and AWS-only so far.
LAYOUTS = ("classic", "for_each")

# Templates the `for_each` layout swaps in, where the target has them. Compute
# is required; storage is optional, because on targets whose data disks are
# inline in the VM (Nutanix, Proxmox) `storage.tf` is only an explanatory stub
# and is the same in both layouts.
_FOR_EACH_TEMPLATES = {"compute.tf.j2": "compute.foreach.tf.j2",
                       "storage.tf.j2": "storage.foreach.tf.j2"}


class RendererNotSupportedError(ValueError):
    """The for_each layout was asked for a target that has no templates for it."""


def supports_for_each(target: Target) -> bool:
    return (Path(target.template_dir) / _FOR_EACH_TEMPLATES["compute.tf.j2"]).exists()


_DECLARATION = re.compile(r'^resource "([A-Za-z0-9_]+)" "([A-Za-z0-9_-]+)"', re.MULTILINE)


def _declared(files: Dict[str, str]) -> List[Tuple[str, str]]:
    """Every (type, label) a render declares, in file then source order."""
    return [d for name in sorted(files) if name.endswith(".tf")
            for d in _DECLARATION.findall(files[name])]


def _migrate_from_classic(plan: MigrationPlan, classic: Dict[str, str],
                          for_each: Dict[str, str]) -> str:
    """`moved` blocks from the classic layout's addresses to this one's.

    Shipped with every `for_each` render. On a fresh deployment they are
    no-ops — a `moved` block whose source is not in state does nothing — and
    on a deployment applied from the classic layout they carry every machine
    across, so switching layouts never plans a destroy.

    Derived from the two renders rather than listed per cloud: a classic
    resource whose type the `for_each` render now declares as a `vm` map (keyed
    by machine label) or a `data` map (keyed by volume label) moves to that
    map's entry. A cloud can't gain a per-machine resource the file forgets.
    """
    maps = {(t, n) for t, n in _declared(for_each) if n in ("vm", "adopted", "data")}
    machines = {c.resource_name for c in plan.compute}
    # An adopted server is in its own map (ADR 0091). Moving it to `vm` would
    # name an address that doesn't exist, and the server would be destroyed.
    adopted = {c.resource_name for c in plan.compute if c.external_id}
    volumes = {v["resource_name"] for v in data_volumes(plan.compute)}
    blocks = []
    for rtype, label in _declared(classic):
        if (rtype, "adopted") in maps and label in adopted:
            blocks.append((f"{rtype}.{label}", f'{rtype}.adopted["{label}"]'))
        elif (rtype, "vm") in maps and label in machines:
            blocks.append((f"{rtype}.{label}", f'{rtype}.vm["{label}"]'))
        elif (rtype, "data") in maps and label in volumes:
            blocks.append((f"{rtype}.{label}", f'{rtype}.data["{label}"]'))
    body = "\n".join(f"moved {{\n  from = {a}\n  to   = {b}\n}}\n" for a, b in blocks)
    return (
        "# Generated by IaCTranslate — carries state from the classic layout.\n"
        "# If this estate was first applied with the classic (one-block-per-machine)\n"
        "# layout, these move each machine to its `for_each` address instead of\n"
        "# destroying and recreating it. On a fresh deployment they do nothing.\n"
        "# Delete this file once every state that needed it has been applied.\n\n"
        + body
    )


#: Host numbers a /24 VLAN offers machines: .1 is the gateway and .2-.9 are
#: left for infrastructure.
_FIRST_HOST, _LAST_HOST = 10, 254


def _static_hosts(compute: List[ComputePlan], subnet_of: Dict[str, str]) -> Dict[str, int]:
    """Host number per machine for static addressing (Proxmox).

    A machine gets `.10 + its position in the estate`. That was
    `10 + loop.index0` in the template, which restarts in every file once
    compute is split (ADR 0032), so above 50 machines several shared an
    address. Estate position is unique, and keeping it means no machine that
    already has a valid address is ever re-addressed.

    It is also wasteful: past 245 machines the number leaves the /24
    (`10.0.3.262`) though every subnet still has room. Only those overflowing
    machines take the lowest free host in their own subnet. A subnet that
    genuinely needs more than 245 addresses is an error, not invalid output.
    """
    hosts: Dict[str, int] = {}
    used: Dict[str, set] = defaultdict(set)
    overflow: List[ComputePlan] = []
    for i, c in enumerate(compute):
        host = _FIRST_HOST + i
        if host <= _LAST_HOST:
            hosts[c.vm_name] = host
            used[subnet_of[c.vm_name]].add(host)
        else:
            overflow.append(c)
    for c in overflow:
        subnet = subnet_of[c.vm_name]
        host = next((h for h in range(_FIRST_HOST, _LAST_HOST + 1) if h not in used[subnet]), None)
        if host is None:
            raise ValueError(
                f"subnet {subnet} needs more than {_LAST_HOST - _FIRST_HOST + 1} static "
                "addresses, more than a /24 VLAN holds; split the estate across more "
                "VLANs or assign addresses by DHCP"
            )
        hosts[c.vm_name] = host
        used[subnet].add(host)
    return hosts


def build_files(
    plan: MigrationPlan,
    target: Target,
    state_backend: Optional[StateBackend] = None,
    zone: Optional[LandingZone] = None,
    identity: Optional[IdentityMode] = None,
    hybrid: Optional[HybridPlan] = None,
    layout: str = "classic",
) -> Dict[str, str]:
    if layout not in LAYOUTS:
        raise ValueError(f"unknown layout '{layout}' (available: {', '.join(LAYOUTS)})")
    for_each = layout == "for_each"
    if for_each and not supports_for_each(target):
        raise RendererNotSupportedError(f"the for_each layout is not available for {target.name} yet")
    # Default is an explicit *local* backend, not a silent one: `versions.tf`
    # renders a warning banner and the README explains the consequence. See
    # ADR 0041 — the original defect was that local state was never mentioned.
    state_backend = (state_backend or resolve_backend(target.name)).for_region(plan.region)
    env = _env(target.template_dir)
    subnet_of = _assign_subnets(plan)
    sg_resource = _sg_resource_map(plan)
    # Resolve each used OS image via the target (data source / marketplace ref /
    # image family) so output deploys with no manual AMI/image editing.
    image_refs = {
        key: {**target.image_reference(key), "resource": terraform_safe_name(key)}
        for key in _image_keys(plan.compute)
    }
    _costs = estimate_costs(plan)
    _mandated = dict((zone or LandingZone()).tags)
    _identity = identity or IdentityMode.BASIC
    context = {
        "plan": plan,
        # `plan.total_estimated_monthly_cost_usd` is compute only. Templates
        # print an "estimated cost" header a customer reads, so they get the
        # itemized total instead (ADR 0039) — otherwise the generated README
        # contradicts the executive report shipped in the same bundle.
        "costs": _costs,
        "state_backend": state_backend,
        # Tags mandated by the customer's governance. Applied at the provider on
        # AWS/GCP, via a locals block on Azure/OCI, and as tag resources on
        # DigitalOcean — see ADR 0045.
        # Workload identity. Empty for clouds without a per-instance identity
        # model, which is why the templates guard on it (ADR 0057).
        "identity_mode": _identity.value,
        "identity_roles": (
            roles_for(plan.compute, _identity) if identity_supported(target.name) else []
        ),
        "ssm_policy_arn": SSM_MANAGED_POLICY,
        "identity_notes": identity_notes(target.name, _identity),
        # On-prem networks the estate still depends on. None when no flow export
        # was supplied, in which case `hybrid.tf` renders empty and is dropped —
        # absence of evidence, stated as nothing rather than as "no dependency".
        "hybrid": hybrid,
        "SUMMARY_PREFIX": SUMMARY_PREFIX,
        # Volume encryption is unconditional in the templates; this only selects
        # whose key. Empty means the provider's managed key (ADR 0062).
        "kms_key_id": plan.kms_key_id,
        "mandated_tags": _mandated,
        "gcp_labels": gcp_labels(_mandated),
        "mandated_do_tags": (zone or LandingZone()).do_tags(),
        "state_backend_block": state_backend.terraform_block(),
        # Preformatted with thousands separators: Jinja's `format` filter is
        # printf-style, and "%.2f" rendered the estate total as "$21865.97".
        "cost_total_display": f"{_costs.total:,.2f}",
        "network": plan.network,
        "compute": plan.compute,
        "region": plan.region,
        "project": plan.project_name,
        "project_slug": _rfc1035_slug(plan.project_name),
        "project_prefix": resource_prefix(plan.project_name),
        # Google's 63 characters, less the longest suffix its resources add.
        "project_gcp": _rfc1035_slug(resource_prefix(plan.project_name)),
        "image_keys": _image_keys(plan.compute),
        "image_refs": image_refs,
        "subnet_of": subnet_of,
        "sg_resource": sg_resource,
        "fronted_vm_names": {vm for lb in plan.network.load_balancers for vm in lb.targets},
        # Machines with their own public address: decided once, in the graph.
        "public_vm_names": public_instances(plan),
        "lb_resource_of": {vm: lb.resource_name for lb in plan.network.load_balancers for vm in lb.targets},
        "has_https_listener": any(
            listener.protocol == "HTTPS" for lb in plan.network.load_balancers for listener in lb.listeners
        ),
        "vm_slug": machine_slugs(plan.compute),
        "win_computer_name": {
            r: windows_computer_name(slug) for r, slug in machine_slugs(plan.compute).items()
        },
        # Proxmox is the one target that assigns static addresses.
        "static_host_of": (
            _static_hosts(plan.compute, subnet_of) if target.name == "proxmox" else {}
        ),
        "volumes": data_volumes(plan.compute),
        "SubnetTier": SubnetTier,
        # How other resources address a machine's instance: its own label in
        # the classic layout, its map key in the for_each one.
        "instance_addr": {
            c.vm_name: (f'{"adopted" if c.external_id else "vm"}["{c.resource_name}"]'
                        if for_each else c.resource_name)
            for c in plan.compute
        },
    }
    out: Dict[str, str] = {}
    for template_name, filename in target.template_map.items():
        if for_each:
            swap = _FOR_EACH_TEMPLATES.get(template_name)
            if swap and (Path(target.template_dir) / swap).exists():
                template_name = swap
        template = env.get_template(template_name)
        # One resource over a map has nothing to split per file.
        groups = None if for_each else _compute_split(filename, plan.compute)
        if groups is None:
            out[filename] = template.render(**context)
            continue
        # Render the compute template once per group, each over its own slice.
        for suffix, subset in groups:
            name = filename[: -len(".tf")] if filename.endswith(".tf") else filename
            out[f"{name}-{suffix}.tf"] = template.render(**{**context, "compute": subset})
    # A named-but-incomplete backend ships the file the operator fills in.
    # `terraform init` fails without it, which is the intended behaviour: we
    # cannot invent a customer's bucket name, and falling back to local state
    # is precisely the defect this feature exists to remove.
    if not state_backend.is_local and not state_backend.is_complete:
        out["backend.hcl.example"] = state_backend.example_hcl()
    if for_each and plan.compute:
        classic = build_files(plan, target, state_backend, zone, identity, hybrid)
        out["migrate-from-classic.tf"] = _migrate_from_classic(plan, classic, out)
    # Drop files that rendered empty — e.g. imports.tf when there are no
    # brownfield resource ids to adopt.
    # Aligned like `terraform fmt`, which the generated pipelines check first.
    return {name: format_hcl(content) if is_hcl(name) else content
            for name, content in out.items() if content.strip()}
