from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pefile


MODULES = [
    "opencv_core310",
    "opencv_highgui310",
    "opencv_imgproc310",
    "opencv_videoio310",
]


def write_def_file(dll_path: Path, def_path: Path) -> None:
    pe = pefile.PE(str(dll_path))
    exports = []
    for symbol in pe.DIRECTORY_ENTRY_EXPORT.symbols:
        if symbol.name:
            exports.append(symbol.name.decode("ascii", "ignore"))

    if not exports:
        raise RuntimeError(f"No exports found in {dll_path}")

    lines = [f"LIBRARY {dll_path.name}", "EXPORTS"]
    lines.extend(f"  {name}" for name in exports)
    def_path.write_text("\n".join(lines) + "\n", encoding="ascii")


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: generate_opencv_gnu_import_libs.py <opencv_redist_root> <output_dir>", file=sys.stderr)
        return 2

    redist_root = Path(sys.argv[1]).resolve()
    output_dir = Path(sys.argv[2]).resolve()
    dll_dir = redist_root / "build" / "native" / "bin" / "x64" / "v140" / "Release"
    zig_exe = Path(os.environ["LOCALAPPDATA"]) / "cpp-portable" / "zig" / "zig.exe"

    if not dll_dir.is_dir():
        raise RuntimeError(f"OpenCV redist DLL directory not found: {dll_dir}")
    if not zig_exe.is_file():
        raise RuntimeError(f"Zig executable not found: {zig_exe}")

    output_dir.mkdir(parents=True, exist_ok=True)

    for module in MODULES:
        dll_path = dll_dir / f"{module}.dll"
        if not dll_path.is_file():
            raise RuntimeError(f"Required DLL not found: {dll_path}")

        def_path = output_dir / f"{module}.def"
        import_lib_path = output_dir / f"{module}.dll.a"

        write_def_file(dll_path, def_path)
        subprocess.run(
            [
                str(zig_exe),
                "dlltool",
                "-m",
                "i386:x86-64",
                "-d",
                str(def_path),
                "-D",
                dll_path.name,
                "-l",
                str(import_lib_path),
            ],
            check=True,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())