param([string] $Folder)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -Path './DesktopWallpaper.cs'
Add-Type -Path './WindowState.cs'
. './WallpaperPair.ps1'
. './PairScreenshot.ps1'

# Ни один тест не создаёт объект рабочего стола и не меняет окна.
function Start-Sleep { param([int]$Milliseconds) }
function Assert-WallpaperPairImage {
    param($Path, $Screen)
    if ($Path -eq 'invalid') { throw 'bad image' }
}

class PairStub {
    [string] $Case
    [hashtable] $Files = @{West='oldL'; East='oldR'}
    [string] $Mode = 'DWPOS_FIT'
    [int] $Round
    [string[]] $Calls = @()

    [object[]] Screens() {
        $x = 0
        if ($this.Case -eq 'gap') { $x = 1 }
        $west = 'West'
        if ($this.Case -eq 'replaced' -and $this.Calls.Count) { $west = 'New' }
        return @(
            [pscustomobject]@{Id='East'; X=$x; Y=0; Width=12; Height=5; Scale=100}
            [pscustomobject]@{Id=$west; X=-12; Y=0; Width=12; Height=5; Scale=100}
        )
    }

    [string] GetPath([string] $id) {
        if ($this.Files.East -eq 'newR') {
            if ($this.Case -eq 'lag' -and $id -eq 'East' -and $this.Round -eq 1) { return 'oldR' }
            if ($this.Case -eq 'unreadable' -and $id -eq 'West') { throw 'read-error' }
        }
        return $this.Files[$id]
    }

    [string] GetPosition() {
        if ($this.Files.East -eq 'newR') {
            $this.Round++
            if ($this.Case -eq 'lag' -and $this.Round -eq 1) { return 'DWPOS_FILL' }
        }
        return $this.Mode
    }

    [void] SetPath([string] $id, [string] $path) {
        $this.Calls += "$id=$path"
        if ($id -eq 'East' -and $path -eq 'newR') {
            if ($this.Case -eq 'foreign') { $this.Files.West = 'external' }
            if ($this.Case -eq 'mode-drift') { $this.Mode = 'DWPOS_SPAN' }
            if ($this.Case -in @('fail-before','foreign','restore-error')) { throw 'primary-error' }
        }
        if ($this.Case -eq 'restore-error' -and $path -eq 'oldL') { throw 'undo-error' }
        $this.Files[$id] = $path
        if ($this.Case -eq 'fail-after' -and $path -eq 'newR') { throw 'written-then-failed' }
    }

    [void] SetPosition([string] $value) {
        $this.Calls += "mode=$value"
        $this.Mode = $value
        if ($this.Case -eq 'position-error' -and $value -eq 'DWPOS_FIT') { throw 'position-error' }
    }
}

$cases = foreach ($name in 'normal','already','lag','invalid','gap','replaced','fail-before',
        'fail-after','restore-error','position-error','mode-drift','foreign','unreadable') {
    $stub = [PairStub]::new()
    $stub.Case = $name
    if ($name -in @('fail-before','position-error')) { $stub.Mode = 'DWPOS_FILL' }
    if ($name -eq 'already') { $stub.Files = @{West='newL';East='newR'} }
    $right = if ($name -eq 'invalid') { 'invalid' } else { 'newR' }
    $result = $null
    $failure = $null
    try { $result = Set-DesktopWallpaperPair -Desktop $stub -LeftPath 'newL' -RightPath $right }
    catch { $failure = $_.Exception.Message }
    [pscustomobject]@{Name=$name; Result=$result; Error=$failure; Stub=$stub}
}

function Get-WallpaperWindows {
    if ($script:screenState -eq 'empty') { return }
    [pscustomobject]@{Key=$script:screenState; Minimized=($script:screenState -eq 'down')}
}
function New-WallpaperShell {
    $shell = [pscustomobject]@{}
    $shell | Add-Member ScriptMethod MinimizeAll {
        $script:screenState = 'down'
        $script:actions += 'hide'
    }
    $shell | Add-Member ScriptMethod UndoMinimizeAll {
        $script:actions += 'undo'
        if ($script:scenario -eq 'undo-fail') { throw 'restore-windows-failed' }
        if ($script:scenario -ne 'no-return') { $script:screenState = 'up' }
    }
    return $shell
}
function Get-WallpaperFrame {
    param($Screen)
    $script:actions += 'frame'
    if ($script:scenario -in 'capture-fail','undo-fail') { throw 'frame-error' }
    if ($script:scenario -eq 'popup') { $script:screenState = 'popup' }
    $frame = [pscustomobject]@{Width=24;Height=5}
    $frame | Add-Member ScriptMethod Dispose { $script:actions += 'dispose' }
    $frame | Add-Member ScriptMethod Save { param($stream,$format) $stream.WriteByte(42) }
    return $frame
}

$shots = foreach ($scenario in 'ok','no-return','capture-fail','undo-fail','popup','empty','wrong-mode') {
    $script:screenState = if ($scenario -eq 'empty') { 'empty' } else { 'up' }
    $script:actions = @()
    $stub = [PairStub]::new()
    $pair = Set-DesktopWallpaperPair -Desktop $stub -LeftPath 'newL' -RightPath 'newR'
    if ($scenario -eq 'wrong-mode') { $stub.Mode = 'DWPOS_FILL' }
    $target = Join-Path $Folder "$scenario.png"
    $result = $null
    $failure = $null
    try { $result = Save-WallpaperPairScreenshot -Desktop $stub -Pair $pair -File $target }
    catch { $failure = $_.Exception.Message }
    [pscustomobject]@{Name=$scenario; Result=$result; Error=$failure; Actions=$actions; File=(Test-Path -LiteralPath $target)}
}
@($cases) + @($shots) | ConvertTo-Json -Depth 7 -Compress
