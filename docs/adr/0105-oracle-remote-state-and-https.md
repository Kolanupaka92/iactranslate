# 0105. Oracle: remote state in Object Storage, HTTPS through the load balancer

**Status:** Accepted
**Author:** Sai Kolanupaka
**Date:** 2026-11-29

## Context

After ADR 0103 and 0104, two things were still unproven on Oracle: remote state,
and port 443. OpenTofu has no native `oci` backend (`Unsupported backend type`),
so the tool uses the `s3` backend against Oracle's S3-compatible Object Storage,
which works with Terraform and OpenTofu alike. Port 443 on the Oracle load
balancer is a TCP listener: the machines terminate TLS themselves.

The estate was the four machines of ADR 0103 (35 resources), with its state in
a versioned bucket and a Customer Secret Key for the S3 API.

## What failed, and the fixes

| Seen | Cause | Fix |
|---|---|---|
| `lookup s3.us-ashburn-1.amazonaws.com: no such host` at `init` | No endpoint for Oracle; `region` blank too | A namespace is asked for and becomes `endpoints = { s3 = "https://<namespace>.compat.objectstorage.<region>.oraclecloud.com" }`; region from the deployment (KI-102) |
| `NoSuchBucket` for a bucket in the test compartment | The S3 API sees only the tenancy's S3 compartment, the root by default | Documented in the README and `backend.hcl.example` (KI-103) |
| `SignatureDoesNotMatch` | The key's OCID used as the access key | Documented in MOP-OCI-TF: the 40-character access key |

Locking was commented out in the example. It is now on for Oracle
(`use_lockfile = true`), because Oracle honours the conditional write it needs.

## Results

| Check | Result |
|---|---|
| Apply with state in the bucket | 35 resources; no local state file; the state object in the bucket |
| A second plan during the apply | Refused: `Error acquiring the state lock` (Oracle: `412 PreconditionFailed`); the apply finished |
| After the apply | Lock released; plan again: No changes |
| The generated block (with namespace) swapped in, `init -reconfigure` | Same state; No changes |
| HTTPS through the load balancer | Both web machines answered on 443, Ubuntu (Python) and Windows (IIS), each with its own certificate (`CN=prod-web-01`): passed through, not terminated |
| Health | Both backend sets OK, 80 and 443 |
| Destroy | 35 destroyed from the remote state; object versions and the bucket deleted; the compartment emptied and deleted |

Test web servers and certificates were added by hand and are not part of the
generated code.

## Consequences

- `--state-backend auto` on Oracle now needs `namespace` in `--state-config` for a
  complete block. Without it the block is partial, as for any missing key, and
  the example shows where the namespace goes.
- HTTPS on Oracle is TLS passthrough: a certificate goes on each machine, not on
  the load balancer. Terminating TLS at the load balancer is not generated.
- DigitalOcean Spaces uses the same `s3` path and has the same gap (no endpoint
  written); not changed here, because it has not been run.
