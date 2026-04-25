param(
    [string[]]$VideoFiles = @()
)

$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
if (-not $root) {
    $root = (Get-Location).Path
}

Set-Location $root

$buildDir = Join-Path $root "cpp-avi-player\build-opencv"
$opencvNativeRoot = Join-Path $root ".tools\nuget-opencv-native\opencv.win.native.310.3.0"
$opencvRedistRoot = Join-Path $root ".tools\nuget-opencv-redist\opencv.win.native.redist.310.3.0"
$opencvGnuLibRoot = Join-Path $root ".tools\opencv-gnu-import-libs"

Write-Host "[1/4] Activating portable C++ environment..." -ForegroundColor Cyan
& "$root\cpp-env.ps1"

$cmakeCmd = Get-Command cmake -ErrorAction SilentlyContinue
if (-not $cmakeCmd) {
    $venvCmake = Join-Path $root ".venv\Scripts\cmake.exe"
    if (Test-Path $venvCmake) {
        $env:PATH = "$(Join-Path $root '.venv\Scripts');$env:PATH"
        $cmakeCmd = Get-Command cmake -ErrorAction SilentlyContinue
    }
}

if (-not $cmakeCmd) {
    throw "cmake is not available in PATH. Install portable cmake first, or install cmake into .venv, then rerun this script."
}

Write-Host "[2/4] Configuring OpenCV build..." -ForegroundColor Cyan
$cxxCompiler = Join-Path $root "zig-c++.cmd"

if ((Test-Path $opencvRedistRoot) -and (Test-Path (Join-Path $root ".venv\Scripts\python.exe"))) {
    & (Join-Path $root ".venv\Scripts\python.exe") (Join-Path $root "cpp-avi-player\tools\generate_opencv_gnu_import_libs.py") $opencvRedistRoot $opencvGnuLibRoot
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to generate GNU OpenCV import libraries from redist DLLs."
    }
}

$cacheFile = Join-Path $buildDir "CMakeCache.txt"
if (Test-Path $cacheFile) {
    Remove-Item -Recurse -Force $buildDir
}
New-Item -ItemType Directory -Force -Path $buildDir | Out-Null

if (Test-Path $opencvNativeRoot) {
    if (Test-Path $opencvGnuLibRoot) {
        cmake -S "cpp-avi-player" -B $buildDir -G "Ninja" -DAVI_PLAYER_USE_OPENCV=ON -DAVI_PLAYER_OPENCV_NATIVE_ROOT="$opencvNativeRoot" -DAVI_PLAYER_OPENCV_GNU_LIB_ROOT="$opencvGnuLibRoot" -DCMAKE_CXX_COMPILER="$cxxCompiler"
    } else {
        cmake -S "cpp-avi-player" -B $buildDir -G "Ninja" -DAVI_PLAYER_USE_OPENCV=ON -DAVI_PLAYER_OPENCV_NATIVE_ROOT="$opencvNativeRoot" -DCMAKE_CXX_COMPILER="$cxxCompiler"
    }
} else {
    cmake -S "cpp-avi-player" -B $buildDir -G "Ninja" -DAVI_PLAYER_USE_OPENCV=ON -DCMAKE_CXX_COMPILER="$cxxCompiler"
}
if ($LASTEXITCODE -ne 0) {
    throw "CMake configure failed. Ensure OpenCV is installed and discoverable by CMake."
}

Write-Host "[3/4] Building cpp_avi_player (OpenCV mode)..." -ForegroundColor Cyan
cmake --build $buildDir --config Release
if ($LASTEXITCODE -ne 0) {
    throw "CMake build failed."
}

$exePath = Join-Path $buildDir "Release\cpp_avi_player.exe"
if (-not (Test-Path $exePath)) {
    $exePath = Join-Path $buildDir "cpp_avi_player.exe"
}
if (-not (Test-Path $exePath)) {
    throw "Build succeeded but executable not found under $buildDir"
}

$opencvDllDir = Join-Path $opencvRedistRoot "build\native\bin\x64\v140\Release"
if (Test-Path $opencvDllDir) {
    $env:PATH = "$opencvDllDir;$env:PATH"
}

Write-Host "[4/4] Running cpp_avi_player (OpenCV mode)..." -ForegroundColor Cyan
& $exePath @VideoFiles
