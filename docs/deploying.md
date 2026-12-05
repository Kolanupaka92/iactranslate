# Deploying the generated code

*Author and owner: Sai Kolanupaka*

Step-by-step procedures (MOPs) for deploying what IaCTranslate generates, one per
cloud and tool. Each is named, so a ticket or a runbook can point at it: "follow
MOP-AWS-TF".

Each MOP says whether it has been **run for real**: applied to a real account,
checked and destroyed. The others are written from the generated code and its
tests, and the first real run is the real check. When something fails, look it up
in [Known issues](known-issues.md) by the error text.

| MOP | Cloud | Tool | Run for real |
|---|---|---|---|
| [Playbooks](#migration-playbooks--the-whole-move-after-one-sign-in) | AWS, Azure, Google | `handoff/playbook.sh`: a server mover end to end | Google from AWS, 4 Dec 2026, every phase; AWS up to replication, 4 Dec 2026 (ADR 0121); Azure not yet |
| [MOP-AWS-TF](#mop-aws-tf--aws-with-terraform) | AWS | Terraform / OpenTofu | Yes, 26 Nov 2026 (ADR 0095) |
| [MOP-AWS-CFN](#mop-aws-cfn--aws-with-cloudformation) | AWS | CloudFormation | Yes, 27 Nov 2026 (ADR 0096) |
| [MOP-AWS-CDK](#mop-aws-cdk--aws-with-cdk) | AWS | CDK (Python) | Yes, 27 Nov 2026 (ADR 0096) |
| [MOP-AWS-PULUMI](#mop-aws-pulumi--aws-with-pulumi) | AWS | Pulumi (Python) | Yes, 27 Nov 2026 (ADR 0096) |
| [MOP-AWS-ADOPT](#mop-aws-adopt--adopt-running-aws-servers) | AWS | Terraform, adopting running servers | Yes, 27 Nov 2026 (ADR 0091) |
| [MOP-AWS-MGN](#mop-aws-mgn--move-servers-with-aws-application-migration-service) | AWS | Application Migration Service, from `iactranslate handoff` | Up to the test launch, 30 Nov 2026 (ADR 0113) |
| [MOP-GCP-TF](#mop-gcp-tf--google-cloud-with-terraform) | Google Cloud | Terraform / OpenTofu | Yes, 24 and 26 Nov 2026 (ADR 0084, 0092) |
| [MOP-GCP-PULUMI](#mop-gcp-pulumi--google-cloud-with-pulumi) | Google Cloud | Pulumi (Python) | Yes, 27 Nov 2026 (ADR 0097, 0098) |
| [MOP-GCP-M2VM](#mop-gcp-m2vm--move-servers-with-google-migrate-to-virtual-machines) | Google Cloud | Migrate to Virtual Machines, from `iactranslate handoff` | Yes, to cutover, 4 Dec 2026 (ADR 0117, 0119) |
| [MOP-AZ-TF](#mop-az-tf--azure-with-terraform) | Azure | Terraform / OpenTofu | Yes, 27 and 29 Nov 2026 (ADR 0099, 0100, 0106) |
| [MOP-AZ-BICEP](#mop-az-bicep--azure-with-bicep) | Azure | Bicep | Yes, 27 Nov 2026 (ADR 0099, 0100) |
| [MOP-AZ-PULUMI](#mop-az-pulumi--azure-with-pulumi) | Azure | Pulumi (Python) | Yes, 27 Nov 2026 (ADR 0099, 0100) |
| [MOP-AZ-MIGRATE](#mop-az-migrate--move-servers-with-azure-migrate) | Azure | Azure Migrate replication appliance, from `iactranslate handoff` | Up to a test migration, 1 Dec 2026 (ADR 0114) |
| [MOP-OCI-TF](#mop-oci-tf--oracle-cloud-with-terraform) | Oracle Cloud | Terraform / OpenTofu | Yes, 28–29 Nov 2026 (ADR 0103–0105) |
| [MOP-DO-TF](#mop-do-tf--digitalocean-with-terraform) | DigitalOcean | Terraform / OpenTofu | Yes, 29 Nov 2026 (ADR 0107) |
| [MOP-NTNX-TF](#mop-ntnx-tf--nutanix-ahv-with-terraform) | Nutanix AHV | Terraform / OpenTofu | No |
| [MOP-PVE-TF](#mop-pve-tf--proxmox-ve-with-terraform) | Proxmox VE | Terraform / OpenTofu | Yes, 29 Nov 2026 (ADR 0112) |
| [MOP-K8S](#mop-k8s--kubernetes-with-kubevirt) | Kubernetes (KubeVirt) | kubectl | Yes, 29 Nov 2026 (ADR 0112) |

Before any of them, the inventory itself: [MOP-RVTOOLS](#mop-rvtools--check-an-rvtools-export-before-using-it),
run for real on four real exports, 28 Nov 2026 (ADR 0102). Azure Migrate, Google Migration Center,
AWS Application Discovery and Azure VM reports were run on six public files, 29 Nov 2026 (ADR 0108):
`assess` each first and check the vCPU, memory and storage totals against the source.

## Migration playbooks — the whole move after one sign-in

`iactranslate handoff <project>` writes `handoff/playbook.sh` for AWS, Azure and Google projects
(ADR 0121). It runs the server-mover runbook below for its cloud (MOP-AWS-MGN, MOP-AZ-MIGRATE or
MOP-GCP-M2VM) in phases. It asks before applying, cutting over or deleting, and it picks up where it
stopped when run again.

1. Sign in to each cloud involved, with its own CLI:
   - **Google:** `gcloud auth login`, and `aws login` for an AWS source.
   - **Azure:** `az login`.
   - **AWS:** `aws login`.
2. Set the project in `terraform.tfvars`, as for any apply.
3. Read the phases and settings: `handoff/playbook.sh --help`.
4. Run it. For example:

   ```bash
   handoff/playbook.sh --aws-region us-east-2
   ```

   That is Google, with the servers in AWS us-east-2.

   ```bash
   handoff/playbook.sh --migrate-rg mig-rg --vault mig-vault --credential linux-root
   ```

   That is Azure.

   ```bash
   handoff/playbook.sh --hosts hosts.txt
   ```

   That is AWS, with the agent installed over ssh.
5. `handoff/playbook.sh --list` shows what is done. `handoff/playbook.sh test --redo` runs one
   phase again.
6. For a trial only: `handoff/playbook.sh cleanup-trial`.

**Steps that stay manual**, and the playbook waits for them:

- **Azure:** the replication appliance.
- **Google:** Azure and VMware sources. Add the source in the console, then run with
  `--source existing --source-id <id>`.
- **AWS:** Windows sources, and MGN's service roles on a new account (KI-121).

**Run for real:** Google, with an AWS source, every phase but cleanup-trial, 4 Dec 2026, in 56 minutes
(ADR 0121). Azure and AWS: not yet.

---

## MOP-RVTOOLS — check an RVTools export before using it

1. **Export everything:** RVTools *Export all to xlsx*. `vInfo` is required;
   `vDisk` gives each disk (otherwise `Provisioned MiB` is one disk).
2. **Assess first:** `iactranslate assess export.xlsx`. Check the workload count
   against vCenter. "Left out of the estate" names templates, SRM placeholders and
   VMs with no name, none of which is counted (KI-091, KI-092).
3. **Check the totals against the sheets:** vCPU against the sum of `CPUs`,
   storage against the sum of `vDisk` `Capacity MiB` / 1024.
4. **Decide on what is flagged before translating:** powered-off machines,
   end-of-life systems, and in `recommend`, any cloud marked NOT ELIGIBLE (a disk
   too large, a machine too large, or no image).
5. **Translate, then `tofu validate`.** "disk too large" in the README means the
   data won't fit as is (KI-094).

RVTools' own usage figures are not used, by design (KI-095): sizing is to allocation unless utilization over a busy period is supplied.

## Before any deployment

These apply to every MOP below.

1. **Read the plan, not just the summary.** Open `README.md`, `decisions.json` and
   `documentation/migration-summary.md` in the generated folder. Anything marked
   "DOES NOT FIT", "OS substituted" or "OS FAMILY CHANGED" needs a decision first.
2. **Use remote state for anything you keep.** Generate with `--state-backend` or
   follow the README's "Terraform state" section. Local state is for trials.
3. **Plan, save the plan, apply that plan.** `terraform plan -out=x.tfplan`, read
   it, `terraform apply x.tfplan`. Never `apply` without reading what it creates.
4. **After applying, plan again. It must say "No changes".** Anything else is a
   defect: record it in [Known issues](known-issues.md).
5. **Stop rules for a trial:** a cost limit agreed in advance; destroy everything
   in the same session; if an apply fails partway, destroy what exists before
   investigating for long.
6. **Destroy, then prove it's empty.** List each resource type afterwards; don't
   trust the destroy summary alone. Some things outlive a destroy by design (see
   MOP-AWS-CFN step 7).

`terraform` and `tofu` are interchangeable in every command here.

---

## MOP-AWS-TF — AWS with Terraform

**Run for real:** yes, 54 resources in us-east-2 on 26 Nov 2026 (ADR 0095).

1. **Sign in.** With the AWS CLI v2.32 or later: `aws login --region <region> --profile <name>`, and approve in the browser. Terraform can't read these sessions, so add a profile that asks the CLI for them:
   ```ini
   # ~/.aws/config
   [profile <name>-terraform]
   credential_process = aws configure export-credentials --profile <name> --format process
   region = <region>
   ```
   Use `export AWS_PROFILE=<name>-terraform` for every Terraform command below.
2. **Check the account can run it.**
   - Plan type: `aws freetier get-account-plan-state --region us-east-1`. A Free plan allows only free-tier instance types ([KI-002](known-issues.md#ki-002)): `aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true`.
   - vCPU limit: `aws service-quotas get-service-quota --service-code ec2 --quota-code L-1216C47A`. Must cover the plan's total vCPUs.
3. **Set inputs** in `terraform.tfvars`: `region`; `acm_certificate_arn` to serve HTTPS (empty means HTTP only, and the plan warns); `ami_overrides` only to pin images.
4. `terraform init`, then `terraform plan -out=aws.tfplan`. Read it. Expect only creates.
5. `terraform apply aws.tfplan`. About 3 minutes for a small estate.
6. **Verify:**
   - `terraform plan` → "No changes".
   - No public address on anything behind a load balancer: `aws ec2 describe-instances --query 'Reservations[].Instances[].[Tags[?Key==`Name`]|[0].Value,PublicIpAddress]'`. Only stand-alone public machines may have one ([KI-010](known-issues.md#ki-010)).
   - Disks encrypted at their planned sizes: `aws ec2 describe-volumes --query 'Volumes[].[Size,Encrypted]'`.
   - Load balancer targets healthy: `aws elbv2 describe-target-health --target-group-arn <arn>`. A target only turns healthy once your application answers on its port.
   - Windows: `aws ec2 get-console-output --instance-id <id> --latest` shows "Windows is Ready to use".
7. **Destroy:** `terraform destroy`. Then confirm none left: VPCs (non-default), NAT gateways, load balancers, target groups, Elastic IPs, volumes, instances and IAM roles named after the project.
8. **Sign out** when finished: `aws logout --profile <name>`.

## MOP-AWS-CFN — AWS with CloudFormation

**Run for real:** yes, 27 Nov 2026 (ADR 0096).

1. Sign in as MOP-AWS-TF step 1. The AWS CLI reads `aws login` sessions directly; use `--profile <name>`.
2. Check limits as MOP-AWS-TF step 2.
3. **Find the parameters** the template needs: `README.md` lists them. Images with no AWS shortcut (Red Hat, SUSE, Rocky) need an AMI id:
   ```bash
   aws ec2 describe-images --owners 309956199498 --filters 'Name=name,Values=RHEL-9.*_HVM-*-x86_64-*' --query 'sort_by(Images,&CreationDate)[-1].ImageId' --output text
   ```
4. **Deploy:**
   ```bash
   aws cloudformation deploy --template-file template.json --stack-name <stack> --parameter-overrides AmiIdRhel9=<ami> [AcmCertificateArn=<arn>]
   ```
   About 3 minutes. Templates over 51,200 bytes need `--s3-bucket`.
5. **Verify:** deploy the same command again → "No changes to deploy". Then `aws cloudformation detect-stack-drift` and read the result: `IN_SYNC`. Then the checks in MOP-AWS-TF step 6. Expect one boot disk per machine at its planned size: more disks than planned means [KI-020](known-issues.md#ki-020).
6. **Before deleting, note the data disks.** They outlive the stack by design:
   ```bash
   aws ec2 describe-volumes --filters Name=attachment.instance-id,Values=<instance ids> --query 'Volumes[?Attachments[0].DeleteOnTermination==`false`].VolumeId'
   ```
7. **Delete:** `aws cloudformation delete-stack --stack-name <stack>`, wait, then delete the volumes from step 6 once you're sure you don't need them: `aws ec2 delete-volume --volume-id <id>`.

## MOP-AWS-CDK — AWS with CDK

**Run for real:** yes, 27 Nov 2026 (ADR 0096).

1. Sign in as MOP-AWS-CFN step 1. Install Node 22 or later and Python 3.10 or later.
2. `pip install -r requirements.txt` (in a virtual environment).
3. **Bootstrap once per account and region:**
   ```bash
   npx aws-cdk@<version> bootstrap aws://<account>/<region>
   ```
   This creates a `CDKToolkit` stack with a storage bucket and deployment roles.
4. `npx aws-cdk@<version> synth` and read the template.
5. **Deploy:**
   ```bash
   npx aws-cdk@<version> deploy --require-approval never --parameters AmiIdRhel9=<ami> [--parameters AcmCertificateArn=<arn>]
   ```
6. **Verify:** deploy again → "(no changes)"; then MOP-AWS-TF step 6.
7. **Destroy:** note the data disks (MOP-AWS-CFN step 6), `npx aws-cdk@<version> destroy --force`, then delete those disks.
8. **To remove the bootstrap too:** delete the `CDKToolkit` stack. AWS keeps its bucket: empty it (all object versions) and delete it.

## MOP-AWS-PULUMI — AWS with Pulumi

**Run for real:** yes, 27 Nov 2026 (ADR 0096), and again after its routing was added (ADR 0097): 50 resources, the public load balancer reachable from the internet, private machines out through NAT.

1. Sign in as MOP-AWS-TF step 1 and use the `-terraform` profile: the Pulumi AWS provider can't read `aws login` sessions either.
2. **Python environment:** a virtual environment with `pip` in it, then `pip install -r requirements.txt`.
3. **State:** `pulumi login` (Pulumi Cloud) or `pulumi login file://<folder>` (local). Set `PULUMI_CONFIG_PASSPHRASE` for local state.
4. `pulumi stack init <stack>`; `pulumi config set acmCertificateArn <arn>` to serve HTTPS.
5. `pulumi preview`, read it, then `pulumi up`. About 2.5 minutes.
6. **Verify:** `pulumi preview` → all unchanged; then MOP-AWS-TF step 6.
7. **Destroy:** `pulumi destroy`, then `pulumi stack rm <stack>`.

## MOP-AWS-ADOPT — adopt running AWS servers

**Run for real:** yes, 27 Nov 2026: two running servers in a default network, with public addresses and unencrypted 8 GB disks, adopted, checked and switched to the `for_each` layout without being touched (ADR 0091).

1. Export the fleet with **EC2 instance ids**, as `Instance Name,InstanceId,InstanceType,Platform,VolumeSize`:
   ```bash
   aws ec2 describe-instances --query 'Reservations[].Instances[].[Tags[?Key==`Name`]|[0].Value,InstanceId,InstanceType]' --output text
   ```
   Other ids are not adopted, and the plan says so.
2. Generate. `imports.tf` holds one `import` block per server. Sign in as MOP-AWS-TF step 1.
3. `terraform plan -out=adopt.tfplan`. **Every adopted server must be imported, and nothing may say "must be replaced" or "will be destroyed".** Stop if anything does ([KI-013](known-issues.md#ki-013)).
4. Read each adopted server's changes: `terraform show -json adopt.tfplan`. Expect only `user_data_replace_on_change` (Terraform's own setting) and, if the size changes, `instance_type` (stops and starts the server). Its network, security groups, image, boot disk, public address, role and tags stay as they are ([KI-016](known-issues.md#ki-016)).
5. `terraform apply adopt.tfplan`. Then check the same servers survived: the same instance ids and **the same launch time** (`aws ec2 describe-instances --instance-ids …`), and `terraform plan` → "No changes".
6. The generated network, load balancers and roles are for new servers. Moving an adopted server into it is a replacement: do it deliberately, one at a time, `terraform apply -replace=<address>`.
7. **`terraform destroy` deletes adopted servers too.** To stop managing one without deleting it: `terraform state rm <address>`, then remove its `import` block and resource.

---

## MOP-AWS-MGN — move servers with AWS Application Migration Service

**Run for real:** yes, up to the test launch, 30 Nov 2026 (ADR 0113). One Linux server was imported, its agent joined the imported record, and it replicated with the planned size, subnet and security group. The test launch needs a Paid plan ([KI-123](known-issues.md#ki-123)).

iactranslate builds the landing zone; MGN copies the servers into it (ADR 0111). Sign in as MOP-AWS-TF step 1.

1. **Set up MGN once per account and region** ([KI-121](known-issues.md#ki-121)). `aws mgn initialize-service`, then check `aws mgn list-waves`. If it says "Account not initialized":
   - Make sure these roles exist under `/service-role/`, each in its same-named instance profile: `AWSApplicationMigrationReplicationServerRole`, `ConversionServerRole`, `LaunchInstanceWithSsmRole` and `LaunchInstanceWithDrsRole` (EC2 trust, the AWS managed policy of the same name), and `AWSApplicationMigrationMGHRole` and `AgentRole` (trust `mgn.amazonaws.com`).
   - `aws mgn create-replication-configuration-template`, with a staging subnet that reaches the internet, `--create-public-ip`, `--replication-server-instance-type t3.small` and `--ebs-encryption DEFAULT`. On a Free plan the replication server must be a free-tier type ([KI-002](known-issues.md#ki-002)).
2. **Build the network without the machines.**
   - `iactranslate handoff <project>` writes `handoff/exclude.args`.
   - `tofu plan -out=net.tfplan $(cat handoff/exclude.args)`, and read it: no `aws_instance`, `aws_ebs_volume` or `aws_volume_attachment`.
   - `tofu apply net.tfplan`, then plan again with the same arguments: no changes.
3. **Hand MGN the plan.**
   - `tofu output -json > outputs.json`, then `iactranslate handoff <project> --outputs outputs.json`. It writes `handoff/mgn-import.csv`.
   - Upload the file to S3, then `aws mgn start-import --s3-bucket-source s3Bucket=<bucket>,s3Key=mgn-import.csv,s3BucketOwner=<account>`.
   - `list-imports` must say `SUCCEEDED`. If it doesn't, `list-import-errors --import-id <id>` names the row ([KI-120](known-issues.md#ki-120)).
   - Check one server: `aws mgn get-launch-configuration --source-server-id <s-…>` points to an EC2 launch template. That template must hold the planned instance type, subnet, security group and tags. `targetInstanceTypeRightSizingMethod` must be `NONE`, or MGN picks its own size.
4. **Install the agent on each source server** with `--user-provided-id <inventory name>`, so it joins the imported server rather than making a new one. The install takes about 20 minutes, longer than an `aws login` session ([KI-122](known-issues.md#ki-122)):
   - Use credentials from a role with `AWSApplicationMigrationAgentInstallationPolicy`: `aws sts assume-role --duration-seconds 3600`.
   - Pass them on standard input, not in a file or your shell history.
   - Check that `describe-source-servers` still lists one server per name.
5. **Replicate, then test** (Paid plan only: [KI-123](known-issues.md#ki-123)). A source outside AWS reaches the replication server over the internet: `--data-plane-routing PUBLIC_IP` and TCP 1500 out.
   - Wait for `lifeCycle.state` = `READY_FOR_TEST`. The steps are in `dataReplicationInfo.dataReplicationInitiation.steps`.
   - `aws mgn start-test --source-server-ids <s-…>`. Check the test instance's type, subnet, security group and tags against the plan, and that it boots: status checks 2/2, and the console output.
6. **Cut over** with `start-cutover`, then `finalize-cutover`, per MGN's own runbook. Adopt the new servers into Terraform with MOP-AWS-ADOPT.
7. **For a trial, clean up.** The playbook's `cleanup-trial` does all of this ([KI-141](known-issues.md#ki-141)). By hand:
   - Terminate the test instances (`terminate-target-instances`), then `disconnect-from-service` and `delete-source-server`. Disconnecting stops the replication server and deletes the staging disks.
   - Delete the import bucket, the wave and the application, and uninstall the agent from the source.
   - `tofu destroy $(cat handoff/exclude.args)`.
   - Check no MGN-tagged instances, volumes or snapshots are left.

---

## MOP-GCP-TF — Google Cloud with Terraform

**Run for real:** yes, twice: 16 resources (ADR 0084), then 37 with Windows, data disks and both load balancers (ADR 0092).

1. **Sign in for Terraform:** `gcloud auth application-default login`. Tick the Google Cloud box on the consent page. If it never completes, give the tools the credential `gcloud` already has: `GOOGLE_OAUTH_ACCESS_TOKEN="$(gcloud auth print-access-token)"` (an hour, not saved).
2. **Use a separate project for trials.** Turn on the APIs a new project has off:
   ```bash
   gcloud services enable compute.googleapis.com iam.googleapis.com --project <project>
   ```
3. **Check quotas:** `gcloud compute regions describe <region> --project <project>`. A new project has 24 E2 CPUs.
4. Set `gcp_project` in `terraform.tfvars` (and `region`, `zone` if needed).
5. `terraform init`, `terraform plan -out=gcp.tfplan`, read, `terraform apply gcp.tfplan`.
6. **Verify:**
   - `terraform plan` → "No changes" (a stale output value only is fine: `terraform apply -refresh-only`).
   - Machines behind a load balancer have no external address.
   - Internal load balancer backends healthy: `gcloud compute backend-services get-health <name> --region <region>`.
   - HTTP and HTTPS share one public address: `gcloud compute forwarding-rules list`.
   - Windows: `gcloud compute instances get-serial-port-output <vm> --zone <zone>` shows `Running metadata script runner`.
7. **Destroy:** `terraform destroy`; then list instances, disks, networks, firewall rules, forwarding rules, target pools, routers, instance groups, backend services and health checks. All empty.
8. When finished: `gcloud auth application-default revoke`.

## MOP-GCP-PULUMI — Google Cloud with Pulumi

**Run for real:** yes, 27 Nov 2026: 38 resources, both load balancers on one public address, NAT, and Windows proven (ADR 0097, 0098).

1. Sign in as MOP-GCP-TF step 1; enable APIs as step 2.
2. Python environment and state as MOP-AWS-PULUMI steps 2 and 3.
3. `pulumi config set gcpProject <project>`.
4. `pulumi preview`, read, `pulumi up` (about 90 seconds). Verify as MOP-GCP-TF step 6 with `pulumi preview` in place of `terraform plan`: expect all unchanged.
5. Windows machines take a few minutes on their first boot: don't restart them before the serial console shows `Running metadata script runner … for "startup" event`.
6. `pulumi destroy`, `pulumi stack rm`.

## MOP-GCP-M2VM — move servers with Google Migrate to Virtual Machines

**Run for real:** yes, up to a test clone, 3 Dec 2026 (ADR 0117), and through cutover, 4 Dec 2026 (ADR 0119): two Ubuntu 24.04 web servers (one with a data disk) and a Windows Server 2022 server on AWS EC2 were cut over into the planned network, then `gcp-adopt-migrated.sh` built the load balancer around the web servers without replacing them. Traffic between tiers through the planned rules is not proven.

For VMs in AWS, Azure and VMware. Sign in as MOP-GCP-TF step 1. The calls below use `T=$(gcloud auth print-access-token)` and `S=https://vmmigration.googleapis.com/v1/projects/<project>/locations/<region>/sources/<source>`. In zsh write `${S}:fetchInventory`, with braces: in `$S:fetch…` zsh reads the colon as a modifier and curl gets a broken URL.

1. **Check each source OS** against [Google's list](https://cloud.google.com/migrate/virtual-machines/docs/5.0/reference/supported-os-versions) ([KI-137](known-issues.md#ki-137)). Amazon Linux 2023 is not on it; Amazon Linux 2 only through an experimental conversion.
2. **Build the network without the machines**, as MOP-AZ-MIGRATE step 2: `tofu apply` with `$(cat handoff/exclude.args)`, `tofu output -json > outputs.json`, `iactranslate handoff <project> --outputs outputs.json`. The load balancer is left out with its machines until step 10 ([KI-135](known-issues.md#ki-135)), and so are the data disks: the mover copies them ([KI-139](known-issues.md#ki-139)).
3. **Enable the API:** `gcloud services enable vmmigration.googleapis.com --project <project>`, then run `handoff/gcp-grant-migrate-agent.sh` ([KI-138](known-issues.md#ki-138)).
4. **AWS source** (AWS side): an IAM user with Google's documented policy only (Describe, CreateTags, CreateSnapshot, StopInstances; snapshot reads and deletes conditioned on the tag `m2vm-resource=snapshot`), and an access key. Tag each server, e.g. `m2vm-migrate=true`.
5. **Add the source** in the console: Migrate to Virtual Machines → Sources → Add source → AWS, the region and the key, inventory tag from step 4. This also creates the host project as a target project. Wait for **Active**.
6. **Check the inventory:** `curl -H "Authorization: Bearer $T" "${S}:fetchInventory?forceRefresh=true"` lists each tagged server with its `vmId`.
7. **Create each migrating VM** from its body plus `"sourceVmId": "<vmId>"`: `POST ${S}/migratingVms?migratingVmId=<name>`. Read it back: the target defaults are stored as written.
8. **Replicate:** `POST ${S}/migratingVms/<name>:startMigration`. Watch `state` and `currentSyncInfo` until `lastSync` has a time and `error` is empty (14 minutes for 2 GB used; most of it post-processing at 99%).
9. **Test clone:** `POST ${S}/migratingVms/<name>/cloneJobs?cloneJobId=test-1`, wait for `SUCCEEDED`. Check: `gcloud compute instances describe` shows the planned zone, type, subnet, tag, service account and labels, no external address; the serial log shows a login prompt and `GCE Agent Started`.
10. **Cut over** per Google's runbook (`cutoverJobs`), after deleting the test clone: `POST ${S}/migratingVms/<name>/cutoverJobs?cutoverJobId=cutover-1`. It stops the source, syncs once more and creates the server; about 20 minutes for three servers in parallel. Then, from the project directory with the network's state, run `handoff/gcp-adopt-migrated.sh` ([KI-135](known-issues.md#ki-135)). It imports each server and saves `adopt.tfplan`, and stops if anything would be replaced or destroyed. Read the plan: the load balancer is created; the servers get only in-place changes, some of which stop and start them. In the cutover window, `tofu apply adopt.tfplan`. Run for real (ADR 0119): the plan creates the target pool and forwarding rules, and changes each server in place (labels, and the access scope, which stops and starts it, about 1.5 minutes). A plan afterwards shows no changes. The health check marks the servers healthy about a minute later; then the address answers from each web server.
11. **For a trial, clean up:** delete the clone instance, the migrating VMs, the source; `tofu destroy $(cat handoff/exclude.args)`; on AWS the snapshots tagged `m2vm-resource`, the servers, the access key and the IAM user.

---

## MOP-AZ-TF — Azure with Terraform

**Run for real:** yes, 27 Nov 2026, on a Free Trial, twice: Ubuntu and Windows behind the public load balancer (ADR 0099), then private Red Hat and Ubuntu behind the internal load balancer, out through NAT (ADR 0100). On 29 Nov 2026: Windows behind the internal load balancer, and a machine with its own public address (ADR 0106).

1. `az login`; `az account set --subscription <id>`. On a new subscription, register what the output uses (free, creates nothing): `az provider register -n Microsoft.Compute --wait`, and the same for `Microsoft.Network` and `Microsoft.ManagedIdentity`.
2. Check limits: `az vm list-usage --location <location> -o table`. A Free Trial allows 4 vCPUs and no small B-series sizes ([KI-077](known-issues.md#ki-077), [KI-078](known-issues.md#ki-078)).
3. Set `location`, `resource_group_name`, `admin_ssh_public_key` in `terraform.tfvars`. The SSH key must be RSA (`ssh-keygen -t rsa -b 3072`); the provider refuses ed25519 ([KI-105](known-issues.md#ki-105)). Supply the Windows password from the environment, never from a file: `export TF_VAR_admin_password=...`. Export `ARM_SUBSCRIPTION_ID`, and `ARM_SKIP_PROVIDER_REGISTRATION=true` once step 1 is done. Don't reuse a group name you've just deleted ([KI-080](known-issues.md#ki-080)).
4. `terraform init`, `plan -out`, read, `apply`.
5. `terraform plan` again → no changes ([KI-081](known-issues.md#ki-081)).
6. Verify:
   - `az vm list -d -g <group> -o table`: machines behind a load balancer have no public address.
   - Inside a machine, without SSH: `az vm run-command invoke -g <group> -n <vm> --command-id RunShellScript --scripts 'curl -s -o /dev/null -w "%{http_code}" https://www.microsoft.com'` (Windows: `RunPowerShellScript` with `Invoke-WebRequest`). 200 means it reaches the internet.
   - Put a page on each web machine (nginx, or IIS with `Install-WindowsFeature Web-Server`) and request the load balancer's address several times: both machines should answer.
   - Private machines: the address they go out from (`curl -s https://api.ipify.org`) is the NAT's, `az network public-ip show -g <group> -n <project>-nat-ip`.
   - Internal load balancer: run a listener on the app port in each machine (`python3 -m http.server <port>`), then call the balancer's private address from each machine. Each should reach the other; calls that land on the caller fail ([KI-089](known-issues.md#ki-089)). Red Hat needs the port opened in its own firewall ([KI-088](known-issues.md#ki-088)).
   - Windows behind the internal load balancer: IIS on the app port (`New-WebBinding -Port <port>` and a firewall rule) through `RunPowerShellScript`, then call the balancer from a Linux machine.
   - A machine with its own public address (no load balancer in front): its page answers from the internet on 80, SSH (22) does not, and it goes out from its own address.
   - `az vm show -g <group> -n <vm> --query identity.type` → `UserAssigned` on every machine.
7. `terraform destroy`; then `az group exists -n <group>` → `false`. Azure's own `NetworkWatcherRG` stays, at no cost.

## MOP-AZ-BICEP — Azure with Bicep

**Run for real:** yes, 27 Nov 2026, twice: public and internal load balancers, NAT, identities, internet access and data disks proven; redeploying changed nothing (ADR 0099, 0100).

1. Sign in as MOP-AZ-TF step 1.
2. `az bicep build --file main.bicep` and read any warnings.
3. Deploy at subscription scope:
   ```bash
   az deployment sub create --location <location> --template-file main.bicep --parameters @<parameters file>
   ```
   Keep the password in a parameters file outside the repository, readable only by you, rather than on the command line.
4. `az deployment sub what-if` with the same arguments lists Azure's defaults as changes ([KI-086](known-issues.md#ki-086)). The real test is deploying again: the same machines (`az vm list -g <group> --query "[].vmId"`) and nothing broken.
5. Verify as MOP-AZ-TF step 6.
6. Data disks survive their machine (`deleteOption: Detach`). Delete the resource group to remove everything, including them: `az group delete -n <group> --yes`, then `az deployment sub delete -n <deployment>`.

## MOP-AZ-PULUMI — Azure with Pulumi

**Run for real:** yes, 27 Nov 2026, twice: 25 and 28 resources, previews afterwards unchanged; public and internal load balancers, NAT, identities, internet access and data disks proven (ADR 0099, 0100).

1. Sign in as MOP-AZ-TF steps 1 and 2, and export `ARM_SUBSCRIPTION_ID`. Python environment and state as MOP-AWS-PULUMI steps 2 and 3.
2. `pulumi config set azure:location <location>`; `pulumi config set adminSshPublicKey "<key>"`; `pulumi config set --secret adminPassword <password>`.
3. `pulumi preview`, read, `pulumi up`.
4. `pulumi preview --diff` → all unchanged.
5. Verify as MOP-AZ-TF step 6.
6. `pulumi destroy`, `pulumi stack rm`. A stack from before ADR 0099 renames everything on update: destroy it first ([KI-085](known-issues.md#ki-085)).

---

## MOP-AZ-MIGRATE — move servers with Azure Migrate

**Run for real:** yes, up to a test migration, 1 Dec 2026 (ADR 0114). One RHEL 9.7 server running on Google was discovered by the replication appliance, replicated by `azure-replicate.sh` into the planned subnet at the planned size, test-migrated, and put in its planned security group. Networking inside the migrated guest, Windows sources, load balancers and cutover are not proven.

For physical servers, Hyper-V, and VMs in AWS or Google. For VMware VMs, `handoff/azure-migrate-replicate.ps1` (Az.Migrate) is the agentless path; it has not been run for real. Sign in as MOP-AZ-TF step 1.

1. **Prepare each source server** ([KI-131](known-issues.md#ki-131)): an OS and kernel on Microsoft's supported list (exact kernel for Ubuntu; RHEL 9.0–9.8), Azure's Linux agent (`WALinuxAgent`) installed, 64-bit, one boot disk.
2. **Build the network without the machines.**
   - `iactranslate handoff <project>` writes `handoff/exclude.args`: each VM, its network interface, its security-group link and its data disks ([KI-139](known-issues.md#ki-139)).
   - `tofu plan -out=net.tfplan $(cat handoff/exclude.args)`, read it: no VMs or network interfaces. `tofu apply net.tfplan`.
   - `tofu output -json > outputs.json`, then `iactranslate handoff <project> --outputs outputs.json`.
3. **Create the migration project** in the portal: Azure Migrate (shown as Azure Catalyst) → Create project, in its own resource group. Then Migration and modernization → Discover → Azure VM → "Physical or other (AWS, GCP, Xen, etc.)" → the target region of the network → Create resources. Copy the registration key.
4. **Build the replication appliance**: a Windows Server 2022 machine with **8 physical cores** (16 vCPUs on Google `e2`), 16 GB and at least 600 GB free on one drive ([KI-125](known-issues.md#ki-125)), reachable from every source on 443 and 9443.
   - Download `https://aka.ms/V2ARcmApplianceCreationPowershellZip` (3.8 GB, Microsoft-signed), unzip, run `DRInstaller.ps1` as administrator. When it stops at the URL Rewrite module, restart and run it again ([KI-126](known-issues.md#ki-126)).
   - Open `https://localhost:44368` on the appliance. Connectivity: the address the sources reach. Friendly name: 14 characters at most ([KI-128](known-issues.md#ki-128)).
5. **Register the appliance** ([KI-127](known-issues.md#ki-127)): turn Entra ID security defaults off, click Login, and enter the code at `https://login.microsoftonline.com/<directory domain>/oauth2/deviceauth`. Wait for the tick, then turn security defaults back on. Retry the process server registration if it fails with `FailedToStopServices`.
6. **Add the servers** ([KI-129](known-issues.md#ki-129)): tick "I do not have vCenter Server…", add a **Linux** credential (`root`) or a Windows administrator, then each server by IP. Each must show **Validated**. Continue until "Completed appliance configuration successfully"; Azure then lists the appliance's `InMageRcm` fabric and the servers within about 30 minutes.
7. **Replicate:** `handoff/azure-replicate.sh <migrate-rg> <vault> <credential name> --dry-run`, read the bodies, then without `--dry-run`. It gives the vault a managed identity on the cache account and waits 5 minutes the first time ([KI-130](known-issues.md#ki-130)). Watch the replicated item until `Protected` (the Mobility agent is pushed, then the first copy runs).
8. **Test migrate:** Azure Migrate → Replications → Test migration, or `POST …/replicationProtectedItems/<vm>/testFailover` with `networkType: VmNetworkAsInput` and the planned network. Then `azure-replicate.sh … --attach-nsg` ([KI-132](known-issues.md#ki-132)). Check the test VM: planned size, subnet, security group, and that it boots (serial log; run-command needs the Azure agent).
9. **Clean up the test**, then migrate for real per Microsoft's runbook, and run `--attach-nsg` again. It also puts each load-balanced server in its planned pool ([KI-133](known-issues.md#ki-133); not run for real, ADR 0118). Check: `az network lb address-pool show` lists the servers, and the load balancer's address answers.
10. **For a trial, clean up**, in this order, or Azure refuses: test failover clean-up; `POST …/replicationProtectedItems/<vm>/remove`; delete the container mappings; `POST …/replicationFabrics/<fabric>/remove`; then delete the migration resource group and `tofu destroy $(cat handoff/exclude.args)`.

---

## MOP-OCI-TF — Oracle Cloud with Terraform

**Run for real:** yes, twice in us-ashburn-1 on 28 Nov 2026, on a Free Tier trial: 31 resources (ADR 0103), then 49 with an internal load balancer, data disks, two availability domains and a switch to the `for_each` layout (ADR 0104); on 29 Nov 2026, 35 with state in Object Storage and HTTPS through the load balancer (ADR 0105).

1. **API key.** Console → My profile → API keys → Add API key → Generate API key pair. Save the private key as `~/.oci/oci_api_key.pem` (`chmod 600`), paste the configuration file preview into `~/.oci/config` and point its `key_file` at the key. Install the CLI (`pip install oci-cli`) and check: `oci iam region-subscription list`.
2. **A compartment for it,** so it can be shown empty afterwards: `oci iam compartment create --compartment-id <tenancy> --name <name> --description ...`.
3. **Set** `tenancy_ocid`, `user_ocid`, `fingerprint`, `private_key_path` (from `~/.oci/config`), `compartment_id`, `region` and `admin_ssh_public_key` in a `*.auto.tfvars` file kept out of git.
   **Remote state:** make a Customer Secret Key (My profile → Customer secret keys) and save it as a profile in `~/.aws/credentials`; the access key is the 40-character value, not the key's OCID. Create a versioned bucket in the tenancy's S3 compartment, the root by default ([KI-103](known-issues.md#ki-103)). Generate with `--state-backend auto --state-config bucket=<bucket>,key=<name>.tfstate,namespace=$(oci os ns get --query data --raw-output)` and run every command with `AWS_PROFILE=<profile>`. Locking works: a second plan during an apply is refused ([KI-102](known-issues.md#ki-102)).
4. **Check your limits.** Every machine is VM.Standard.E5.Flex, sized in OCPUs of two vCPUs (ADR 0088, 0103): `oci limits value list --service-name compute --compartment-id <tenancy> --all`, look at `standard-e5-core-count` per availability domain. A new tenancy's E4 limit is 0 ([KI-096](known-issues.md#ki-096)). One NAT gateway per tenancy on a trial.
5. **`init`, `plan -out`, read, `apply`.** About 6 minutes; Windows takes longest. Plan again: "No changes".
6. **Open your ports on the machines.** Oracle's Ubuntu and Oracle Linux images let in only SSH ([KI-100](known-issues.md#ki-100)). Every machine is private; machines behind the public load balancer go out through NAT ([KI-097](known-issues.md#ki-097)). Windows passwords: `oci compute instance get-windows-initial-credentials`.
7. **Check:** the load balancer's address serves each web machine; `oci lb backend-set-health get` is OK. Port 443 is passed through as TCP: the machines terminate HTTPS with their own certificates. Its health check runs every 30 seconds and needs 3 failures, so a stopped machine leaves it after 1½ to 2½ minutes.
8. Boot volumes are at least 50 GB, or the image's own size if larger (ADR 0089); data volumes at least 50 GB ([KI-101](known-issues.md#ki-101)). Red Hat machines get Oracle Linux, SUSE ones Oracle Linux 9 (ADR 0093). Machines alternate between availability domains, wrapping in a region with fewer; each data volume is made in its machine's. A machine keeps the domain it was made in (ADR 0104).
   To switch to the `for_each` layout, generate it with `--renderer terraform-foreach` into a new folder, copy the state in, and plan: its `migrate-from-classic.tf` moves every machine, volume and attachment, with nothing to add, change or destroy.
9. **`destroy`, then prove it's empty:** list instances, boot volumes (per availability domain), block volumes, networks, load balancers and public addresses in the compartment, delete any console captures you made, then delete the compartment. With remote state, delete the bucket's object versions (`oci os object bulk-delete-versions`), the bucket, and the Customer Secret Key if it was for the test. `oci search resource structured-search` lags behind by some minutes.

## MOP-DO-TF — DigitalOcean with Terraform

**Run for real:** yes, 13 resources in nyc1 on 29 Nov 2026, on a new account (ADR 0107).

1. **Token.** API → Generate New Token, with an expiry. Supply it from the environment only: `export TF_VAR_do_token=...`. Nothing in `terraform.tfvars` may set it: a value there wins over the environment ([KI-106](known-issues.md#ki-106)).
2. **SSH key.** Upload yours (Settings → Security → SSH Keys) and set `ssh_key_fingerprints` in a `*.auto.tfvars` file. No firewall opens SSH; use the Droplet console.
3. **Pick the region with the sizes in mind.** Dedicated-CPU sizes (`c-`, `g-`, `m-`) are sold in blr1, lon1, nyc1, sfo2 and sfo3, not in nyc3, the default; there a database or cache goes on a shared CPU and its reason says so ([KI-107](known-issues.md#ki-107)). A new account was offered nothing over 8 vCPU / 32 GiB ([KI-110](known-issues.md#ki-110)): `curl -H "Authorization: Bearer $TF_VAR_do_token" https://api.digitalocean.com/v2/sizes`.
4. DigitalOcean has no Windows images. Windows machines in the plan are marked "OS FAMILY CHANGED" and will not run as they are (ADR 0023). Red Hat becomes Rocky Linux 9.
5. **`init`, `plan -out`, read, `apply`.** About 2 minutes. Plan again: "No changes".
6. **Check:** every Droplet has a public address, so check each one from outside: only SSH-less web ports on web Droplets, and those only through the load balancer ([KI-108](known-issues.md#ki-108)); app and database Droplets closed. The load balancer sends traffic once a Droplet has passed 5 health checks 10 seconds apart. There is no run-command: put test scripts in `user_data`.
7. **`destroy`, then prove it's empty:** list droplets, load balancers, firewalls, volumes, tags and keys through the API. If the VPC was the region's first, DigitalOcean made it the default and refuses to delete it (`403 Can not delete default VPCs`, [KI-109](known-issues.md#ki-109)); it costs nothing.

## MOP-NTNX-TF — Nutanix AHV with Terraform

**Run for real:** no.

1. Set `prism_central_endpoint`, `cluster_name`, `nutanix_username`; supply the password from the environment: `export TF_VAR_nutanix_password=...`. Leave `nutanix_insecure = false` unless Prism uses a self-signed certificate you accept.
2. Images are your own: upload them to Prism first and match the names in `compute.tf`. Their size isn't checked against the boot disk.
3. `terraform init`, `plan -out`, read, `apply`; `terraform destroy`.

## MOP-PVE-TF — Proxmox VE with Terraform

**Run for real:** yes, on Proxmox VE 8.4 (bpg/proxmox 0.124), 29 Nov 2026: three VMs cloned from a template, with firewall groups (ADR 0112).

1. Create an API token (Datacenter → Permissions → API Tokens) and supply it from the environment: `export TF_VAR_proxmox_api_token='user@realm!id=secret'`.
2. Set `proxmox_endpoint`, `node_name` (the node's hostname), `datastore_id` and `bridge` in `terraform.tfvars`. The bridge must be VLAN-aware, with a gateway on each planned VLAN (`vlan_id_*` variables).
3. **A template per OS** (`template_*` variables, VM ids), with cloud-init and the QEMU guest agent: the apply waits for the agent, about 8 minutes a VM on nested hardware.
4. Proxmox is the one target with static addresses: check the plan's addresses are free on your VLAN. With no DNS in the plan, cloud-init gives the VMs the host's DNS servers.
5. `terraform init`, `plan -out`, read, `apply`. Plan again: "No changes".
6. **The firewall is turned on** for each VM (input DROP, only its group's ports in) and for the datacenter (input ACCEPT, so the hosts' own access is unchanged; `manage_datacenter_firewall = false` if it is managed elsewhere) ([KI-117](known-issues.md#ki-117)). Check from the host: an allowed port answers, SSH and ping do not.
7. `terraform destroy`. It leaves the datacenter firewall on, by design.

## MOP-K8S — Kubernetes with KubeVirt

**Run for real:** yes, on k3s 1.37 with KubeVirt v1.10.0 and CDI v1.66.1, 29 Nov 2026: three VMs, two services, two network policies (ADR 0112).

1. The cluster needs KubeVirt and CDI installed (`kubectl apply --server-side`: KubeVirt's resource definition is too large for a client-side apply) and a storage class for the disks.
2. `kubectl apply --dry-run=server -f .` and read it.
3. `kubectl apply -f .`; `kubectl get vm,vmi,dv -A`: every VM `Running`, every DataVolume `Succeeded`. The root disks are blank: import the migrated disk images into them (CDI), the cluster does not create an OS.
4. `kubectl delete -f .`; check the persistent volume claims are gone if you don't want the data.
