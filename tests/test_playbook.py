"""Migration playbooks (ADR 0121): the whole move after one sign-in, against fake cloud tools.

Author: Sai Kolanupaka
"""
import json
import os
import subprocess
import sys

import pytest

from iactranslate.cli import main
from iactranslate.playbook import build_playbook
from test_handoff import _outputs, _project

SECRET = "SECRETX-never-on-a-command-line"


@pytest.mark.parametrize("target", ["aws", "azure", "gcp"])
def test_each_cloud_gets_a_playbook_that_parses(tmp_path, target):
    project = _project(tmp_path, target)
    assert main(["handoff", str(project)]) == 0
    book = project / "handoff" / "playbook.sh"
    assert os.access(book, os.X_OK)
    assert subprocess.run(["bash", "-n", str(book)]).returncode == 0
    text = book.read_text()
    graph = json.loads((project / "graph.json").read_text())
    for n in graph["nodes"]:
        if n["kind"] == "instance":
            assert f"'{n['name']}|" in text
    listed = subprocess.run([str(book), "--list"], capture_output=True, text=True, check=True).stdout
    assert "preflight" in listed and "cutover" in listed and "done" not in listed


def test_a_cloud_without_a_mover_has_no_playbook(tmp_path):
    from iactranslate.handoff import HandoffError
    project = _project(tmp_path, "oci")
    with pytest.raises(HandoffError):
        build_playbook(project)


FAKES = {
    "tofu": r'''echo "tofu $*" >> "$LOG/argv"
case "$1" in output) cat "$OUTPUTS" ;; show) echo "Plan: 13 to add" ;; esac''',
    "iactranslate": r'''echo "iactranslate $*" >> "$LOG/argv"
exec "$PY" -c 'import sys; from iactranslate.cli import main; sys.exit(main(sys.argv[1:]))' "$@"''',
    "gcloud": r'''echo "gcloud $*" >> "$LOG/argv"
case "$*" in "auth print-access-token") echo tok ;; *"projects describe"*) echo 123 ;; esac''',
    "aws": r'''echo "aws $*" >> "$LOG/argv"
case "$*" in
  *"sts get-caller-identity"*Account*) echo 111122223333 ;;
  *"sts get-caller-identity"*) echo arn:aws:iam::111122223333:user/me ;;
  *describe-instances*) s="$*"; n="${s#*Values=}"; echo "i-${n%% *}" ;;
  *"iam get-user"*) exit 1 ;;
  *list-access-keys*) echo 0 ;;
  *create-access-key*) echo '{"AccessKey":{"AccessKeyId":"AKIATEST","SecretAccessKey":"'"$SECRET"'"}}' ;;
esac''',
    "curl": r'''echo "curl $*" >> "$LOG/argv"
m=GET; u=""; body=no
while [ $# -gt 0 ]; do
  case "$1" in -X) m=$2; shift ;; --data-binary) body=yes; shift ;; http*) u=$1 ;; esac; shift
done
[ "$body" = yes ] && { cat >> "$LOG/bodies"; echo >> "$LOG/bodies"; } || cat > /dev/null
case "$m $u" in
  "POST "*"/sources?sourceId="*) touch "$LOG/source"; echo '{"name":"op"}' ;;
  "GET "*":fetchInventory"*) python3 -c 'import json,sys; print(json.dumps({"awsVms": {"details": [
      {"vmId": "i-" + n, "displayName": n} for n in sys.argv[1:]]}}))' $NAMES ;;
  "POST "*"migratingVms?migratingVmId="*) touch "$LOG/mvm-${u##*=}"; echo '{}' ;;
  "GET "*"/migratingVms/"*) s="${u##*/}"
    [ -f "$LOG/mvm-$s" ] && echo '{"state":"ACTIVE","lastSync":{"lastSyncTime":"t"}}' || echo '{}' ;;
  "GET "*"/sources/"*)
    [ -f "$LOG/source" ] && echo '{"aws":{"state":"ACTIVE"}}' || echo '{"error":{"status":"NOT_FOUND"}}' ;;
  *) echo '{}' ;;
esac''',
}


def _fake_env(tmp_path, project, names):
    bin_dir, log = tmp_path / "bin", tmp_path / "log"
    bin_dir.mkdir()
    log.mkdir()
    for name, body in FAKES.items():
        f = bin_dir / name
        f.write_text("#!/usr/bin/env bash\n" + body + "\n")
        f.chmod(0o755)
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}", LOG=str(log), PY=sys.executable,
               OUTPUTS=str(_outputs(tmp_path, project)), SECRET=SECRET, NAMES=" ".join(names), IAM_WAIT="0")
    return env, log


def test_google_playbook_runs_from_network_to_replication_with_one_sign_in(tmp_path):
    project = _project(tmp_path, "gcp")
    (project / "terraform.tfvars").write_text('gcp_project = "p"\n')
    assert main(["handoff", str(project)]) == 0
    graph = json.loads((project / "graph.json").read_text())
    names = [n["name"] for n in graph["nodes"] if n["kind"] == "instance"]
    env, log = _fake_env(tmp_path, project, names)
    book = project / "handoff" / "playbook.sh"
    run = subprocess.run([str(book), "--yes", "--aws-region", "us-east-2",
                          "preflight", "network", "prepare", "source", "replicate"],
                         env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert run.returncode == 0, run.stdout + run.stderr

    argv = (log / "argv").read_text()
    bodies = (log / "bodies").read_text()
    # The key goes from AWS's answer to Google's API through a pipe, never on a command line.
    assert SECRET not in argv
    assert SECRET in bodies
    assert "iactranslate handoff . --outputs outputs.json" in argv
    assert "services enable vmmigration.googleapis.com" in argv
    for n in names:
        assert f"create-tags --resources i-{n} --tags Key=m2vm-migrate,Value=acme" in argv
    posted = [json.loads(b) for b in bodies.splitlines() if b.startswith("{") and "sourceVmId" in b]
    assert sorted(b["sourceVmId"] for b in posted) == sorted(f"i-{n}" for n in names)
    assert all(b["computeEngineTargetDefaults"]["vmName"] for b in posted)
    assert argv.count(":startMigration") == len(names)

    # Finished phases are skipped next time, and settings are remembered.
    state = (project / "handoff" / ".playbook-done").read_text()
    assert "opt:aws-region=us-east-2" in state
    listed = subprocess.run([str(book), "--list"], env=env, capture_output=True, text=True).stdout
    assert "done  replicate" in listed and "done  cutover" not in listed
    again = subprocess.run([str(book), "--yes", "preflight", "source"], env=env, capture_output=True, text=True)
    assert again.returncode == 0 and "skipped" in again.stdout


def test_changes_wait_for_a_yes(tmp_path):
    project = _project(tmp_path, "gcp")
    (project / "terraform.tfvars").write_text('gcp_project = "p"\n')
    assert main(["handoff", str(project)]) == 0
    env, log = _fake_env(tmp_path, project, [])
    run = subprocess.run([str(project / "handoff" / "playbook.sh"), "network"], env=env,
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert run.returncode != 0 and "Needs a yes" in run.stderr
    assert "tofu apply" not in (log / "argv").read_text()


AWS_FAKE = r'''echo "aws $*" >> "$LOG/argv"
s="$*"
case "$s" in
  *"configure export-credentials"*) echo "export AWS_ACCESS_KEY_ID=AKIAFAKE" ;;
  *"sts get-caller-identity"*Account*) echo 111122223333 ;;
  *"sts get-caller-identity"*) echo arn:aws:iam::111122223333:user/me ;;
  *"freetier"*) echo PAID ;;
  *"mgn initialize-service"*) ;;
  *"mgn list-waves --filters"*) "$PY" -c 'import csv,json; print(json.dumps({"items": [{"waveID": "wave-1",
      "name": next(csv.DictReader(open("handoff/mgn-import.csv")))["mgn:wave:name"]}]}))' ;;
  *"mgn list-applications"*) "$PY" -c 'import csv,json; print(json.dumps({"items": [{"applicationID": "app-1",
      "name": next(csv.DictReader(open("handoff/mgn-import.csv")))["mgn:app:name"]}]}))' ;;
  *"mgn list-waves"*|*"describe-replication-configuration-templates"*)
    [ -f "$LOG/template" ] || { echo "UninitializedAccountException" >&2; exit 254; }
    "$PY" -c 'import json,sys; print(json.dumps({"items": [{"replicationConfigurationTemplateID": "rct-1",
      "stagingAreaSubnetId": sorted(json.load(open(sys.argv[1]))["subnet_ids"]["value"].values())[0]}]}))' "$OUTPUTS" ;;
  *"create-replication-configuration-template"*) touch "$LOG/template" ;;
  *"iam create-role"*) n="${s#*--role-name }"; touch "$LOG/role-${n%% *}" ;;
  *"iam get-role"*) n="${s#*--role-name }"; [ -f "$LOG/role-${n%% *}" ] || exit 254 ;;
  *"list-attached-role-policies"*) echo arn:aws:iam::aws:policy/X ;;
  *"list-instance-profiles-for-role"*) ;;
  *"s3api create-bucket"*) touch "$LOG/bucket" ;;
  *"head-bucket"*) [ -f "$LOG/bucket" ] || exit 254 ;;
  *"iam get-instance-profile"*"length("*) echo 0 ;;
  *"iam get-instance-profile"*) exit 254 ;;
  *"start-import"*"--query importTask.importID"*) echo import-1 ;;
  *"start-import"*) echo None ;;
  *"list-imports"*import-1*) echo SUCCEEDED ;;
  *"list-imports"*) echo None ;;
  *"describe-source-servers"*) "$PY" -c 'import json,sys; print(json.dumps({"items": [
      {"sourceServerID": "s-" + n, "userProvidedID": n} for n in sys.argv[1:]]}))' $NAMES ;;
  *"describe-launch-templates"*) echo lt-1 ;;
  *"describe-instances"*"Name=vpc-id"*) echo i-repl ;;
  *"describe-instances"*BlockDeviceMappings*) echo "vol-boot vol-stage" ;;
  *"describe-instances"*) ;;
  *"describe-snapshots"*vol-stage*) echo snap-1 ;;
  *"describe-security-groups"*) echo sg-mgn ;;
esac'''
TOFU_FAKE = r'''echo "tofu $* key=${AWS_ACCESS_KEY_ID:-none}" >> "$LOG/argv"
case "$1" in output) cat "$OUTPUTS" ;; show) echo "Plan: 13 to add" ;; esac'''


def test_aws_playbook_sets_up_mgn_and_imports_with_one_sign_in(tmp_path):
    project = _project(tmp_path, "aws")
    assert main(["handoff", str(project)]) == 0
    graph = json.loads((project / "graph.json").read_text())
    names = [n["name"] for n in graph["nodes"] if n["kind"] == "instance"]
    env, log = _fake_env(tmp_path, project, names)
    for name, body in (("aws", AWS_FAKE), ("tofu", TOFU_FAKE)):
        (tmp_path / "bin" / name).write_text("#!/usr/bin/env bash\n" + body + "\n")
    hosts = tmp_path / "hosts"
    hosts.write_text("".join(f"{n} 192.0.2.1 ubuntu\n" for n in names))
    run = subprocess.run([str(project / "handoff" / "playbook.sh"), "--yes", "--hosts", str(hosts),
                          "preflight", "network", "mgn-setup", "import"],
                         env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    argv = (log / "argv").read_text()
    # OpenTofu gets keys from the CLI sign-in in its environment, whatever kind of sign-in it is.
    assert all("key=AKIAFAKE" in line for line in argv.splitlines() if line.startswith("tofu "))
    # MGN's service roles are made when it isn't initialized (KI-121), and the template comes before
    # waiting for MGN to answer.
    for role in ("ReplicationServerRole", "ConversionServerRole", "LaunchInstanceWithSsmRole",
                 "LaunchInstanceWithDrsRole", "MGHRole", "AgentRole"):
        assert f"create-role --path /service-role/ --role-name AWSApplicationMigration{role}" in argv
    assert "create-replication-configuration-template" in argv
    # The import is followed by its own ID.
    assert "list-imports --filters {\"importIDs\":[\"import-1\"]}" in argv


def test_aws_cleanup_trial_removes_what_mgn_made_before_the_network(tmp_path):
    # KI-141: a trial stopped before finalize left MGN's servers, disks and group in the network.
    project = _project(tmp_path, "aws")
    assert main(["handoff", str(project)]) == 0
    graph = json.loads((project / "graph.json").read_text())
    names = [n["name"] for n in graph["nodes"] if n["kind"] == "instance"]
    env, log = _fake_env(tmp_path, project, names)
    for name, body in (("aws", AWS_FAKE), ("tofu", TOFU_FAKE)):
        (tmp_path / "bin" / name).write_text("#!/usr/bin/env bash\n" + body + "\n")
    book = str(project / "handoff" / "playbook.sh")
    for phases in (["--source", "manual", "preflight", "network", "mgn-setup", "import"], ["cleanup-trial"]):
        run = subprocess.run([book, "--yes", *phases], env=env, capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, timeout=120)
        assert run.returncode == 0, run.stdout + run.stderr
    argv = (log / "argv").read_text()
    for n in names:
        assert f"delete-source-server --source-server-id s-{n}" in argv
    for call in ("delete-application --application-id app-1", "delete-wave --wave-id wave-1",
                 "delete-replication-configuration-template --replication-configuration-template-id rct-1",
                 "delete-launch-template --launch-template-id lt-1", "terminate-instances --instance-ids i-repl",
                 "delete-snapshot --snapshot-id snap-1", "delete-volume --volume-id vol-stage",
                 "delete-security-group --group-id sg-mgn", "s3 rb s3://"):
        assert call in argv, call
    # MGN's service roles go only because this playbook made them.
    assert argv.count("iam delete-role --role-name AWSApplicationMigration") == 6
    assert argv.index("delete-security-group") < argv.index("tofu destroy")
