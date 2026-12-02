function Confirm-Wallpaper {
    param(
        [Parameter(Mandatory)] $Desktop,
        [Parameter(Mandatory)] [string[]] $MonitorId,
        [Parameter(Mandatory)] [string] $Path,
        [Parameter(Mandatory)] [string] $Position
    )

    for ($attempt = 1; $attempt -le 5; $attempt++) {
        $paths = @(foreach ($id in $MonitorId) {
            $actualPath = $null
            $readError = $null
            try { $actualPath = $Desktop.GetPath($id) }
            catch { $readError = $_.Exception.Message }
            [pscustomobject]@{
                MonitorId = $id
                Path = $actualPath
                ReadError = $readError
                Matches = [string]::Equals($actualPath, $Path, [StringComparison]::OrdinalIgnoreCase)
            }
        })
        $actualPosition = $null
        $positionError = $null
        try { $actualPosition = [string]$Desktop.GetPosition() }
        catch { $positionError = $_.Exception.Message }
        $positionMatches = $actualPosition -ceq $Position
        $confirmed = $paths.Count -gt 0 -and $positionMatches -and @($paths | Where-Object { !$_.Matches }).Count -eq 0
        if ($confirmed -or $attempt -eq 5) {
            return [pscustomobject]@{
                Confirmed = $confirmed
                Attempts = $attempt
                ExpectedPath = $Path
                MonitorPaths = $paths
                ExpectedPosition = $Position
                ActualPosition = $actualPosition
                PositionReadError = $positionError
            }
        }
        Start-Sleep -Milliseconds 250
    }
}

function Set-CommonWallpaper {
    param(
        [Parameter(Mandatory)] $Desktop,
        [Parameter(Mandatory)] [string] $Path,
        [Parameter(Mandatory)] [string] $Position
    )

    $ErrorActionPreference = 'Stop'
    $monitors = @($Desktop.MonitorIds())
    if ($monitors.Count -eq 0) { throw 'Windows не вернула ни одного монитора.' }
    $changePath = $false
    foreach ($id in $monitors) {
        if (![string]::Equals($Desktop.GetPath($id), $Path, [StringComparison]::OrdinalIgnoreCase)) {
            $changePath = $true
        }
    }
    if ([string]$Desktop.GetPosition() -cne $Position) { $Desktop.SetPosition($Position) }
    if ($changePath) { $Desktop.SetCommonPath($Path) }
    Confirm-Wallpaper -Desktop $Desktop -MonitorId $monitors -Path $Path -Position $Position
}
