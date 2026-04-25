param(
    [string[]]$VideoFiles = @(),
    [switch]$SkipBuild,
    [switch]$CaptureOutput
)

$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
if (-not $root) {
    $root = (Get-Location).Path
}

Set-Location $root

Write-Host "[1/4] Activating portable C++ environment..." -ForegroundColor Cyan
& "$root\cpp-env.ps1"

$buildDir = Join-Path $root "cpp-avi-player\build"
$exePath = Join-Path $buildDir "cpp_avi_player.exe"

if (-not $SkipBuild) {
    Write-Host "[2/4] Building cpp_avi_player..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $buildDir | Out-Null

    & "$root\zig-c++.cmd" -std=c++20 -I "cpp-avi-player\src" `
        "cpp-avi-player\src\main.cpp" `
        "cpp-avi-player\src\app\ApplicationSkeleton.cpp" `
        "cpp-avi-player\src\core\MultiVideoCoordinator.cpp" `
        "cpp-avi-player\src\video\VideoSession.cpp" `
        "cpp-avi-player\src\video\FfmpegFrameDecoder.cpp" `
        "cpp-avi-player\src\ui\StubControlSurface.cpp" `
        "cpp-avi-player\src\ui\QtGlobalControlBar.cpp" `
        "cpp-avi-player\src\ui\QtVideoWindow.cpp" `
        "cpp-avi-player\src\ui\QtMainWindowSurface.cpp" `
        -o "cpp-avi-player\build\cpp_avi_player.exe"
}

if (-not (Test-Path $exePath)) {
    throw "Build output not found: $exePath"
}

Set-Location $buildDir

Write-Host "[3/4] Running cpp_avi_player..." -ForegroundColor Cyan
if ($VideoFiles.Count -gt 0) {
    Write-Host "       Inputs: $($VideoFiles -join ', ')" -ForegroundColor DarkGray
}

if ($CaptureOutput) {
    $outputPath = Join-Path $buildDir "run-output.txt"
    & ".\cpp_avi_player.exe" @VideoFiles *> $outputPath
    Write-Host "[4/4] Done. Output saved to: $outputPath" -ForegroundColor Green
    Get-Content -Raw $outputPath
} else {
    & ".\cpp_avi_player.exe" @VideoFiles
    Write-Host "[4/4] Done." -ForegroundColor Green
}
