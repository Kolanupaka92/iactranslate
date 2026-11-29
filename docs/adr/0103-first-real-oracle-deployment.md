# 0103. First real Oracle Cloud deployment: E5 shapes, private web machines, closed default security list

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-28

## Context

Oracle Cloud was the last of the five big targets never deployed. The account is a
new Free Tier trial in us-ashburn-1. Its limits shaped the test:

- `standard-e4-core-count` is 0 in every availability domain; E5.Flex has 13 cores.
- One NAT gateway per tenancy.

The estate was four machines, the sizes the tool picks: Ubuntu 22.04 and Windows
Server 2022 web machines behind the public load balancer, a Red Hat 9 application
machine (Oracle Linux 9 on Oracle) and an Ubuntu database machine, all 1 OCPU,
with a network, four subnets, NAT and three security groups. 31 resources, in a
compartment of their own, generated with the Terraform layout and applied with
OpenTofu.

## What failed, and the fixes

| Seen on Oracle | Cause | Fix |
|---|---|---|
| `400-LimitExceeded, The limit for this tenancy has been exceeded` for the three E4.Flex machines | A new tenancy has no E4 cores | Every size is E5.Flex, the current generation |
| The web machines' Oracle Cloud Agent reported nothing; the private machines' ran | Public subnet, no public address: the internet gateway carries nothing for them | As on AWS (ADR 0095): behind a public load balancer, a machine goes in a private subnet, out through NAT |
| The public load balancer timed out on port 80 | No security group of its own; the subnet's default security list lets in only SSH and ICMP | Each load balancer gets a security group for its listener ports |
| The default security list lets SSH in from `0.0.0.0/0` on every subnet | Oracle creates it with every network | Managed in the generated code: nothing in but ICMP for path MTU, all out |

The rule for load-balanced machines now names the clouds it applies to once
(`PRIVATE_BEHIND_PUBLIC_LB`, AWS and Oracle), for both the subnet placement and
the NAT decision.

Not a defect, but now in the README and the MOP: Oracle's Ubuntu and Oracle Linux
images run a host firewall that lets in only SSH, so the application's port has
to be opened on the machine (KI-100). The test opened port 80 with a script
added by hand.

## Results

| Check | Result |
|---|---|
| Apply after the fixes | All 31 resources; second plan: No changes |
| Shapes | All four VM.Standard.E5.Flex, 1 OCPU, memory as planned |
| Addresses | No machine has a public address |
| Out through NAT | All four machines' agents running; a web machine fetched a page: `PROOF nat 200` |
| Public load balancer | Served from both web machines, Linux and Windows |
| One web machine stopped | All requests to the other once Oracle's health check (30 seconds, 3 retries) marked it down, about 2½ minutes after the stop; half failed until then |
| Destroy | 35 destroyed; every resource type listed empty, the console capture deleted, the compartment deleted |

A Red Hat machine got Oracle Linux 9 and booted. The NAT gateway costs nothing on
Oracle, as the estimate assumes (ADR 0101). The test used well under a dollar of
trial credit.

## Consequences

- **An existing Oracle deployment replaces the machines behind its public load
  balancer** on the next apply: their subnet changes. They are stateless web
  machines by construction; read the plan first.
- Existing deployments also gain a security group per load balancer and lose the
  open SSH rule on the default security list. A machine with its own public
  address that relied on that rule for SSH needs SSH in its security group.
- E5.Flex costs more than E4.Flex ($0.03 against $0.025 an OCPU-hour, $0.002
  against $0.0015 a GB-hour), so Oracle estimates rise by about 15%.
- Not proven on Oracle: the `for_each` layout (rendered and validated only), an
  internal load balancer, data disks, more than one availability domain (every
  machine uses the first), port 443 (nothing listened on it), and remote state.
