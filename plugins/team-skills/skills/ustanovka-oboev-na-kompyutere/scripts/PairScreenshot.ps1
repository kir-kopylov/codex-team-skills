# Подключается отдельно, только по поручению снять рабочий стол.
function Get-WallpaperWindows { [TeamWallpaper.WindowState]::Read() }
function New-WallpaperShell { New-Object -ComObject Shell.Application }

function Wait-WallpaperWindows {
    param([switch]$Clear, [string]$Expected)
    for ($i = 0; $i -lt 10; $i++) {
        $now = @(Get-WallpaperWindows)
        if ($Clear) {
            if (@($now | Where-Object { !$_.Minimized }).Count -eq 0) { return $true }
        } elseif ((($now | Sort-Object Key | ForEach-Object Key) -join ',') -ceq $Expected) {
            return $true
        }
        if ($i -lt 9) { Start-Sleep -Milliseconds 180 }
    }
    return $false
}

function Get-WallpaperFrame {
    param($Screen)
    Add-Type -AssemblyName System.Drawing
    $previous = [TeamWallpaper.Desktop]::SetThreadDpiAwarenessContext([IntPtr]::new(-4))
    if ($previous -eq [IntPtr]::Zero) { throw 'Не удалось установить масштаб координат.' }
    $bitmap = $null
    try {
        $bitmap = [Drawing.Bitmap]::new(($Screen.Width * 2), $Screen.Height)
        $canvas = [Drawing.Graphics]::FromImage($bitmap)
        try { $canvas.CopyFromScreen($Screen.X, $Screen.Y, 0, 0, $bitmap.Size) }
        finally { $canvas.Dispose() }
        return $bitmap
    } catch {
        if ($bitmap) { $bitmap.Dispose() }
        throw
    } finally {
        $null = [TeamWallpaper.Desktop]::SetThreadDpiAwarenessContext($previous)
    }
}

function Save-WallpaperPairScreenshot {
    param(
        [Parameter(Mandatory)] $Desktop,
        [Parameter(Mandatory)] $Pair,
        [Parameter(Mandatory)] [string] $File
    )
    $ErrorActionPreference = 'Stop'
    if ($Pair.Confirmed -ne $true -or !$Pair.State) { throw 'Сначала подтвердите пару обоев.' }
    if (![IO.Path]::IsPathRooted($File) -or [IO.Path]::GetFullPath($File) -ine $File -or
        [IO.Path]::GetExtension($File) -ine '.png' -or (Test-Path -LiteralPath $File)) {
        throw 'Для снимка нужен новый абсолютный путь PNG.'
    }
    $null = Confirm-WallpaperPair $Desktop $Pair.State
    $windows = @(Get-WallpaperWindows)
    $keys = ($windows | Sort-Object Key | ForEach-Object Key) -join ','
    $shell = $null
    $bitmap = $null
    $primary = $null
    $undoError = $null
    $restored = $false
    try {
        try {
            if (@($windows | Where-Object { !$_.Minimized }).Count) {
                $candidate = New-WallpaperShell
                $null = $candidate.MinimizeAll()
                $shell = $candidate
            }
            if (!(Wait-WallpaperWindows -Clear)) { throw 'Рабочий стол перекрыт окнами.' }
            $state = Confirm-WallpaperPair $Desktop $Pair.State
            $bitmap = Get-WallpaperFrame $state.Screens[0]
            if (@(Get-WallpaperWindows | Where-Object { !$_.Minimized }).Count) {
                throw 'Во время снимка появилось окно.'
            }
            $null = Confirm-WallpaperPair $Desktop $Pair.State
        } catch { $primary = $_.Exception.Message }
        finally {
            if ($shell) {
                try { $null = $shell.UndoMinimizeAll() }
                catch { $undoError = $_.Exception.Message }
            }
            try { $restored = Wait-WallpaperWindows -Expected $keys }
            catch { $undoError = "$undoError $($_.Exception.Message)" }
        }
        if ($primary -or !$restored -or $undoError) {
            throw "$primary Возврат окон подтверждён: $restored. $undoError"
        }
        $stream = [IO.File]::Open($File, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
        try { $bitmap.Save($stream, [Drawing.Imaging.ImageFormat]::Png) }
        finally { $stream.Dispose() }
        [pscustomobject]@{
            File = $File
            Width = $bitmap.Width
            Height = $bitmap.Height
            WindowsRestored = $restored
            VisualReviewRequired = $true
        }
    } finally {
        if ($bitmap) { $bitmap.Dispose() }
    }
}
