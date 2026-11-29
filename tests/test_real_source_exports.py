"""What six public, real-format inventory files showed (ADR 0108).

Author: Sai Kolanupaka

The files are not in the repository: Azure Migrate import files (a Microsoft
training lab, a migration lab), Google Migration Center `vmInfo` files (two labs),
an AWS Application Discovery Service import template and an Azure VM-and-disk
report. Each test writes the smallest file that reproduces what one of them did.
"""
from __future__ import annotations

import pytest

from iactranslate.assessment.analyzer import assess
from iactranslate.normalize import normalize
from iactranslate.parsers import parse
from iactranslate.sources import detect_source
from iactranslate.sources.cloud import size_from_name
from iactranslate.sources.generic import words
from iactranslate.targets import get_target


def _read(tmp_path, text, name="export.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path), normalize(parse(str(path)))


AZURE_MIGRATE = (
    "﻿*Server name,IP addresses,*Cores,*Memory (In MB),*OS name,OS version,CPU utilization percentage,"
    "Memory utilization percentage,Network In throughput,Number of disks,Storage in use (In GB),"
    "Disk 1 size (In GB),Disk 1 read throughput (MB per second),Disk 2 size (In GB),"
    "Disk 2 read throughput (MB per second)\n"
    "VM002.corp.contoso.com,192.168.1.102,4,4096,Microsoft Windows Server 2016 (64-bit),10.0.14393,38,55,40,2,"
    "120,128,190,128,180\n"
)


def test_azure_migrate_memory_in_mb_disks_and_use_are_read_as_written(tmp_path):
    # Was: 4096 GiB of memory, one disk of 120 (storage in use), no second disk.
    path, vms = _read(tmp_path, AZURE_MIGRATE)
    assert detect_source(path).name == "generic"
    (vm,) = vms
    assert (vm.vm_name, vm.cpu, vm.memory_gib, vm.disks_gib) == ("VM002.corp.contoso.com", 4, 4.0, [128.0, 128.0])
    assert vm.os.startswith("Microsoft Windows Server 2016")
    assert (vm.cpu_util_pct, vm.mem_util_pct) == (38.0, 55.0)


GOOGLE_MIGRATION_CENTER = (
    "MachineId,MachineName,PrimaryIPAddress(optional),TotalDiskAllocatedGiB,TotalDiskUsedGiB,"
    "AllocatedProcessorCoreCount,MemoryGiB,HostingLocation(optional),OsType(optional),OsName,OsVersion(optional)\n"
    "vm-301,lab64-db-1,10.20.3.31,2000,1400,16,128,,Linux/UNIX,Red Hat Enterprise Linux,8.8\n"
)


def test_google_migration_center_cores_os_and_disk(tmp_path):
    # Was: 1 vCPU (the core count unread) and no OS (HostingLocation read as it).
    path, vms = _read(tmp_path, GOOGLE_MIGRATION_CENTER)
    assert detect_source(path).name == "generic"  # was vmware, 0 workloads
    (vm,) = vms
    assert (vm.vm_name, vm.cpu, vm.memory_gib, vm.disks_gib) == ("lab64-db-1", 16, 128.0, [2000.0])
    assert vm.os == "Red Hat Enterprise Linux 8.8"


def test_mib_written_in_a_gib_column_is_called_out(tmp_path):
    # A real lab file: 4 cores and "32768" in MemoryGiB.
    _, vms = _read(tmp_path, GOOGLE_MIGRATION_CENTER.replace(",16,128,", ",4,32768,"))
    found = {f.id: f for f in assess(vms).findings}["memory-unit-suspect"]
    assert found.severity.value == "high" and found.affected == ["lab64-db-1"]
    assert "--map memory_mib=" in found.recommendation


AWS_DISCOVERY = (
    "ExternalId,SMBiosId,IPAddress,HostName,CPU.NumberOfProcessors,CPU.NumberOfCores,CPU.NumberOfLogicalCores,"
    "OS.Name,OS.Version,VMware.VMName,RAM.TotalSizeInMB,RAM.UsedSizeInMB.Avg,RAM.UsedSizeInMB.Max,"
    "CPU.UsagePct.Avg,CPU.UsagePct.Max,DiskReadsPerSecondInKB.Avg\n"
    "SampleInventoryId1,00000000-0000-0000-0000-0ii97a7b8a0a,169.254.37.79,sample.hostname.com,4,8,16,"
    "Microsoft Windows Server 2012,6.2.9200,SampleVMName,12000,2000,6000,67.22,98.34,175.5772253\n"
)


def test_aws_discovery_logical_cores_memory_in_mb_peak_use_and_no_invented_disk(tmp_path):
    # Was: OS from SMBiosId, 12000 GiB, a disk from DiskReadsPerSecondInKB, no use.
    _, vms = _read(tmp_path, AWS_DISCOVERY)
    (vm,) = vms
    assert (vm.vm_name, vm.cpu, round(vm.memory_gib, 2)) == ("sample.hostname.com", 16, 11.72)
    assert vm.os.startswith("Microsoft Windows Server 2012") and vm.disks_gib == []
    assert vm.cpu_util_pct == 98.34 and vm.mem_util_pct == 50.0  # the peaks, 6000 of 12000 MB


AZURE_REPORT = (
    "Name,attachedToVM,VMSize,OSOrDataDisk,LUNNumber,OsType,diskType,ResourceGroupName,diskSize,Location,ResourceType\n"
    "Accounts102,Accounts102,Standard_B2ms,,,Windows,,RG101,,eastus,Microsoft.Compute/virtualMachines\n"
    "Accounts102_OsDisk_1,Accounts102,Standard_B2ms,OS Disk,,Windows,Standard_LRS,RG101,127,eastus,"
    "Microsoft.Compute/disks\n"
    "Accounts102_Data01,Accounts102,Standard_B2ms,Data Disk,0,Windows,Premium_LRS,RG101,4,eastus,"
    "Microsoft.Compute/disks\n"
    "Mystery01,Mystery01,Standard_X9,,,Linux,,RG101,,eastus,Microsoft.Compute/virtualMachines\n"
)


def test_disk_rows_are_disks_and_an_unread_size_is_left_out_not_invented(tmp_path):
    # Was: every disk row a machine, and an unknown size 1 vCPU / 1 GiB.
    path, vms = _read(tmp_path, AZURE_REPORT)
    assert detect_source(path).name == "cloud"
    (vm,) = vms
    assert (vm.vm_name, vm.cpu, vm.memory_gib, vm.disks_gib, vm.os) == ("Accounts102", 2, 8.0, [127.0, 4.0], "Windows")
    assert vms.excluded == {"unknown size": ["Mystery01"]}
    found = {f.id: f for f in assess(vms).findings}["excluded-unknown-size"]
    assert found.title == "Left out of the estate: 1 machine of unknown size"


@pytest.mark.parametrize("size,want", [
    ("Standard_D2as_v4", (2, 8.0)), ("Standard_D2s_v3", (2, 8.0)), ("Standard_D2_v2", (2, 7.0)),
    ("Standard_B2ms", (2, 8.0)), ("Standard_E16ds_v5", (16, 128.0)), ("Standard_F4s_v2", (4, 8.0)),
    ("m5.large", (2, 8.0)), ("c6i.2xlarge", (8, 16.0)), ("r5.4xlarge", (16, 128.0)),
    ("Standard_X9", None), ("m5.metal", None)])
def test_a_size_name_says_its_size(size, want):
    assert size_from_name(size) == want


@pytest.mark.parametrize("header,want", [
    ("*Memory (In MB)", ("memory", "in", "mb")), ("MemoryGiB", ("memory", "gib")),
    ("AllocatedProcessorCoreCount", ("allocated", "processor", "core", "count")),
    ("SMBiosId", ("sm", "bios", "id")), ("HostingLocation(optional)", ("hosting", "location")),
    ("RAM.UsedSizeInMB.Max", ("ram", "used", "size", "in", "mb", "max"))])
def test_headers_are_read_as_words(header, want):
    assert words(header) == want


@pytest.mark.parametrize("target,image", [
    ("aws", "rocky-9"), ("azure", "centos-7"), ("gcp", "centos-7"), ("oci", "oracle-linux-9")])
def test_oracle_linux_gets_a_red_hat_compatible_image(target, image):  # was Ubuntu or Amazon Linux
    assert get_target(target).image_key("Oracle Linux 7 7.2") == image


def test_oracle_linux_is_not_oracle_database(tmp_path):
    _, vms = _read(tmp_path, AZURE_MIGRATE.replace("Microsoft Windows Server 2016 (64-bit),10.0.14393",
                                                   "Oracle Linux 7,7.2"))
    assert not [f for f in assess(vms).findings if f.id.startswith("db-licensing")]


@pytest.mark.parametrize("hostile,banned", [
    ("[Verify your account](https://phish.example/login)", ("[", "]", "://")),
    ('=HYPERLINK("https://phish.example","Click")', ("=HYPERLINK", "://")),
    ("+cmd|' /C calc'!A0", ("+cmd", "|")), ("@SUM(1+1)", ("@",))])
def test_names_cannot_become_links_formulas_or_table_breaks(hostile, banned):
    from iactranslate.normalize import sanitize_identifier
    clean = sanitize_identifier(hostile)
    assert not any(b in clean for b in banned) and sanitize_identifier(clean) == clean


# --- a hostile spreadsheet is refused before it is opened (ADR 0108) ---------------------

import zipfile  # noqa: E402

import openpyxl  # noqa: E402

from iactranslate.sources import resolve_source  # noqa: E402
from iactranslate.sources.base import UnsafeSpreadsheet  # noqa: E402


def _workbook(path):
    wb = openpyxl.Workbook()
    wb.active.append(["VM", "CPUs", "Memory"])
    wb.active.append(["app01", 2, 4096])
    wb.save(path)
    return path


def test_a_zip_bomb_is_refused_before_it_is_read(tmp_path):
    ok = _workbook(tmp_path / "ok.xlsx")
    bomb = tmp_path / "bomb.xlsx"
    with zipfile.ZipFile(ok) as src, zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        for part in src.infolist():
            data = src.read(part.filename)
            if part.filename.endswith("sheet1.xml"):  # 20 MB of spaces: compresses ~1,000 times
                data = data.replace(b"</sheetData>", b"<!--" + b" " * 20_000_000 + b"--></sheetData>")
            z.writestr(part, data)
    with pytest.raises(UnsafeSpreadsheet, match="zip bomb"):
        resolve_source(str(bomb))
    assert resolve_source(str(ok)) is not None


def test_a_file_that_only_claims_to_be_a_spreadsheet_is_refused(tmp_path):
    fake = tmp_path / "fake.xlsx"
    fake.write_bytes(b"MZ\x90\x00 not a spreadsheet")
    with pytest.raises(UnsafeSpreadsheet, match="not a zip"):
        resolve_source(str(fake))
