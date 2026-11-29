# 0106. Azure: Windows behind the internal load balancer, a machine with its own address

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

ADR 0100 left two things unproven on Azure: Windows behind the internal load
balancer, and a machine with its own public address (no load balancer in front).
The Free Trial allows 4 vCPUs, so they ran one after the other in westus2, each
the size the tool picks (Standard_D2as_v5), each destroyed before the next:

1. Windows Server 2022 and Ubuntu 22.04 application machines, private, behind the
   internal load balancer on 8080, out through NAT. 25 resources.
2. One Ubuntu web machine with its own public address. 12 resources.

## What failed, and the fix

| Seen | Cause | Fix |
|---|---|---|
| `the provided ssh-ed25519 SSH key is not supported. Only RSA SSH keys are supported by Azure`, at plan | The azurerm provider takes only RSA keys; nothing said so | The variable says RSA and refuses anything else at plan with the command to make one; the README says so (KI-105) |

Proven on the regenerated project: an ed25519 key stops at plan with the new
message, an RSA key plans.

## Results

| Check | Result |
|---|---|
| Apply, each run | 25 and 12 resources; second plan: No changes |
| Windows behind the internal load balancer | From the Ubuntu machine, 12 of 12 calls answered by Windows (IIS on 8080) |
| From Windows | Its calls that Azure sent back to itself failed (KI-089); the rest reached Ubuntu |
| Out through NAT | Both machines reached the internet |
| Own public address | Its page answered from the internet on 80; it went out from its own address |
| SSH from the internet | Refused: the security group allows 80 and 443 only |
| Destroy, each run | Group gone; only Azure's free `NetworkWatcherRG` left |

Test web servers were started with `az vm run-command`; nothing was added to the
generated code. The Windows password was a random throwaway, never printed,
deleted after the run.

## Consequences

- A project generated before this with an ed25519 key already failed at plan;
  now it fails at the variable, with the remedy.
- Bicep and Pulumi were not changed: the RSA-only check is the Terraform
  provider's, and those tools were not run with an ed25519 key.
