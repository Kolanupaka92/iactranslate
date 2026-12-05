# Known issues

*Author and owner: Sai Kolanupaka*

Problems seen for real, how to recognise them, and what to do. Search this page
for the error text you see. Each entry has an ID so a ticket can cite it.

**Status** is one of:
- **Fixed:** the generator no longer produces it. Code generated before the fix still has it: regenerate, or apply the fix by hand.
- **Workaround:** caused by the account or a tool outside IaCTranslate. Do what the fix says.
- **Open:** known, not fixed yet.

To add an entry: the next free ID in its section, the exact message, the cause in a
sentence or two, the fix, the status, and the ADR or date it came from. A deployment
MOP ([Deploying](deploying.md)) links here by ID.

| ID | Short name | Status |
|---|---|---|
| [KI-002](#ki-002) | AWS Free plan refuses the instance type | Workaround |
| [KI-010](#ki-010) | Machines behind an AWS load balancer reachable directly | Fixed |
| [KI-011](#ki-011) | AWS HTTPS listener refused: no certificate | Fixed |
| [KI-012](#ki-012) | A newer image replaces every server | Fixed |
| [KI-013](#ki-013) | Adopting a running AWS server replaces it | Fixed |
| [KI-014](#ki-014) | CentOS 7 finds no AWS image | Fixed |
| [KI-015](#ki-015) | SUSE takes a bring-your-own-subscription image | Fixed |
| [KI-016](#ki-016) | Adopting a server deletes its tags and replaces its role | Fixed |
| [KI-017](#ki-017) | Boot disk note misleading (adopted servers, tool minimum) | Fixed |
| [KI-020](#ki-020) | CloudFormation/CDK boot disk small and unencrypted, extra disk | Fixed |
| [KI-021](#ki-021) | CloudFormation drops machines with similar names | Fixed |
| [KI-022](#ki-022) | CloudFormation/CDK data disks left after deleting the stack | By design |
| [KI-023](#ki-023) | CDK deploy fails: not bootstrapped | Workaround |
| [KI-031](#ki-031) | Pulumi AWS load balancer name refused | Fixed |
| [KI-032](#ki-032) | Pulumi Azure/Google load balancer program won't run | Fixed |
| [KI-033](#ki-033) | Pulumi, Bicep: data disks missing | Fixed |
| [KI-034](#ki-034) | Bicep doesn't compile (BCP079, BCP238) | Fixed |
| [KI-035](#ki-035) | Pulumi Google: every resource name refused | Fixed |
| [KI-036](#ki-036) | Pulumi Google: attached disk has no project | Fixed |
| [KI-037](#ki-037) | Pulumi: no routing or NAT (AWS, Google) | Fixed |
| [KI-041](#ki-041) | Google internal load balancer: instance in wrong subnetwork | Fixed |
| [KI-042](#ki-042) | Google: changing a machine requires stopping it | Fixed |
| [KI-043](#ki-043) | Google internal load balancer backends never healthy | Fixed |
| [KI-044](#ki-044) | Google data disks detached on a later run | Fixed |
| [KI-045](#ki-045) | Google: a new project's APIs are off | Workaround |
| [KI-050](#ki-050) | Boot disk smaller than the image | Fixed |
| [KI-051](#ki-051) | Oracle: one OCPU counted as one vCPU | Fixed |
| [KI-052](#ki-052) | Oracle: no SUSE image, plan fails | Fixed |
| [KI-053](#ki-053) | Oracle: image lookup picks an Arm or GPU image | Fixed |
| [KI-060](#ki-060) | Machine larger than the largest size, silently shrunk | Fixed |
| [KI-061](#ki-061) | VMware CSV "Provisioned MB" read as no disk | Fixed |
| [KI-070](#ki-070) | Hosted service: database connections run out | Fixed |
| [KI-072](#ki-072) | Hosted service: live database had a public address | Fixed |
| [KI-073](#ki-073) | Restore check: `postgres` can't read the app's tables | Workaround |
| [KI-074](#ki-074) | Pulumi Google: Windows silent after an early restart | Fixed |
| [KI-075](#ki-075) | Google public load balancer: different address for HTTP and HTTPS | Fixed |
| [KI-076](#ki-076) | Azure: private machines may have no way out | Fixed |
| [KI-077](#ki-077) | Azure Free Trial: small sizes not available | Workaround |
| [KI-078](#ki-078) | Azure Free Trial: 4 vCPUs in a region | Workaround |
| [KI-079](#ki-079) | Azure: A1_v2 can't boot current images | Workaround |
| [KI-080](#ki-080) | Azure: "not found" just after creating, in a reused group name | Workaround |
| [KI-081](#ki-081) | Azure: every plan wants to turn agent updates off | Fixed |
| [KI-082](#ki-082) | Azure: Linux machines had no identity | Fixed |
| [KI-083](#ki-083) | Bicep: subnets refused, "Another operation ... in progress" | Fixed |
| [KI-084](#ki-084) | Azure: computer name refused | Fixed |
| [KI-085](#ki-085) | Pulumi Azure: name longer than maximum length 24 | Fixed |
| [KI-086](#ki-086) | Bicep what-if lists Azure's defaults as changes | By design |
| [KI-087](#ki-087) | Machines whose names clean up alike share one cloud name | Fixed |
| [KI-088](#ki-088) | Red Hat on Azure: load balancer marks it unhealthy | Workaround |
| [KI-089](#ki-089) | Azure internal load balancer: a machine can't reach itself through it | By design |
| [KI-090](#ki-090) | Cost estimate leaves out NAT | Fixed |
| [KI-091](#ki-091) | RVTools: templates counted as machines | Fixed |
| [KI-092](#ki-092) | RVTools: rows with no VM name disappear | Fixed |
| [KI-093](#ki-093) | Windows Server 2008 R2 counted twice in the assessment | Fixed |
| [KI-094](#ki-094) | Azure: os_disk disk_size_gb out of range (0 - 4095) | Fixed |
| [KI-095](#ki-095) | RVTools: 0% utilization although the export has usage | By design |
| [KI-096](#ki-096) | Oracle: 400-LimitExceeded launching E4.Flex machines | Fixed |
| [KI-097](#ki-097) | Oracle: machines behind the public load balancer can't reach the internet | Fixed |
| [KI-098](#ki-098) | Oracle: the public load balancer times out | Fixed |
| [KI-099](#ki-099) | Oracle: SSH open to the internet on every subnet | Fixed |
| [KI-100](#ki-100) | Oracle: a machine doesn't answer on its port although its security group allows it | By design |
| [KI-101](#ki-101) | Oracle: 400-InvalidParameter, volumeSize 10 GB is not supported | Fixed |
| [KI-102](#ki-102) | Oracle state: lookup s3.us-ashburn-1.amazonaws.com: no such host | Fixed |
| [KI-103](#ki-103) | Oracle state: NoSuchBucket for a bucket that exists | By design |
| [KI-105](#ki-105) | Azure: the provided ssh-ed25519 SSH key is not supported | Fixed |
| [KI-106](#ki-106) | DigitalOcean: 401 Unable to authenticate you, with the token exported | Fixed |
| [KI-107](#ki-107) | DigitalOcean: a database size not sold in nyc3 | Fixed |
| [KI-108](#ki-108) | DigitalOcean: web Droplets reachable around their load balancer | Fixed |
| [KI-109](#ki-109) | DigitalOcean: 403 Can not delete default VPCs | By design |
| [KI-110](#ki-110) | DigitalOcean: a new account isn't offered the larger sizes | By design |
| [KI-111](#ki-111) | CMDB import: wrong memory, CPU, OS or disks from Azure Migrate, Google Migration Center or AWS files | Fixed |
| [KI-112](#ki-112) | Cloud export: disks counted as machines; unknown sizes as 1 vCPU / 1 GiB | Fixed |
| [KI-113](#ki-113) | Memory that is MiB in a GiB column | By design |
| [KI-114](#ki-114) | Oracle Linux migrated as Ubuntu or Amazon Linux, and flagged as Oracle Database | Fixed |
| [KI-115](#ki-115) | A machine name became a link in the generated README | Fixed |
| [KI-116](#ki-116) | A zip bomb or a fake .xlsx was opened | Fixed |
| [KI-117](#ki-117) | Proxmox: firewall rules created but not enforced | Fixed |
| [KI-118](#ki-118) | Proxmox, Nutanix: small VMs planned at 4 GiB | Fixed |
| [KI-119](#ki-119) | KubeVirt: spec.running is deprecated | Fixed |
| [KI-120](#ki-120) | MGN import rejects Linux servers: "LI licensing is not supported for… | Fixed |
| [KI-121](#ki-121) | MGN stays "Account not initialized" after `initialize-service` | Workaround |
| [KI-122](#ki-122) | MGN agent install fails at the last step: `ExpiredTokenException` | Workaround |
| [KI-123](#ki-123) | MGN test and cutover launches fail on a Free plan | Limitation of the Free plan |
| [KI-124](#ki-124) | Azure Migrate hand-off: Az.Migrate can't replicate physical servers or… | Fixed |
| [KI-125](#ki-125) | Azure Migrate replication appliance: "The server has only 4 CPU cores" | Workaround |
| [KI-126](#ki-126) | Azure Migrate replication appliance: installer stops at "IIS URL… | Workaround |
| [KI-127](#ki-127) | Azure Migrate appliance sign-in: "You don't have access to this", then… | Workaround |
| [KI-128](#ki-128) | Azure Migrate appliance: friendly name longer than 14 characters refused | Limitation |
| [KI-129](#ki-129) | Azure Migrate appliance: a Linux server fails validation | Workaround |
| [KI-130](#ki-130) | Azure Migrate replication fails with 28176: storage account doesn't… | Fixed |
| [KI-131](#ki-131) | Azure Migrate: preparing a source server from another cloud | Workaround |
| [KI-132](#ki-132) | Azure Migrate: the migrated server has no security group | Fixed |
| [KI-133](#ki-133) | Azure Migrate: a migrated server behind a load balancer isn't in its… | Fixed |
| [KI-134](#ki-134) | Google Migrate to VMs: a migrated server gets none of the planned… | Fixed |
| [KI-135](#ki-135) | Google Migrate to VMs: a load balancer is left out along with its machines | Fixed |
| [KI-136](#ki-136) | Comparing clouds, the assessment and the executive report ignored an uploaded usage history | Fixed |
| [KI-137](#ki-137) | Google Migrate to VMs: "Unsupported operating system: amazonlinux2023" | Workaround |
| [KI-138](#ki-138) | Google Migrate to VMs: the clone "does not have access to service account" | Fixed |
| [KI-139](#ki-139) | Server movers: empty planned data disks created beside the copied ones | Fixed |
| [KI-140](#ki-140) | Google: servers can't write their logs (service accounts have no logging role) | Fixed |
| [KI-141](#ki-141) | AWS playbook: cleanup-trial before finalize leaves MGN's pieces and can't delete the network | Fixed |

---

## AWS

### KI-002
**AWS Free plan refuses the instance type.**

- **Message:** `InvalidParameterCombination: The specified instance type is not eligible for Free Tier.`
- **Affects:** any AWS account on the Free plan. A `run-instances --dry-run` passes anyway: it checks permissions, not the plan.
- **Cause:** the Free plan allows only free-tier instance types (t3.micro, t3.small, c7i-flex.large, m7i-flex.large and a few others).
- **Fix:** upgrade the account to the paid plan (AWS Settings), or test with an inventory that sizes to free-tier types. List them: `aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true`.
- **Status:** Workaround (account limit). Seen 26 Nov 2026.

### KI-010
**Machines behind an AWS load balancer reachable directly from the internet.**

- **Symptom:** a web machine behind the public load balancer has a public IP, and `curl http://<its address>/` answers.
- **Cause:** public subnets assigned every machine a public address at launch.
- **Fix:** subnets assign none; only a stand-alone public machine asks for one; machines behind a public load balancer go in private subnets and out through NAT. Code generated before ADR 0095: set `map_public_ip_on_launch = false` and move those machines (replaces them).
- **Status:** Fixed (ADR 0095). Seen 26 Nov 2026 on a real deployment.

### KI-011
**AWS HTTPS listener refused: no certificate.**

- **Message:** `ValidationError: A certificate must be specified for HTTPS listeners`
- **Cause:** an HTTPS listener was generated with an empty certificate.
- **Fix:** set `acm_certificate_arn` (Terraform), `acmCertificateArn` (Pulumi) or `AcmCertificateArn` (CloudFormation, CDK). Without one the listener isn't created now and the plan warns.
- **Status:** Fixed (ADR 0094). Seen 26 Nov 2026.

### KI-012
**A newer image replaces every server.**

- **Symptom:** a plan weeks after deploying says servers "must be replaced" because of `ami` (AWS), `source_details[0].source_id` (Oracle) or the boot image (Google).
- **Cause:** images are looked up as "newest" on every run.
- **Fix:** the generated code ignores image changes on running servers. Rebuild one on purpose: `terraform apply -replace=<address>`.
- **Status:** Fixed (ADR 0090). Reproduced with `tofu test`; proven on AWS 26 Nov 2026.

### KI-013
**Adopting a running AWS server would replace it.**

- **Symptom:** `import` plus "must be replaced" for the same server.
- **Cause:** the configuration put it in a new subnet with an encrypted boot disk; both replace an instance.
- **Fix:** adopted servers keep their own network, security groups, image, boot disk and address. Never apply a plan that replaces an adopted server.
- **Status:** Fixed (ADR 0091). Proven on AWS 27 Nov 2026: two servers imported, same ids and launch time, nothing replaced.

### KI-014
**CentOS 7 finds no AWS image.**

- **Message:** `Your query returned no results. Please change your search criteria and try again.`
- **Cause:** CentOS 7 is end of life and AWS hides its images.
- **Fix:** CentOS machines get Rocky Linux 9, stated as a substitution. Test the workload on it.
- **Status:** Fixed (ADR 0096).

### KI-015
**SUSE takes a bring-your-own-subscription image.**

- **Symptom:** a SUSE machine boots a `chost-byos` (container host) image that needs your own SUSE registration.
- **Cause:** the image name pattern was too loose.
- **Fix:** the pattern now matches only `suse-sles-15-spN-vYYYYMMDD-hvm-ssd-x86_64`.
- **Status:** Fixed (ADR 0096).

### KI-016
**Adopting a server deletes its tags and replaces its role.**

- **Symptom:** the adoption plan changes `tags` (removing the server's own, such as a cost centre) and sets `iam_instance_profile` to the generated tier role.
- **Cause:** the generated tags and role were applied to adopted servers as to new ones.
- **Fix:** adopted servers keep their own tags and role (`ignore_changes`); the project's default tags are only added. Before ADR 0091's update: add `iam_instance_profile, tags` to the adopted server's `ignore_changes`.
- **Status:** Fixed (ADR 0091). Found 27 Nov 2026 on a real adoption plan.

### KI-017
**Boot disk note misleading.**

- **Symptom:** an adopted server's plan says "Boot disk raised from 8 to 30 GiB" although its disk isn't changed, and prices 30 GB; or a raise to the tool's own 30 GB minimum is put down to the image.
- **Fix:** an adopted server is planned and priced at its own boot disk size with no note; the note now says which minimum applied: the image's or the tool's.
- **Status:** Fixed. Found 27 Nov 2026.

### KI-020
**CloudFormation/CDK: boot disk small and unencrypted, plus an extra disk.**

- **Symptom:** more volumes than planned; the boot disk is the image's default (8 GB for Ubuntu) and unencrypted; an empty encrypted disk at `/dev/xvda` is unused.
- **Cause:** the boot disk was mapped to `/dev/xvda`; Ubuntu, Red Hat, SUSE and Windows images boot from `/dev/sda1`.
- **Fix:** the mapping follows the image. Code generated before ADR 0096: change the first `DeviceName` to `/dev/sda1` for those images (replaces the instances).
- **Status:** Fixed (ADR 0096). Seen 27 Nov 2026 on a real deployment.

### KI-021
**CloudFormation drops machines with similar names.**

- **Symptom:** fewer instances in the template than in the plan; CDK says `There is already a Construct with name 'Instance…'`.
- **Cause:** names differing only in punctuation ("uat cache 01", "uat-cache-01") got the same id.
- **Fix:** every machine gets a distinct id; the first keeps the plain one.
- **Status:** Fixed (ADR 0093).

### KI-022
**CloudFormation/CDK data disks left after deleting the stack.**

- **Symptom:** `available` volumes, still billed, after `delete-stack` or `cdk destroy`.
- **Cause:** by design, data disks outlive their instance so data is never lost with a server.
- **Fix:** list them before deleting the stack (MOP-AWS-CFN step 6) and delete them afterwards.
- **Status:** By design (ADR 0093, 0096).

### KI-023
**CDK deploy fails: not bootstrapped.**

- **Symptom:** a deploy to an account or region never bootstrapped fails: CDK's templates check for its bootstrap stack.
- **Fix:** `npx aws-cdk@<version> bootstrap aws://<account>/<region>` once per account and region. To remove it later, delete the `CDKToolkit` stack and empty and delete its bucket, which AWS keeps.
- **Status:** Workaround (how CDK works).

### KI-120
**MGN import rejects Linux servers: "LI licensing is not supported for Linux".**

- **Symptom:** `start-import` of `handoff/mgn-import.csv` ends `FAILED`, with nothing created; `list-import-errors` gives the message above for each Linux row.
- **Cause:** every row set `mgn:launch:operating-system-licensing` to `LI`. MGN allows it only for Windows.
- **Fix:** the column is `LI` for Windows and empty for Linux. Re-imported: one wave, one application and one server created.
- **Status:** Fixed (ADR 0113). Seen 30 Nov 2026.

### KI-121
**MGN stays "Account not initialized" after `initialize-service`.**

- **Symptom:** the first `aws mgn initialize-service` fails with "Failed to create SLR or instance profiles". Later runs succeed, but every other call still returns `UninitializedAccountException`.
- **Cause:** MGN needs its service roles and a replication template. The CLI made the service-linked role and empty instance profiles, not the roles; the console normally makes the template.
- **Fix:** create the roles (MOP-AWS-MGN step 1), then `aws mgn create-replication-configuration-template`. After the template exists, MGN answers.
- **In the playbook:** `handoff/playbook.sh` (ADR 0121) makes the six roles and the template itself in its `mgn-setup` phase, template first. Run for real 4 Dec 2026.
- **Status:** Workaround (how MGN is set up). Seen 30 Nov 2026.

### KI-122
**MGN agent install fails at the last step: `ExpiredTokenException`.**

- **Symptom:** the installer builds its driver and installs, then "Syncing the source server… Unexpected Error". The log at `/tmp/aws_replication_agent_installer.log` shows `RegisterAgentForMgn` with an expired token.
- **Cause:** the install took 18 minutes, and `aws login` session credentials last 15.
- **Fix:** give the installer credentials that last an hour: assume a role holding `AWSApplicationMigrationAgentInstallationPolicy` with `--duration-seconds 3600` (MOP-AWS-MGN step 4). Delete the role afterwards.
- **Status:** Workaround. Seen 30 Nov 2026.

### KI-123
**MGN test and cutover launches fail on a Free plan.**

- **Symptom:** `start-test` ends `FAILED`. The job log shows `CONVERSION_FAIL`: "The specified instance type is not eligible for Free Tier".
- **Cause:** MGN starts its own Conversion Server, an `m5.large`, to make the copied disk bootable. A Free plan allows only free-tier types ([KI-002](#ki-002)), and MGN has no setting for that server's type. The planned target type (`t3.small`) is not the problem.
- **Fix:** test and cut over on a Paid plan. Import, agent install and replication all work on a Free plan.
- **Status:** Limitation of the Free plan. Seen 30 Nov 2026.

## Pulumi and Bicep


### KI-141
**AWS playbook: `cleanup-trial` before finalize leaves MGN's pieces, and the network can't be deleted.**

- **Symptom:** a trial stopped after `replicate` (Free plan, KI-123). `cleanup-trial` only runs `tofu destroy` on the network. MGN's replication server and its security group are still in the planned public subnet, so the destroy can't finish.
- **Cause:** `finalize` deletes the agent-install role and the import bucket, but nothing deletes MGN's own pieces: source servers, replication server, staging disks, its security group, snapshots, launch templates, wave, application, replication template and service roles.
- **Workaround:** by hand, in this order: `disconnect-from-service` and `delete-source-server` for each server; delete the application and the wave. Terminate the replication server, delete its staging disks (they don't go with it), its security group and snapshots. Delete the replication template, MGN's launch templates, the bucket, the six `AWSApplicationMigration*` roles and `iactranslate-mgn-agent-install`. Then `cleanup-trial`. Done this way 4 Dec 2026; both clouds listed empty afterwards.
- **Fix:** `cleanup-trial` now removes all of that first, only for this project: its servers by inventory name, the application and wave by the names in `handoff/mgn-import.csv`, the template staging in its subnets, and MGN's servers, disks, snapshots and group in its VPC. MGN's service roles go only if the playbook made them. `finalize` and `cleanup-trial` share the role and bucket clean-up, and both can run twice.
- **Status:** Fixed. Checked against fake tools; not yet run on a real account. Found 4 Dec 2026 on a real run (ADR 0121).
### KI-031
**Pulumi AWS load balancer or target group name refused.**

- **Message:** `only alphanumeric characters and hyphens allowed in "name"`
- **Cause:** Pulumi named them after the label, which has an underscore.
- **Fix:** explicit names, as Terraform uses.
- **Status:** Fixed (ADR 0096). Seen 27 Nov 2026.

### KI-032
**Pulumi Azure or Google program won't run with a load balancer.**

- **Message:** `BackendAddressPool._internal_init() got an unexpected keyword argument 'resource_group_name'`, or `Unexpected type. Expected 'list' got '<class 'str'>'` on `health_checks`.
- **Fix:** corrected arguments.
- **Status:** Fixed (ADR 0090). CI now runs every Pulumi program (ADR 0093).

### KI-033
**Pulumi or Bicep: data disks missing.**

- **Symptom:** machines come up without their data disks.
- **Status:** Fixed (ADR 0090). Next run of an older project proposes the disks, empty.

### KI-034
**Bicep doesn't compile.**

- **Message:** `BCP079: This expression is referencing its own declaration` and `BCP238: Unexpected new line character after a comma`
- **Cause:** the load balancer referred to its own parts through itself; array items separated by commas across lines.
- **Fix:** `resourceId(…)` references; new-line separated items.
- **Status:** Fixed (ADR 0093). `bicep build` runs in CI.

### KI-035
**Pulumi Google: every resource name refused.**

- **Message:** `"name" ("public_0-98aea84") doesn't match regexp "^(?:[a-z](?:[-a-z0-9]{0,61}[a-z0-9])?)$"`
- **Cause:** Pulumi names a resource after its label, which had underscores.
- **Fix:** lowercase, hyphenated labels; machines get Terraform's names.
- **Status:** Fixed (ADR 0097). Seen 27 Nov 2026.

### KI-036
**Pulumi Google: attached disk has no project.**

- **Message:** `Failed to retrieve project, pid: , err: project: required field is not set`
- **Status:** Fixed (ADR 0097).

### KI-037
**Pulumi: no routing or NAT.**

- **Symptom:** on AWS the public load balancer can't be reached and private machines can't reach the internet; on Google private machines can't.
- **Cause:** Pulumi didn't build Terraform's route tables, NAT gateway, or Google's router and NAT.
- **Fix:** it does now. Proven on Google and on AWS, 27 Nov 2026: on AWS the public load balancer answered from the internet and a private machine reached the internet through NAT.
- **Status:** Fixed (ADR 0097).

## Google Cloud

### KI-041
**Google internal load balancer: instance in the wrong subnetwork.**

- **Message:** `Resource '…/instances/…' is expected to be in the subnetwork '…' but is in the subnetwork '…'`, `wrongSubnetwork`
- **Cause:** machines behind an internal load balancer were spread across subnets; Google needs them in the forwarding rule's.
- **Status:** Fixed (ADR 0092). Seen 26 Nov 2026 on a real deployment.

### KI-042
**Google: changing a machine requires stopping it.**

- **Message:** `Changing the machine_type … on a started instance requires stopping it. To acknowledge this, please set allow_stopping_for_update = true`
- **Cause:** right-sizing or moving a deployed machine; the code didn't allow a stop.
- **Fix:** `allow_stopping_for_update = true`, generated now. The machine restarts.
- **Status:** Fixed (ADR 0092).

### KI-043
**Google internal load balancer backends never healthy.**

- **Cause:** the firewall didn't admit Google's health probes from `35.191.0.0/16`.
- **Status:** Fixed (ADR 0089). Proven healthy 26 Nov 2026.

### KI-044
**Google data disks detached on a later run.**

- **Cause:** a machine and its separately attached disks "fight for control" without `ignore_changes = [attached_disk]`.
- **Status:** Fixed (ADR 0089). Proven with no drift 26 Nov 2026.

### KI-045
**Google: a new project's APIs are off.**

- **Symptom:** the first apply in a new project fails because the Compute Engine or IAM API is disabled.
- **Fix:** `gcloud services enable compute.googleapis.com iam.googleapis.com --project <project>`.
- **Status:** Workaround. The README says so.

### KI-134
**Google Migrate to VMs: a migrated server gets none of the planned firewall rules or identity.**

- **Cause:** `migrating-vms/<vm>.json` had no `networkTags`, so no planned firewall rule (each selects machines by tag) applied to the migrated server; no `serviceAccount`, so it ran as the default Compute Engine account; and `targetProject` was the placeholder `PROJECT_ID`.
- **Fix:** the body now carries the planned security group as its network tag, the tier's service account (new output `service_account_emails`), and the project taken from `network_id`. Regenerate the project and the hand-off.
- **Status:** Fixed (ADR 0115). Found 2 Dec 2026 preparing a real run; the migration itself not run yet.

### KI-135
**Google Migrate to VMs: a load balancer is left out along with its machines.**

- **Symptom:** `tofu apply $(cat handoff/exclude.args)` creates no instance group, backend service or forwarding rule for a load-balanced tier: OpenTofu skips everything that depends on an excluded machine. Seen in a plan of the CMDB sample (17 resources, no load balancer).
- **Fix:** after cutover, `handoff/gcp-adopt-migrated.sh` imports each migrated server into the project's own address and saves a plan that builds the load balancer around them. It applies nothing, and stops if the plan would replace or destroy anything. For the import to match, each server is now created under the project's name for it, and a boot disk size different from the plan's no longer replaces the server. Regenerate the hand-off.
- **Status:** Fixed (ADR 0118). Run for real 4 Dec 2026 (ADR 0119): two web servers moved from AWS by Migrate to VMs were imported, and the plan created the target pool and both forwarding rules around them, replacing nothing; the page answered from both servers through the load balancer. Found 3 Dec 2026.

### KI-137
**Google Migrate to VMs: "Unsupported operating system: amazonlinux2023".**

- **Symptom:** the first replication copies the disk, then the migrating VM shows `Failed to adapt the operating system of VM "<vm>": Unsupported operating system: amazonlinux2023.12`. No clone can be made.
- **Cause:** Migrate to Virtual Machines adapts each guest (drivers, Google's guest environment) and supports only the operating systems on its [list](https://cloud.google.com/migrate/virtual-machines/docs/5.0/reference/supported-os-versions). Amazon Linux 2023 is not on it; Amazon Linux 2 is, through an experimental conversion to Rocky Linux 8. The API has no setting to skip adaptation. The hand-off does not know each server's distribution, so it can't warn.
- **What to do:** check every source OS against Google's list before replicating (MOP-GCP-M2VM step 1). Move Amazon Linux 2023 servers by rebuilding on a supported OS, or with AWS-side tooling.
- **Status:** Workaround. Found 3 Dec 2026 on a real run; the same run with Ubuntu 24.04 replicated.

### KI-138
**Google Migrate to VMs: the clone "does not have access to service account".**

- **Symptom:** a test clone or cutover fails after about two minutes with `CLONE_ERROR`: `The user does not have access to service account '<tier>@<project>.iam.gserviceaccount.com'. User: 'service-<number>@gcp-sa-vmmigration.iam.gserviceaccount.com'`.
- **Cause:** the body sets the tier's own service account (ADR 0115), and the clone runs as Migrate to VMs' service agent, which needs `roles/iam.serviceAccountUser` on that account to attach it.
- **Fix:** the hand-off now also writes `handoff/gcp-grant-migrate-agent.sh`, which grants the agent that role on each planned service account the bodies use, and nothing else. Run it once before the first clone (MOP-GCP-M2VM).
- **Status:** Fixed (ADR 0117). Found 3 Dec 2026 on a real run.

### KI-140
**Google: migrated or planned servers can't write their logs: "Permission 'logging.logEntries.create' denied".**

- **Symptom:** the serial log of a server repeats `Cloud Logging Client Error: rpc error: code = PermissionDenied desc = Permission 'logging.logEntries.create' denied`, from Google's guest agent. Nothing from the server reaches Cloud Logging.
- **Cause:** each tier's service account is created with no roles, by design (identity.tf), so it lacks `roles/logging.logWriter` and `roles/monitoring.metricWriter`, which Google recommends for every VM's account. This applies to all generated Google servers, not only migrated ones.
- **Fix:** each tier's account is now granted those two roles, and nothing else, in Terraform (`google_project_iam_member.<tier>_telemetry`) and Pulumi. They don't depend on a machine, so the network apply of a hand-off creates them too. For a project generated before, regenerate it or run `gcloud projects add-iam-policy-binding <project> --member serviceAccount:<tier>@<project>.iam.gserviceaccount.com --role roles/logging.logWriter`, and the same for `roles/monitoring.metricWriter`.
- **Status:** Fixed (ADR 0120). Run for real 4 Dec 2026 (ADR 0121): a migrated Windows server's serial log had no "denied" errors. Found 4 Dec 2026 on a real run (ADR 0119).

## Azure

### KI-076
**Azure: private machines may have no way out to the internet.**

- **Symptom (expected):** private Azure machines can't install updates.
- **Cause:** the Azure output has no NAT gateway, so a machine relies on Azure's default outbound access, which Microsoft is retiring for new networks.
- **Seen so far:** not the problem yet. On 27 Nov 2026 machines behind the public load balancer reached the internet through its address, and the subnets still showed `defaultOutboundAccess: True`.
- **Fix:** private machines go out through a NAT gateway with its own address, as on AWS and Google. Existing deployments gain it on the next apply, and their outbound address changes to the NAT's.
- **Status:** Fixed (ADR 0100). Proven 27 Nov 2026 in Terraform, Bicep and Pulumi: private Red Hat and Ubuntu machines reached the internet from the NAT's address.

### KI-077
**Azure Free Trial: small sizes not available.**

- **Symptom:** `SkuNotAvailable: The requested VM size for resource 'Following SKUs have failed for Capacity Restrictions: Standard_B1ms' is currently not available in location 'eastus'.` Seen for Standard_B1ms and Standard_B1s in eastus, westus2, centralus, eastus2, westus3, southcentralus, northcentralus and canadacentral, and for Standard_DS1_v2 and Standard_F1s in westus2.
- **Workaround:** on a Free Trial, use Standard_D2as_v5, which had capacity, or upgrade the subscription to pay-as-you-go (the credit stays). Check one size cheaply first: `az vm create` a single machine with no public address and delete its group.
- **Status:** Workaround. Seen 27 Nov 2026.

### KI-078
**Azure Free Trial: 4 vCPUs in a region.**

- **Symptom:** `az vm list-usage --location <region>` shows `cores` and `standardBSFamily` limited to 4, and `PublicIPAddresses` to 3.
- **Workaround:** keep a test within 4 vCPUs (two 2-vCPU machines), or upgrade and request more.
- **Status:** Workaround. Seen 27 Nov 2026.

### KI-079
**Azure: A1_v2 can't boot current images.**

- **Symptom:** `The selected VM size 'Standard_A1_v2' cannot boot Hypervisor Generation '2'.`
- **Cause:** A-series runs only generation-1 images; the generated output uses generation-2 images.
- **Workaround:** don't pick A1_v2 by hand; the tool never chooses it.
- **Status:** Workaround. Seen 27 Nov 2026.

### KI-080
**Azure: "not found" just after creating, in a reused group name.**

- **Symptom:** Terraform: `Provider produced inconsistent result after apply ... root object was present, but now absent`, or `ResourceNotFound` for a network or load balancer it has just made.
- **Cause:** the resource group was deleted moments before and created again under the same name; Azure answered from the old one for a while.
- **Workaround:** delete the group (`az group delete -n <group> --yes`), clear the state, and use a new group name, or wait several minutes.
- **Status:** Workaround. Seen 27 Nov 2026.

### KI-081
**Azure: every plan wants to turn agent updates off.**

- **Symptom:** after a clean apply, `terraform plan` shows `vm_agent_platform_updates_enabled = true -> false` on every machine; Pulumi shows `vmAgentPlatformUpdatesEnabled: true => false`.
- **Cause:** Azure turns the setting on itself.
- **Fix:** the setting is ignored in Terraform and Pulumi.
- **Status:** Fixed (ADR 0099). Proven 27 Nov 2026: plans clean afterwards.

### KI-082
**Azure: Linux machines had no identity.**

- **Symptom:** `az vm show -g <group> -n <linux machine> --query identity.type` is empty, while Windows machines show `UserAssigned`.
- **Fix:** Linux machines get their tier's identity in both Terraform layouts. It is added in place.
- **Status:** Fixed (ADR 0099). Proven 27 Nov 2026. Bicep and Pulumi give machines their identity too since ADR 0100, proven the same day.

### KI-083
**Bicep: subnets refused, "Another operation ... in progress".**

- **Symptom:** `az deployment sub create` fails; the operations show each subnet with `Another operation on this or dependent resource is in progress.`
- **Cause:** subnets were separate resources, which Azure creates at once on one network and refuses.
- **Fix:** subnets are declared inside the network, which also stops a redeploy of the network deleting them.
- **Status:** Fixed (ADR 0099). Proven 27 Nov 2026.

### KI-084
**Azure: computer name refused.**

- **Symptom:** `Linux host name cannot exceed 64 characters in length or contain the following characters: ... _ ...` or `Windows computer name cannot be more than 15 characters long ...`.
- **Cause:** Bicep named machines with underscores (`prod_web_01`), and no Azure output limited Windows names to 15 characters.
- **Fix:** machines are named as in Terraform (`prod-web-01`); a Windows name over 15 characters keeps 10 and gains a 4-character hash (`prod-sql-s-5416`).
- **Status:** Fixed (ADR 0099). Bicep proven 27 Nov 2026; the 15-character rule is tested, not yet deployed.

### KI-085
**Pulumi Azure: name longer than maximum length 24.**

- **Symptom:** `could not make instance of 'azure:compute/managedDisk:ManagedDisk': name 'prod_web_02_data_1' plus 7 random chars is longer than maximum length 24`; the same for load balancer probes.
- **Cause:** Pulumi named resources itself: label plus a random suffix.
- **Fix:** every named Azure resource is named as in Terraform.
- **Status:** Fixed (ADR 0099). Proven 27 Nov 2026. A stack from before the fix renames everything: destroy it and deploy again.

### KI-088
**Red Hat on Azure: load balancer marks it unhealthy.**

- **Symptom:** the load balancer sends nothing to a Red Hat machine; from another machine, `curl http://<its address>:<port>` gets no answer though the service runs (`curl localhost:<port>` works).
- **Cause:** Azure's Red Hat images run firewalld, which allows only ssh, cockpit and dhcpv6-client. Azure's own network allows the port.
- **Workaround:** open the application's port in the machine: `firewall-cmd --permanent --add-port=<port>/tcp && firewall-cmd --reload`. A migrated server keeps its own firewall rules; this is for new builds.
- **Status:** Workaround. Seen 27 Nov 2026.

### KI-089
**Azure internal load balancer: a machine can't reach itself through it.**

- **Symptom:** from a machine behind an internal load balancer, some calls to the balancer's address get no answer, and the rest come from the other machines.
- **Cause:** Azure doesn't send a machine's own call back to it through its internal load balancer.
- **What to do:** test from another machine, or count only the answers. On 27 Nov 2026 each machine reached the other through the balancer.
- **Status:** By design.

### KI-090
**Cost estimate leaves out NAT.**

- **Symptom:** the estimate has no NAT line, though the output creates a NAT gateway for private machines.
- **Cause:** NAT wasn't priced for any cloud. On AWS and Azure it is $36.50 a month (gateway and address), on Google $1.02 a month per machine using it plus $3.65 for its address, plus data processed on all three.
- **Fix:** the estimate has a NAT line on AWS, Azure and Google. Oracle's NAT is named as not priced, and NAT data processing is named among what the estimate leaves out.
- **Status:** Fixed (ADR 0101).

### KI-086
**Bicep what-if lists Azure's defaults as changes.**

- **Symptom:** a second `az deployment sub what-if` shows `Modify` on the load balancer, network cards and machines, with properties such as `idleTimeoutInMinutes: 4` or `sku.tier: Regional` to "Delete".
- **Cause:** Azure adds defaults the template doesn't state; what-if reports them.
- **What to do:** nothing. Deploying again changed nothing on 27 Nov 2026: same machines, load balancer still serving.
- **Status:** By design.

### KI-105
**Azure: the provided ssh-ed25519 SSH key is not supported.**

- **Message:** `Error: - the provided ssh-ed25519 SSH key is not supported. Only RSA SSH keys are supported by Azure`, at `plan`.
- **Cause:** the azurerm provider for Terraform accepts only RSA keys for `admin_ssh_key`. Nothing in the generated project said so.
- **Fix:** the variable now says RSA and refuses anything else at `plan` with the command to make one (`ssh-keygen -t rsa -b 3072`); the README says so too.
- **Status:** Fixed (ADR 0106). Seen 29 Nov 2026.

### KI-124
**Azure Migrate hand-off: Az.Migrate can't replicate physical servers or VMs in other clouds.**

- **Message:** `Cannot validate argument on parameter 'SourceMachineType'. The argument "Physical" does not belong to the set "VMware,HyperV"`, from `Get-AzMigrateDiscoveredServer` (Az.Migrate 3.2.0).
- **Cause:** the old `azure-migrate-replicate.ps1` used Az.Migrate, which covers VMware (agentless) and Hyper-V only. Physical servers and AWS or Google VMs go through the replication appliance (agent-based, Site Recovery `InMageRcm`).
- **Fix:** `handoff/azure-replicate.sh` creates the `InMageRcm` replicated items through the Site Recovery API, as the portal does. The PowerShell script is kept for VMware only.
- **Status:** Fixed (ADR 0114). Seen 1 Dec 2026.

### KI-125
**Azure Migrate replication appliance: "The server has only 4 CPU cores".**

- **Symptom:** the appliance's prerequisites stop at "Memory and CPU validation failed" on an 8-vCPU Google `e2` machine.
- **Cause:** the check counts physical cores, and Google shows 8 vCPUs as 4 cores with 2 threads each.
- **Fix:** give the appliance 16 vCPUs (`e2-highcpu-16`, 16 GB). It also needs Windows Server 2022, 16 GB and two disks: 80 GB and 620 GB, or at least 600 GB free on one drive for its cache.
- **Status:** Workaround. Seen 1 Dec 2026.

### KI-126
**Azure Migrate replication appliance: installer stops at "IIS URL Rewrite Module 2 installation failed" (exit -8).**

- **Symptom:** `DRInstaller.ps1` enables IIS, prints "You must restart this server", then fails on the URL Rewrite module.
- **Cause:** the IIS role needs a restart before the module installs, and the installer doesn't restart.
- **Fix:** restart Windows and run `DRInstaller.ps1` again; the second run completes. Later, if registering the process server fails with `FailedToStopServices` (a service stuck starting), click **Retry**: it succeeded on the second try.
- **Status:** Workaround. Seen 1 Dec 2026.

### KI-127
**Azure Migrate appliance sign-in: "You don't have access to this", then AADSTS 530035.**

- **Symptom:** registering the appliance uses a device code. With a personal Microsoft account (e.g. Gmail-based), the sign-in says "You don't have access to this". Signed in to the right directory, it fails with error code 530035.
- **Cause:** the device-code page signs a personal account in to its own home, not the directory holding the subscription. And Entra ID security defaults block device-code sign-in.
- **Fix:** open `https://login.microsoftonline.com/<directory domain>/oauth2/deviceauth` (e.g. `kskdev87gmail.onmicrosoft.com`) instead of `microsoft.com/devicelogin`, and enter the code there. Turn security defaults off (Entra ID → Properties → Manage security defaults) only for the registration, and back on straight after. The code lasts 5 minutes; don't refresh or go back on the page (AADSTS900561).
- **Status:** Workaround (how Entra ID works). Seen 1 Dec 2026.

### KI-128
**Azure Migrate appliance: friendly name longer than 14 characters refused.**

- **Symptom:** "Failed to save the Appliance details", or the field stops accepting characters.
- **Fix:** 14 characters at most (e.g. `azmig-repl-01`). It can't be changed after registration.
- **Status:** Limitation. Seen 1 Dec 2026.

### KI-129
**Azure Migrate appliance: a Linux server fails validation.**

- **Messages, in the order seen:** a WMI error ("The client cannot connect to the destination…"); then `Unable to connect to server … Error code: 'TimedOut'`; then `Permission denied (password).`
- **Causes:** the credential's operating system defaults to **Windows**, so the appliance tried WMI; the source's firewall allowed SSH only from the administrator's address; and the saved password didn't match root's.
- **Fix:** add the credential as **Linux** with user `root`; allow SSH from the appliance's address to the source; set root's password with a terminal (`gcloud compute ssh … -- -t 'sudo passwd root'`) and allow password logins from the appliance's address only (`Match Address` in `sshd_config.d`). Check the source's `journalctl -u sshd` for `Accepted password for root from <appliance>`.
- **Status:** Workaround. Seen 1 Dec 2026.

### KI-130
**Azure Migrate replication fails with 28176: storage account doesn't allow key based authentication.**

- **Message:** `The storage account '<cache account>' provided does not allow key based authentication and it does not have vault Managed System Identity configured.`
- **Cause:** the project's cache storage account has shared-key access off, so Site Recovery must use the vault's managed identity, and the vault had none. Granting it, then starting replication 10 seconds later, still failed: new role assignments take minutes to apply.
- **Fix:** `azure-replicate.sh` gives the vault a system-assigned identity with Contributor and Storage Blob Data Contributor on the cache account only, then waits 5 minutes after new grants. Started 3 minutes after the grants, replication worked.
- **Status:** Fixed (ADR 0114). Seen 1 Dec 2026.

### KI-131
**Azure Migrate: preparing a source server from another cloud.**

- **Google's Ubuntu images:** their kernel (`6.8.0-*-gcp`) isn't on Microsoft's supported list, which needs an exact match for Ubuntu. Booting a listed generic kernel instead (`5.15.0-161-generic`) stopped at GRUB's `grub>` prompt, twice. Use a distribution whose image runs its stock kernel, such as RHEL.
- **RHEL 9.9:** not yet on Microsoft's list; 9.0–9.8 are. Google's `rhel-9` family moved to 9.9 in November 2026; the image `rhel-9-v20260310` is 9.7.
- **No Azure VM agent:** the migrated VM booted, but run-command failed with `VMAgentStatusCommunicationError`, and Azure Migrate's `LinuxAHBExtension` failed. Install `WALinuxAgent` on the source before replicating.
- **Google's guest environment** stays installed and fails every few seconds on Azure, filling the serial log. Remove it after cutover (or before, if the source can do without it).
- **Status:** Workaround. Seen 1 Dec 2026.

### KI-132
**Azure Migrate: the migrated server has no security group.**

- **Symptom:** the test VM's network interface (`nic-<vm>-00-test`) has no NSG, and the subnet has none either; the planned interface with `<project>-app-nsg` sat unused.
- **Cause:** Site Recovery creates its own interface, and its replication input has no field for a security group.
- **Fix:** the planned interface and its group link are left out of the network apply, and `azure-replicate.sh --attach-nsg` puts each migrated server's interface (test or cutover) in its planned group. Proven on the test VM.
- **Status:** Fixed (ADR 0114). Seen 1 Dec 2026.

### KI-133
**Azure Migrate: a migrated server behind a load balancer isn't in its backend pool.**

- **Cause:** as KI-132: Site Recovery's interface isn't the planned one, so the backend pool link doesn't apply to it.
- **Fix:** the network outputs now include `lb_backend_pool_ids`, and `azure-replicate.sh --attach-nsg` after cutover also puts each load-balanced server's interface in its planned pool. Test servers stay out of the pool. Regenerate the project and the hand-off.
- **Status:** Fixed (ADR 0118), not run for real. Found 1 Dec 2026.

## Oracle Cloud

### KI-096
**Oracle: 400-LimitExceeded launching E4.Flex machines.**

- **Message:** `Error: 400-LimitExceeded, The limit for this tenancy has been exceeded.` … `Suggestion: Request a service limit increase for this resource Core Instance`, on `LaunchInstance`.
- **Cause:** most sizes were VM.Standard.E4.Flex, and a new tenancy's `standard-e4-core-count` is 0. Its E5 limit was 13 cores.
- **Fix:** every size is VM.Standard.E5.Flex, the current generation. Check yours with `oci limits value list --service-name compute --compartment-id <tenancy>`.
- **Status:** Fixed (ADR 0103). Seen 28 Nov 2026.

### KI-097
**Oracle: machines behind the public load balancer can't reach the internet.**

- **Symptom:** the web machines' Oracle Cloud Agent reports no plugins; the private machines' report running.
- **Cause:** they were in a public subnet without a public address. Its route goes to the internet gateway, which only carries traffic for machines that have one. AWS had the same (ADR 0095).
- **Fix:** as on AWS, a machine behind a public load balancer goes in a private subnet and out through NAT, which is planned whenever there is one. **An existing deployment replaces those machines** on its next apply.
- **Status:** Fixed (ADR 0103). Seen 28 Nov 2026.

### KI-098
**Oracle: the public load balancer times out.**

- **Symptom:** `curl http://<load balancer address>/` times out; nothing connects on port 80.
- **Cause:** the load balancer had no security group, and its subnet had only Oracle's default security list, which lets in SSH and ICMP.
- **Fix:** each load balancer gets its own security group letting in its listener ports, from anywhere if public, from the network if internal.
- **Status:** Fixed (ADR 0103). Seen 28 Nov 2026.

### KI-099
**Oracle: SSH open to the internet on every subnet.**

- **Symptom:** the network's "Default Security List" allows TCP 22 from `0.0.0.0/0`, whatever the security groups say.
- **Cause:** Oracle creates it with every network, and every subnet used it.
- **Fix:** the generated code manages it (`oci_core_default_security_list`): all traffic out, nothing in but the ICMP path MTU discovery needs. What reaches a machine is decided by its security group alone.
- **Status:** Fixed (ADR 0103). Seen 28 Nov 2026.

### KI-100
**Oracle: a machine doesn't answer on its port although its security group allows it.**

- **Symptom:** the load balancer marks an Ubuntu or Oracle Linux machine unhealthy; its security group allows the port.
- **Cause:** Oracle's own Ubuntu and Oracle Linux images run a host firewall (iptables or firewalld) that lets in only SSH.
- **What to do:** open the application's port on the machine, as you would on-premises, e.g. `iptables -I INPUT 1 -p tcp --dport 80 -j ACCEPT` and save it. The README says so.
- **Status:** By design. Seen 28 Nov 2026.

### KI-101
**Oracle: 400-InvalidParameter, volumeSize 10 GB is not supported.**

- **Message:** `Error: 400-InvalidParameter, The requested volumeSize 10 GB is not supported. It should be between 50 GB and 32768 GB.`
- **Cause:** data disks were generated at their source size, and Oracle makes no block volume under 50 GB. The boot volume minimum was already handled (ADR 0089).
- **Fix:** a smaller data disk is planned at 50 GB on Oracle, priced at 50 GB, and the machine's reason says so. Other clouds keep the source size.
- **Status:** Fixed (ADR 0104). Seen 28 Nov 2026.

### KI-102
**Oracle state: lookup s3.us-ashburn-1.amazonaws.com: no such host.**

- **Message:** `Error: Failed to get existing workspaces: operation error S3: ListObjectsV2 ... Get "https://s3.us-ashburn-1.amazonaws.com/ocitest-tfstate?..." ... lookup s3.us-ashburn-1.amazonaws.com: no such host`
- **Cause:** the generated `s3` backend for Oracle had no endpoint, so it went to AWS. Its `region` was also left blank although the project's region was known.
- **Fix:** give the namespace (`--state-config bucket=...,key=...,namespace=<oci os ns get>`). The backend gets `endpoints = { s3 = "https://<namespace>.compat.objectstorage.<region>.oraclecloud.com" }`, the deployment's region and `use_lockfile = true`. Without a namespace, `backend.hcl.example` has the endpoint with `<namespace>` to fill in.
- **Status:** Fixed (ADR 0105). Seen 29 Nov 2026.

### KI-103
**Oracle state: NoSuchBucket for a bucket that exists.**

- **Message:** `NoSuchBucket: Either the bucket named 'ocitest-tfstate' does not exist in the namespace '...' or you are not authorized to access it`
- **Cause:** Oracle's S3-compatible API sees only buckets in the tenancy's S3 compartment, the root unless changed (Object Storage settings, or `oci os ns get-metadata`). The bucket was in another compartment.
- **What to do:** create the state bucket in that compartment, with versioning on. The README and `backend.hcl.example` say so.
- **Status:** By design. Seen 29 Nov 2026.

## DigitalOcean

### KI-106
**DigitalOcean: 401 Unable to authenticate you, with the token exported.**

- **Message:** `Error: Error creating VPC: POST https://api.digitalocean.com/v2/vpcs: 401 ... Unable to authenticate you`
- **Cause:** the generated `terraform.tfvars` set `do_token = "REPLACE_ME_DO_TOKEN"`, and a value in that file wins over `TF_VAR_do_token`, which the MOP said to export. Nutanix (`nutanix_password`) and Proxmox (`proxmox_api_token`) had the same.
- **Fix:** none of the three is in `terraform.tfvars` or has a default: they come from the environment only, and the README says so. A secret can no longer be written into a file that is often committed.
- **Status:** Fixed (ADR 0107). Seen 29 Nov 2026.

### KI-107
**DigitalOcean: a database size not sold in nyc3.**

- **Symptom:** a 1 vCPU, 2 GiB database was planned as `m-2vcpu-16gb` ($84 a month) in nyc3; the sizes API lists no `c-`, `g-` or `m-` size there.
- **Cause:** the catalog had no small dedicated-CPU sizes and no notion of where each is sold.
- **Fix:** `c-2`, `c-4`, `g-2vcpu-8gb` and `g-4vcpu-16gb` added, and each size's regions recorded from the API. In nyc1 that database is `c-2` ($42); in nyc3 it is on a shared CPU with a note naming the regions that sell dedicated ones.
- **Status:** Fixed (ADR 0107). Seen 29 Nov 2026.

### KI-108
**DigitalOcean: web Droplets reachable around their load balancer.**

- **Symptom:** a load-balanced web Droplet answered on port 80 at its own public address.
- **Cause:** every Droplet has a public address, and the web firewall allowed 80 and 443 from `0.0.0.0/0`.
- **Fix:** when every Droplet behind a firewall is behind a load balancer, those ports take traffic from the load balancer only (`source_load_balancer_uids`). Applied live: the Droplets were blocked directly, the load balancer still served both, the firewall changed in place.
- **Status:** Fixed (ADR 0107). Seen 29 Nov 2026.

### KI-109
**DigitalOcean: 403 Can not delete default VPCs.**

- **Message:** `Error: DELETE https://api.digitalocean.com/v2/vpcs/...: 403 ... Can not delete default VPCs`, at the end of `terraform destroy`.
- **Cause:** the first VPC in a region becomes that region's default, and DigitalOcean doesn't delete a default VPC. Terraform can't make a VPC not the default.
- **What to do:** nothing; it costs nothing. To remove it, make another VPC in that region the default, then delete it.
- **Status:** By design. Seen 29 Nov 2026.

### KI-110
**DigitalOcean: a new account isn't offered the larger sizes.**

- **Symptom:** the sizes API listed nothing over 8 vCPU / 32 GiB apart from GPUs; `m-8vcpu-64gb` and larger, and `g-16vcpu-64gb` and larger, were missing.
- **Cause:** not known for certain; likely the limits of a new account.
- **What to do:** check the sizes API before deploying machines that need them, and ask DigitalOcean support for a limit increase. The catalog keeps those sizes, taken to be where the other dedicated sizes are.
- **Status:** By design. Seen 29 Nov 2026.

## Inventory files

### KI-111
**CMDB import: wrong memory, CPU, OS or disks from Azure Migrate, Google Migration Center or AWS files.**

- **Symptom:** Azure Migrate's `*Memory (In MB)` read as GiB (4,096 MB as 4,096 GiB) and its disk as *storage in use*, second disks lost; Google Migration Center machines all 1 vCPU with no OS; an AWS Application Discovery file's OS read from `SMBiosId`, memory in MB as GiB, a disk from `DiskReadsPerSecondInKB`. Google files were even detected as RVTools and read as 0 workloads.
- **Cause:** headers were matched on characters (`os` inside `HostingLocation`), the unit wasn't read from the header, and detection lower-cased headers so `AllocatedProcessorCoreCount` couldn't be split.
- **Fix:** headers are matched on whole words; the unit comes from the header; a column of use or traffic is never an allocation; `Disk N size` columns become the disk list; peak use is preferred over average; logical cores are the vCPU.
- **Status:** Fixed (ADR 0108). Seen 29 Nov 2026 on six public files.

### KI-112
**Cloud export: disks counted as machines; unknown sizes as 1 vCPU / 1 GiB.**

- **Symptom:** an Azure VM-and-disk report gave 14 workloads for 5 VMs, each 1 vCPU / 1 GiB.
- **Cause:** disk rows were read as machines, and sizes the catalog doesn't sell (`Standard_D2as_v4`, `B2ms`, `D2s_v3`) fell back to the minimum without a word.
- **Fix:** disk rows attach to their VM; Azure and AWS size names are decoded; a size that still can't be read leaves the machine out, named in a finding ("Left out of the estate: N machines of unknown size").
- **Status:** Fixed (ADR 0108). Seen 29 Nov 2026.

### KI-113
**Memory that is MiB in a GiB column.**

- **Symptom:** a Google Migration Center lab file had `MemoryGiB` values like `32768` for 4-core machines: 32 TiB each.
- **Cause:** the file is wrong, not the reader.
- **What to do:** `assess` raises "Memory looks like the wrong unit" (over 128 GiB per vCPU, more than any machine sold). If the values are MiB, translate with `--map memory_mib=<column>` and the other columns.
- **Status:** By design. Seen 29 Nov 2026.

### KI-114
**Oracle Linux migrated as Ubuntu or Amazon Linux, and flagged as Oracle Database.**

- **Symptom:** `Oracle Linux 7` became Amazon Linux 2 on AWS and Ubuntu elsewhere, even on Oracle Cloud; the assessment raised "Oracle Database licensing to reconcile".
- **Fix:** Oracle Linux takes the cloud's Red Hat compatible image (Rocky Linux; Oracle Linux 9 on Oracle Cloud), and Oracle's operating systems are not taken for its database.
- **Status:** Fixed (ADR 0108). Seen 29 Nov 2026.

### KI-115
**A machine name became a link in the generated README.**

- **Symptom:** a name like `[Verify your account](https://phish.example/login)` was a clickable link in `README.md`, `architecture.md` and `migration-summary.md`; a `|` broke the tables.
- **Cause:** the name cleaner removed what can break out of code (quotes, braces, `${`, `<>`) but not Markdown's link syntax.
- **Fix:** `[`, `]`, `|` and `://` are replaced, and a leading `=`, `+` or `@` (a spreadsheet formula) removed, in every name, OS, cluster and network value. A hostile inventory through every renderer added no resource, provisioner, interpolation or script.
- **Status:** Fixed (ADR 0108). Seen 29 Nov 2026.

### KI-116
**A zip bomb or a fake .xlsx was opened.**

- **Symptom:** an `.xlsx` expanding 1,000 times was read into memory; a file that only claimed to be one ended in a traceback.
- **Fix:** before anything opens it, an `.xlsx` must be a zip that expands at most 100 times per part, 512 MB in all, in at most 10,000 parts. Four real RVTools exports expanded 10 to 12 times, to 63 MB at most.
- **Status:** Fixed (ADR 0108). Seen 29 Nov 2026.

## Proxmox VE and KubeVirt

### KI-117
**Proxmox: firewall rules created but not enforced.**

- **Symptom:** the generated security groups and VM rules exist, `pve-firewall status` says `disabled/running`, and a web VM answers SSH and ping although its group allows only 80 and 443.
- **Cause:** a Proxmox rule applies only when the firewall is on for the datacenter and for the VM, both off on a fresh install. The generated code turned on neither; the README asked for the datacenter switch by hand and never mentioned the VM's.
- **Fix:** every VM gets its firewall on with input policy DROP, and the datacenter firewall is turned on with input policy ACCEPT, so the hosts' own access is unchanged (`manage_datacenter_firewall = false` where it is managed elsewhere). Proven live: SSH and ping blocked, port 80 open, the host's API still answering, added in place.
- **Status:** Fixed (ADR 0112). Seen 29 Nov 2026.

### KI-118
**Proxmox, Nutanix: small VMs planned at 4 GiB.**

- **Symptom:** three 1 vCPU / 1 GiB VMs were created with 4,096 MB each on Proxmox.
- **Cause:** the shared on-premises size grid started at 1 vCPU / 4 GiB.
- **Fix:** shapes of 1x1, 1x2, 2x2 and 2x4 added: a small VM keeps its size.
- **Status:** Fixed (ADR 0112). Seen 29 Nov 2026.

### KI-119
**KubeVirt: spec.running is deprecated.**

- **Message:** `Warning: spec.running is deprecated, please use spec.runStrategy instead.` (KubeVirt v1.10.0)
- **Fix:** VMs are generated with `runStrategy: Always`. Re-applied over running VMs: no warning, no restart.
- **Status:** Fixed (ADR 0112). Seen 29 Nov 2026.

## Any cloud

### KI-091
**RVTools: templates counted as machines.**

- **Symptom:** the assessment counts more workloads than the estate runs, and many are powered off. A real export had 388 templates in 1,329 rows.
- **Cause:** the `Template` and `SRM Placeholder` columns of `vInfo` weren't read, so each template and each SRM placeholder was sized, priced and generated as a server.
- **Fix:** both are left out, and the assessment names them ("Left out of the estate: 388 templates").
- **Status:** Fixed (ADR 0102). Seen 28 Nov 2026.

### KI-092
**RVTools: rows with no VM name disappear.**

- **Symptom:** the assessment counts fewer workloads than `vInfo` has rows, with no message.
- **Cause:** a row with an empty `VM` cell was skipped without a word.
- **Fix:** it is still left out, and the assessment names it by its VM UUID ("Left out of the estate: 2 VMs with no name"). Name the VM in vCenter and export again if it is needed.
- **Status:** Fixed (ADR 0102). Seen 28 Nov 2026.

### KI-093
**Windows Server 2008 R2 counted twice in the assessment.**

- **Symptom:** "End-of-life OS: Windows Server 2008/R2 [20 affected]" and "Windows Server 2008 R2 [4 affected]" for 16 Windows 2008 and 4 Windows 2008 R2 machines.
- **Cause:** every label that matched counted the machine.
- **Fix:** each machine gets the most specific label it matches. The labels are now "Windows Server 2008" and "Windows Server 2008 R2".
- **Status:** Fixed (ADR 0102).

### KI-094
**Azure: os_disk disk_size_gb out of range (0 - 4095).**

- **Symptom:** `tofu validate` fails with `Error: expected os_disk.0.disk_size_gb to be in the range (0 - 4095), got 5120`. On AWS a disk over 16 TiB passes `validate` and fails when applied.
- **Cause:** disks were generated at their source size, whatever the cloud's limit.
- **Fix:** a disk over the cloud's limit (AWS 16 TiB; Azure 4,095 GiB boot, 32 TiB data; Google 64 TiB; Oracle 32 TiB) is planned at the limit and the machine is flagged "disk too large" everywhere, and that cloud is not eligible. Split the disk, or move the data, before migrating.
- **Status:** Fixed (ADR 0102). Seen 28 Nov 2026.

### KI-095
**RVTools: 0% utilization although the export has usage.**

- **Symptom:** "Little or no utilization data ... Only 0 of 3738 workloads (0%)", for an export whose vCPU and vMemory sheets have `Overall`, `Consumed` and `Active`.
- **Cause:** those sheets aren't read, on purpose. Their figures are from the moment the export ran, not a busy period, and sizing to one moment can leave a machine too small at its peak.
- **What to do:** machines are sized to what they were given in vCenter. To size to real use, add CPU and memory use over a busy period (peak or 95th percentile from monitoring) as utilization columns in a CMDB-style export.
- **Status:** By design (decided 28 Nov 2026, ADR 0102).

### KI-087
**Machines whose names clean up alike share one cloud name.**

- **Symptom (found in tests, not seen in a cloud):** `bicep build` fails with `BCP121: Resources: "vmDevWeb01", "vmDevWeb012" are defined with this same name`. Terraform and Pulumi would ask the cloud for two machines with one name.
- **Cause:** `DEV_WEB_01` and `dev web 01` both clean up to `dev-web-01`.
- **Fix:** the first keeps the name and the next gets its own (`dev-web-01-2`). Names that never clashed are unchanged.
- **Status:** Fixed (ADR 0099).

### KI-050
**Boot disk smaller than the image.**

- **Symptom:** the apply is refused for a boot disk below the image's size: Google Windows images are 50 GB, Azure's usually 127, and Oracle's minimum is 50. Found by reading the clouds' documentation before deploying, so the exact messages weren't seen.
- **Fix:** each cloud states its minimum and the boot disk is never below it (Google Windows 50 GB, Azure Windows 127 GB, Oracle 50 GB). The plan says when it raised one.
- **Status:** Fixed (ADR 0089). Proven on Google 26 Nov 2026.

### KI-051
**Oracle: one OCPU counted as one vCPU.**

- **Symptom:** Oracle machines had twice the CPU they needed; Windows licensing half the real figure.
- **Status:** Fixed (ADR 0088). Regenerating halves an Oracle machine's OCPUs.

### KI-052
**Oracle: no SUSE image, the plan fails.**

- **Symptom:** `images[0]` index error on a SUSE machine's image lookup.
- **Fix:** SUSE gets Oracle Linux 9, stated as a substitution.
- **Status:** Fixed (ADR 0093).

### KI-053
**Oracle: image lookup picks an Arm or GPU image.**

- **Status:** Fixed (ADR 0090): the lookup asks for images that fit the shape.

### KI-060
**Machine larger than any size in the catalog, silently shrunk.**

- **Symptom:** a 64 vCPU / 512 GB machine planned as 48/192 or smaller with nothing said.
- **Fix:** larger sizes in every catalog; anything still too big is marked "DOES NOT FIT" everywhere and that cloud isn't recommended.
- **Status:** Fixed (ADR 0086).

### KI-061
**VMware CSV "Provisioned MB" read as no disk.**

- **Symptom:** every machine gets a 30 GB boot disk regardless of its size.
- **Status:** Fixed (ADR 0089). A bare "Provisioned" header is still not read: its unit is unknown.

### KI-136
**Comparing clouds, the assessment and the executive report ignored an uploaded usage history.**

- **Symptom:** with a performance history uploaded, the generated project sized machines from use, but **Compare clouds**, **Assess** and the executive report still priced their allocation, so the numbers disagreed.
- **Cause:** those three parsed the inventory without the stored history; only the run applied it.
- **Fix:** all of them now size from the history, with the same percentile and period as the run.
- **Status:** Fixed (ADR 0116). Found 3 Dec 2026.

### KI-139
**Server movers: empty planned data disks created beside the copied ones.**

- **Symptom:** after the network apply with `handoff/exclude.args`, Google and Azure have an empty data disk for each one in the plan, unattached and billed. The mover then copies the servers' own disks.
- **Cause:** a planned data disk doesn't refer to its machine, so leaving the machine out didn't leave the disk out. On AWS the volume takes the machine's availability zone, so it was skipped with it.
- **Fix:** `exclude.args` also leaves out each machine's data disks and their attachments, on every cloud. Delete any already created (`<server>-data-<n>` on Google, `<server>-data-<n>` managed disks on Azure).
- **Status:** Fixed (ADR 0118). Run for real on Google 4 Dec 2026 (ADR 0119): the network apply created no data disk; Migrate to VMs copied the server's own (2 GB on AWS, created as 4 GB on Google) and its file and mount survived. Found 4 Dec 2026 reading the hand-off code.

## The hosted service

### KI-070
**Database connections run out.**

- **Symptom:** API requests fail with database connection errors under ordinary load.
- **Cause:** each store opened its own connection pool against a `db-f1-micro` database, which allows few connections.
- **Fix:** one shared pool.
- **Status:** Fixed (November 2026).

### KI-072
**The live database had a public address.**

- **Symptom:** `gcloud sql instances describe iactranslate-db` shows `ipv4Enabled: true` and a PRIMARY address, though ADR 0068 says it was removed.
- **Risk:** no networks are authorized and connections must be encrypted, so only Google's signed-in connectors can reach it. But it isn't what the record says.
- **Cause:** ADR 0068's last step (removing the public address) was never run. The audit log shows the private address added on 15 Sep 2026 and no change to the public one until this fix.
- **Fix:** `gcloud sql instances patch iactranslate-db --no-assign-ip`, after confirming nothing uses it: the API has no Auth Proxy and reaches the database over Direct VPC egress. Took 76 seconds; no errors in the API or database logs; the API kept reaching the database.
- **Check it stays fixed:** `gcloud sql instances describe iactranslate-db --format='value(settings.ipConfiguration.ipv4Enabled)'` prints `False`.
- **Status:** Fixed 27 Nov 2026.

### KI-073
**Checking a restored database: the `postgres` user can't read the app's tables.**

- **Symptom:** the tables are listed but every query fails with a permission error; or `information_schema.tables` shows none, because it only lists tables you can access.
- **Cause:** on Cloud SQL, `postgres` isn't a superuser, and the tables belong to `iacapp`.
- **Fix:** set a new password for `iacapp` on the **restored** instance only and connect as `iacapp` (MOP 8 step 4).
- **Status:** Workaround. Seen 27 Nov 2026, rehearsing MOP 8.

### KI-074
**Pulumi Google: Windows silent after an early restart.**

- **Symptom:** both Windows machines booted and started Google's agent, were restarted 90 seconds after creation for a test, and then printed nothing past the Windows Boot Manager, through a second restart.
- **Likely causes:** restarting during Windows' first-boot setup; or no service account (Pulumi's machines have none, Terraform's do), which the agent logged as missing credentials.
- **Fix:** Pulumi's machines get a service account per tier, as Terraform's; and don't restart a new Windows machine until its serial console shows Google's startup script runner ("Running metadata script runner … for \"startup\" event"). Newer images don't print "Windows is Ready to use".
- **Status:** Fixed (ADR 0098). Proven 27 Nov 2026: after a restart once booted, both Windows machines ran their scripts within 30 seconds.

### KI-075
**Google public load balancer: different address for HTTP and HTTPS.**

- **Symptom:** port 80 and port 443 have different IP addresses, so one web address can't point at both.
- **Cause:** each forwarding rule took its own ephemeral address.
- **Fix:** one reserved address for every port. Existing deployments get a new public address once: update DNS.
- **Status:** Fixed (ADR 0098). Proven 27 Nov 2026 in Terraform and Pulumi.

