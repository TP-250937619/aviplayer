@echo off
set ZIG_EXE=%LOCALAPPDATA%\cpp-portable\zig\zig.exe
if not exist "%ZIG_EXE%" (
  echo Zig compiler not found: %ZIG_EXE%
  exit /b 1
)
"%ZIG_EXE%" c++ %*