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

function Set-DesktopWallpaper {
    param(
        [Parameter(Mandatory)] $Desktop,
        [Parameter(Mandatory)] [string] $Path,
        [Parameter(Mandatory)] [string] $Position,
        [string] $MonitorId,
        [switch] $AllowSharedPositionChange
    )

    $ErrorActionPreference = 'Stop'
    $connected = @($Desktop.MonitorIds())
    if ($connected.Count -eq 0) { throw 'Windows не вернула ни одного монитора.' }
    $monitors = $connected
    if ($MonitorId) {
        if ($connected -notcontains $MonitorId) { throw 'Целевой монитор не подключён.' }
        $monitors = @($MonitorId)
    }
    $changePath = $false
    foreach ($id in $monitors) {
        if (![string]::Equals($Desktop.GetPath($id), $Path, [StringComparison]::OrdinalIgnoreCase)) {
            $changePath = $true
        }
    }
    if ([string]$Desktop.GetPosition() -cne $Position) {
        if ($MonitorId -and $connected.Count -gt 1 -and !$AllowSharedPositionChange) {
            throw 'Windows задаёт размещение сразу для всех мониторов. Для смены режима поручение должно охватывать и остальные экраны.'
        }
        $Desktop.SetPosition($Position)
    }
    if ($changePath) {
        if ($MonitorId) { $Desktop.SetPath($MonitorId, $Path) }
        else { $Desktop.SetCommonPath($Path) }
    }
    Confirm-Wallpaper -Desktop $Desktop -MonitorId $monitors -Path $Path -Position $Position
}
