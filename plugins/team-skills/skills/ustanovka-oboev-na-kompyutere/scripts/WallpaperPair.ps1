# Для пары назначение и откат ведутся по идентификатору, а сторона определяется координатами.
function Get-WallpaperPairScreens {
    param($Desktop, $Expected)
    $screens = @($Desktop.Screens() | Sort-Object X)
    if ($screens.Count -ne 2) { throw 'Для пары нужны ровно два экрана.' }
    $a, $b = $screens
    if (!$a.Id -or !$b.Id -or $a.Id -eq $b.Id -or $a.Width -le 0 -or $a.Height -le 0 -or
        $a.Scale -le 0 -or $a.Scale -ne $b.Scale -or $a.X + $a.Width -ne $b.X -or
        $a.Y -ne $b.Y -or $a.Width -ne $b.Width -or $a.Height -ne $b.Height) {
        throw 'Нужны два одинаковых смежных экрана с общим верхним краем и масштабом.'
    }
    if ($Expected) {
        foreach ($i in 0,1) {
            foreach ($key in 'Id','X','Y','Width','Height','Scale') {
                if ($screens[$i].$key -cne $Expected[$i].$key) { throw 'Изменилась схема экранов.' }
            }
        }
    }
    $screens
}

function Get-WallpaperPairState {
    param($Desktop, $Screens)
    $now = @(Get-WallpaperPairScreens $Desktop $Screens)
    $paths = @($Desktop.GetPath($now[0].Id), $Desktop.GetPath($now[1].Id))
    $mode = [string]$Desktop.GetPosition()
    if (!$mode -or !$paths[0] -or !$paths[1]) { throw 'Не удалось прочитать оба пути и режим.' }
    [pscustomobject]@{ Screens = $now; Paths = $paths; Position = $mode }
}

function Confirm-WallpaperPair {
    param($Desktop, $Expected)
    for ($attempt = 1; $attempt -le 5; $attempt++) {
        try {
            $state = Get-WallpaperPairState $Desktop $Expected.Screens
            if ($state.Position -ceq $Expected.Position -and
                [string]::Equals($state.Paths[0], $Expected.Paths[0], [StringComparison]::OrdinalIgnoreCase) -and
                [string]::Equals($state.Paths[1], $Expected.Paths[1], [StringComparison]::OrdinalIgnoreCase)) {
                return $state
            }
            $reason = "Прочитано $($state.Paths -join ' | '), $($state.Position)."
        } catch { $reason = $_.Exception.Message }
        if ($attempt -lt 5) { Start-Sleep -Milliseconds 250 }
    }
    throw "Не подтверждена пара $($Expected.Paths -join ' | '), $($Expected.Position). $reason"
}

function Assert-WallpaperPairImage {
    param([string]$Path, $Screen)
    if (![IO.Path]::IsPathRooted($Path) -or [IO.Path]::GetFullPath($Path) -ine $Path -or
        ![IO.File]::Exists($Path)) {
        throw 'Нужен абсолютный путь к доступному файлу.'
    }
    Add-Type -AssemblyName System.Drawing
    $image = [Drawing.Image]::FromFile($Path)
    try {
        if ($image.Width -ne $Screen.Width -or $image.Height -ne $Screen.Height) {
            throw 'Размер файла не совпадает с монитором.'
        }
    } finally { $image.Dispose() }
}

function Restore-WallpaperPair {
    param($Desktop, $Before, $Expected, $Attempted)
    # Отказ вызова не доказывает ни запись, ни её отсутствие.
    $errors = [Collections.Generic.List[string]]::new()
    foreach ($i in 1,0) {
        if (!$Attempted[$i]) { continue }
        try {
            $null = Get-WallpaperPairScreens $Desktop $Before.Screens
            $id = $Before.Screens[$i].Id
            $current = $Desktop.GetPath($id)
            if ([string]::Equals($current, $Expected.Paths[$i], [StringComparison]::OrdinalIgnoreCase)) {
                $Desktop.SetPath($id, $Before.Paths[$i])
            }
        } catch { $errors.Add($_.Exception.Message) }
    }
    if ($Attempted[2]) {
        try {
            $null = Get-WallpaperPairScreens $Desktop $Before.Screens
            if ([string]$Desktop.GetPosition() -ceq $Expected.Position) {
                $Desktop.SetPosition($Before.Position)
            }
        } catch { $errors.Add($_.Exception.Message) }
    }
    try {
        $null = Confirm-WallpaperPair $Desktop $Before
        $status = 'Прежние пути и режим подтверждены.'
    } catch { $status = "Восстановление не подтверждено. $($_.Exception.Message)" }
    if ($errors.Count) { $status += " Ошибки отката — $($errors -join ' | ')" }
    $status
}

function Set-DesktopWallpaperPair {
    param(
        [Parameter(Mandatory)] $Desktop,
        [Parameter(Mandatory)] [string] $LeftPath,
        [Parameter(Mandatory)] [string] $RightPath,
        [ValidateSet('DWPOS_FIT','DWPOS_CENTER','DWPOS_FILL','DWPOS_STRETCH')]
        [string] $Position = 'DWPOS_FIT'
    )
    $ErrorActionPreference = 'Stop'
    $before = Get-WallpaperPairState $Desktop
    $target = [pscustomobject]@{
        Screens = $before.Screens
        Paths = @($LeftPath, $RightPath)
        Position = $Position.ToUpperInvariant()
    }
    foreach ($i in 0,1) {
        Assert-WallpaperPairImage $target.Paths[$i] $before.Screens[$i]
    }
    $attempted = @($false, $false, $false)
    try {
        $null = Get-WallpaperPairScreens $Desktop $before.Screens
        if ($before.Position -cne $target.Position) {
            if ([string]$Desktop.GetPosition() -cne $before.Position) { throw 'Режим уже изменён извне.' }
            $attempted[2] = $true
            $Desktop.SetPosition($target.Position)
        }
        foreach ($i in 0,1) {
            $null = Get-WallpaperPairScreens $Desktop $before.Screens
            $id = $before.Screens[$i].Id
            $current = $Desktop.GetPath($id)
            if ([string]::Equals($current, $target.Paths[$i], [StringComparison]::OrdinalIgnoreCase)) { continue }
            if (![string]::Equals($current, $before.Paths[$i], [StringComparison]::OrdinalIgnoreCase)) {
                throw 'Путь уже изменён извне.'
            }
            $attempted[$i] = $true
            $Desktop.SetPath($id, $target.Paths[$i])
        }
        $state = Confirm-WallpaperPair $Desktop $target
        [pscustomobject]@{ Confirmed = $true; State = $state }
    } catch {
        $reason = $_.Exception.Message
        if ($attempted -contains $true) {
            try { $status = Restore-WallpaperPair $Desktop $before $target $attempted }
            catch { $status = "Ошибка проверки отката. $($_.Exception.Message)" }
            throw "$reason $status"
        }
        throw
    }
}
