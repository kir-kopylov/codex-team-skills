import json
import shutil
import subprocess

import pytest

from conftest import ROOT


SCRIPTS = ROOT / "plugins/team-skills/skills/ustanovka-oboev-na-kompyutere/scripts"
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")


@pytest.fixture(scope="module")
def scenarios():
    if not POWERSHELL:
        pytest.skip("Для моделирования интерфейса Windows нужен PowerShell")
    command = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -Path './DesktopWallpaper.cs'
. './Wallpaper.ps1'
class DesktopStub {
    [string] $Scenario
    [int] $Round
    [int] $PathWrites
    [int] $PositionWrites
    [string] $WrittenMonitor
    [string[]] MonitorIds() { return @('left', 'right') }
    [string] GetPath([string] $id) {
        if ($this.Scenario -in @('already', 'mode_only')) { return 'forest.png' }
        if ($this.Round -eq 0) { return 'old.png' }
        if ($this.Scenario -eq 'lag' -and $this.Round -eq 1) { return 'old.png' }
        if ($this.Scenario -eq 'wrong_monitor' -and $id -eq 'right') { return 'other.png' }
        if ($this.Scenario -eq 'read_error' -and $id -eq 'right') { throw 'read failed' }
        return 'forest.png'
    }
    [string] GetPosition() {
        $readIndex = $this.Round
        $this.Round++
        if ($this.Scenario -in @('already', 'single_same_mode')) { return 'DWPOS_FIT' }
        if ($readIndex -eq 0 -or $this.Scenario -eq 'mode_stuck') { return 'DWPOS_STRETCH' }
        if ($this.Scenario -eq 'lag' -and $readIndex -lt 3) { return 'DWPOS_STRETCH' }
        return 'DWPOS_FIT'
    }
    [void] SetCommonPath([string] $path) {
        if ($path -ne 'forest.png') { throw 'unexpected wallpaper' }
        $this.PathWrites++
        if ($this.Scenario -eq 'write_error') { throw 'primary write error' }
    }
    [void] SetPath([string] $id, [string] $path) {
        if ($path -ne 'forest.png') { throw 'unexpected wallpaper' }
        $this.WrittenMonitor = $id
        $this.PathWrites++
    }
    [void] SetPosition([string] $position) {
        if ($position -ne 'DWPOS_FIT') { throw 'unexpected position' }
        $this.PositionWrites++
    }
}
$fit = [TeamWallpaper.Position]::DWPOS_FIT
if ([int]$fit -ne 3) { throw 'wrong Windows position' }
$names = @('lag', 'mode_stuck', 'wrong_monitor', 'already', 'mode_only', 'read_error', 'write_error',
           'single_allowed', 'single_conflict', 'single_same_mode')
$cases = foreach ($name in $names) {
    $desktop = [DesktopStub]::new()
    $desktop.Scenario = $name
    $result = $null
    $errorText = $null
    $arguments = @{Desktop=$desktop; Path='forest.png'; Position=$fit}
    if ($name -like 'single_*') { $arguments.MonitorId = 'right' }
    if ($name -eq 'single_allowed') { $arguments.AllowSharedPositionChange = $true }
    try { $result = Set-DesktopWallpaper @arguments }
    catch { $errorText = $_.Exception.Message }
    [pscustomobject]@{
        Name = $name
        PathWrites = $desktop.PathWrites
        PositionWrites = $desktop.PositionWrites
        WrittenMonitor = $desktop.WrittenMonitor
        Result = $result
        Error = $errorText
    }
}
$cases | ConvertTo-Json -Depth 6 -Compress
"""
    output = subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=SCRIPTS, capture_output=True, encoding="utf-8", timeout=30,
    )
    assert output.returncode == 0, output.stderr
    return {case["Name"]: case for case in json.loads(output.stdout)}


def test_delayed_confirmation_reads_both_fields_without_reapplying(scenarios):
    case = scenarios["lag"]
    assert case["Result"]["Confirmed"] and case["Result"]["Attempts"] == 3
    assert (case["PathWrites"], case["PositionWrites"]) == (1, 1)


@pytest.mark.parametrize("name", ["mode_stuck", "wrong_monitor", "read_error"])
def test_unconfirmed_field_survives_timeout(scenarios, name):
    case = scenarios[name]
    result = case["Result"]
    assert not result["Confirmed"] and result["Attempts"] == 5
    assert (case["PathWrites"], case["PositionWrites"]) == (1, 1)
    assert result["ExpectedPosition"] == "DWPOS_FIT" and result["ExpectedPath"] == "forest.png"
    left, right = result["MonitorPaths"]
    assert left["Matches"] and right["MonitorId"] == "right"
    if name == "mode_stuck":
        assert right["Matches"] and result["ActualPosition"] == "DWPOS_STRETCH"
    elif name == "wrong_monitor":
        assert result["ActualPosition"] == "DWPOS_FIT" and right["Path"] == "other.png"
    else:
        assert result["ActualPosition"] == "DWPOS_FIT" and "read failed" in right["ReadError"]


@pytest.mark.parametrize(("name", "mode_writes"), [("already", 0), ("mode_only", 1)])
def test_writes_only_missing_settings(scenarios, name, mode_writes):
    case = scenarios[name]
    assert case["Result"]["Confirmed"] and case["Result"]["Attempts"] == 1
    assert (case["PathWrites"], case["PositionWrites"]) == (0, mode_writes)


def test_write_failure_keeps_original_error(scenarios):
    case = scenarios["write_error"]
    assert "primary write error" in case["Error"] and case["Result"] is None
    assert (case["PathWrites"], case["PositionWrites"]) == (1, 1)


@pytest.mark.parametrize(("name", "mode_writes"), [("single_allowed", 1), ("single_same_mode", 0)])
def test_single_monitor_uses_requested_mode_and_only_its_own_path(scenarios, name, mode_writes):
    case = scenarios[name]
    assert case["Result"]["Confirmed"]
    assert [monitor["MonitorId"] for monitor in case["Result"]["MonitorPaths"]] == ["right"]
    assert (case["WrittenMonitor"], case["PathWrites"], case["PositionWrites"]) == ("right", 1, mode_writes)


def test_single_monitor_conflict_stops_before_changing_either_setting(scenarios):
    case = scenarios["single_conflict"]
    assert case["Error"] and case["Result"] is None
    assert (case["PathWrites"], case["PositionWrites"]) == (0, 0)
