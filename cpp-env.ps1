$ErrorActionPreference = 'Stop'

$ToolRoot = Join-Path $env:LOCALAPPDATA 'cpp-portable'
$ZigBin = Join-Path $ToolRoot 'zig'
$LlvmBin = Join-Path $ToolRoot 'llvm-mingw\bin'
$CmakeBin = Join-Path $ToolRoot 'cmake\bin'
$NinjaBin = Join-Path $ToolRoot 'ninja'

$ZigExe = Join-Path $ZigBin 'zig.exe'
$ClangExe = Join-Path $LlvmBin 'clang++.exe'
$CmakeExe = Join-Path $CmakeBin 'cmake.exe'
$NinjaExe = Join-Path $NinjaBin 'ninja.exe'

$Compiler = $null
if (Test-Path $ZigExe) {
    $Compiler = $ZigExe
    $env:PATH = "$ZigBin;$env:PATH"
} elseif (Test-Path $ClangExe) {
    $Compiler = $ClangExe
    $env:PATH = "$LlvmBin;$env:PATH"
} else {
    Write-Host 'Portable C++ compiler not found.' -ForegroundColor Yellow
    Write-Host 'Expected one of:' -ForegroundColor Yellow
    Write-Host "  $ZigExe" -ForegroundColor Yellow
    Write-Host "  $ClangExe" -ForegroundColor Yellow
    exit 1
}

if (Test-Path $CmakeExe) {
    $env:PATH = "$CmakeBin;$env:PATH"
}
if (Test-Path $NinjaExe) {
    $env:PATH = "$NinjaBin;$env:PATH"
}

Write-Host 'Portable C++ environment activated:' -ForegroundColor Green
Write-Host "  compiler: $Compiler"
if (Test-Path $CmakeExe) { Write-Host "  cmake   : $CmakeExe" }
if (Test-Path $NinjaExe) { Write-Host "  ninja   : $NinjaExe" }

if (Test-Path $ZigExe) {
    & $ZigExe version
} else {
    & $ClangExe --version | Select-Object -First 1
}
if (Test-Path $CmakeExe) { & $CmakeExe --version | Select-Object -First 1 }
if (Test-Path $NinjaExe) { & $NinjaExe --version }

$global:LASTEXITCODE = 0