# 0107. First real DigitalOcean deployment: secrets from the environment, sizes by region, droplets behind their load balancer

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

DigitalOcean was the last public cloud never deployed. The account is new
(limit 15 Droplets). The estate was four machines of 1 vCPU / 2 GiB: two Ubuntu
web machines behind the load balancer, a Red Hat application machine (Rocky
Linux 9 on DigitalOcean) and an Ubuntu database machine, with a VPC and three
tag-based firewalls. 13 resources.

## What failed, and the fixes

| Seen | Cause | Fix |
|---|---|---|
| `401 Unable to authenticate you` with `TF_VAR_do_token` exported | `terraform.tfvars` set a placeholder token, and the file wins over the environment | No secret in `terraform.tfvars` or as a default, for DigitalOcean, Nutanix and Proxmox alike (KI-106) |
| The sizes API listed no `c-`, `g-` or `m-` size in nyc3, the default, yet the database was planned as `m-2vcpu-16gb` there | No small dedicated sizes in the catalog; no regions | `c-2`, `c-4`, `g-2vcpu-8gb`, `g-4vcpu-16gb` added; each size's regions recorded; the size is chosen from what the region sells, with a note when a database has to share a CPU (KI-107) |
| A load-balanced web Droplet answered on its own public address | Every Droplet has one, and the firewall allowed web ports from anywhere | When every member of a firewall is behind a load balancer, its ports take traffic from the load balancer only (KI-108) |
| `403 Can not delete default VPCs` at the end of destroy | The region's first VPC became its default | Documented; it costs nothing (KI-109) |

Also seen: a new account was offered no size over 8 vCPU / 32 GiB apart from
GPUs. The larger catalog sizes are kept, taken to be sold where the smaller
dedicated ones are (KI-110). Before that rule, an unseen size counted as sold
everywhere, and a 2 GiB database in nyc3 went onto a 64 GiB machine; a test now
covers it.

A size not sold in the region is now checked twice: when a size is chosen, and
when a model's suggestion is checked against the catalog. A target opts in with
`offered_in(name, region)`; only DigitalOcean does.

## Results (nyc1, where every size is sold)

| Check | Result |
|---|---|
| Apply with the token from the environment | 13 resources; second plan: No changes |
| Sizes | Three `s-1vcpu-2gb`; the database on `c-2`, dedicated CPU, $42 a month (was `m-2vcpu-16gb`, $84) |
| Load balancer | Served from both web Droplets once each had passed 5 health checks |
| Private network | A web Droplet reached the app Droplet on 8080 at its private address |
| Outbound | Every Droplet reached the internet from its own address (DigitalOcean has no NAT) |
| From the internet, each Droplet's own address | SSH closed everywhere; app and database closed; web ports open, then **blocked** after the fix |
| The fix applied live | Firewall changed in place, no Droplet replaced; the load balancer still served both; plan again: No changes |
| Destroy | Everything gone but the VPC (default, KI-109); the test SSH key deleted; Droplets, load balancers, firewalls, volumes, tags, keys and addresses all listed empty |

Test scripts were put in `user_data` by hand in a copy of the generated code,
since DigitalOcean has no run-command; they are not part of it.

## Consequences

- Projects for DigitalOcean, Nutanix and Proxmox generated before this keep the
  placeholder in their `terraform.tfvars`; delete that line.
- DigitalOcean estimates fall where a database or cache moves to a small
  dedicated size, and the default region nyc3 puts them on a shared CPU, said in
  the reason. The default region is unchanged: moving it would replace every
  existing deployment generated without `--region`.
- Load-balanced web Droplets of an existing deployment stop answering on their
  own addresses at the next apply. Anything that called them directly must go
  through the load balancer.
- Not proven on DigitalOcean: remote state in Spaces (its endpoint is not
  written, the same gap Oracle had before ADR 0105), volumes, and the
  load balancer's internal setting.
