import argparse
import shutil
import sys
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


TOOLS = {
    "zig": {
        "url": "https://ziglang.org/download/0.15.1/zig-x86_64-windows-0.15.1.zip",
        "archive": "zig.zip",
        "dest": "zig",
    },
    "llvm-mingw": {
        "url": "https://github.com/mstorsjo/llvm-mingw/releases/download/20260407/llvm-mingw-20260407-ucrt-x86_64.zip",
        "archive": "llvm-mingw.zip",
        "dest": "llvm-mingw",
    },
    "cmake": {
        "url": "https://github.com/Kitware/CMake/releases/download/v4.3.1/cmake-4.3.1-windows-x86_64.zip",
        "archive": "cmake.zip",
        "dest": "cmake",
    },
    "ninja": {
        "url": "https://github.com/ninja-build/ninja/releases/download/v1.13.2/ninja-win.zip",
        "archive": "ninja.zip",
        "dest": "ninja",
    },
}


def download_with_resume(url: str, out_path: Path, retries: int = 20, chunk_size: int = 1024 * 1024):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    attempt = 0
    while True:
        existing = out_path.stat().st_size if out_path.exists() else 0
        headers = {}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"
        req = Request(url, headers=headers)

        try:
            with urlopen(req, timeout=60) as resp:
                if existing > 0 and getattr(resp, "status", None) == 200:
                    existing = 0
                mode = "ab" if existing > 0 else "wb"
                total = resp.headers.get("Content-Length")
                expected = existing + int(total) if total and total.isdigit() else None
                with open(out_path, mode) as handle:
                    downloaded = existing
                    while True:
                        block = resp.read(chunk_size)
                        if not block:
                            break
                        handle.write(block)
                        downloaded += len(block)
                        if expected:
                            print(f"downloaded {downloaded}/{expected} bytes", flush=True)
                        else:
                            print(f"downloaded {downloaded} bytes", flush=True)
                return
        except (HTTPError, URLError, TimeoutError, ConnectionError, OSError) as exc:
            attempt += 1
            if attempt > retries:
                raise RuntimeError(f"download failed after {retries} retries: {exc}") from exc
            print(f"retry {attempt}/{retries}: {exc}", flush=True)
            time.sleep(min(10, attempt))


def extract_zip(archive_path: Path, dest_path: Path):
    if dest_path.exists():
        print(f"extract-skip {dest_path}", flush=True)
        return

    temp_dir = dest_path.parent / f"{dest_path.name}-tmp"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(archive_path) as zf:
        zf.extractall(temp_dir)

    entries = list(temp_dir.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        entries[0].rename(dest_path)
        temp_dir.rmdir()
        return

    dest_path.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        shutil.move(str(entry), dest_path / entry.name)
    temp_dir.rmdir()


def install_tool(name: str, root: Path):
    config = TOOLS[name]
    downloads = root / "downloads"
    archive = downloads / config["archive"]
    dest = root / config["dest"]
    print(f"install {name}", flush=True)
    download_with_resume(config["url"], archive)
    extract_zip(archive, dest)
    print(f"ready {name}: {dest}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tools", nargs="*", default=list(TOOLS.keys()))
    parser.add_argument("--root", default=str(Path.home() / "AppData" / "Local" / "cpp-portable"))
    args = parser.parse_args()

    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)

    for tool in args.tools:
        if tool not in TOOLS:
            raise SystemExit(f"unknown tool: {tool}")
        install_tool(tool, root)

    print(f"done: {root}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        raise