#!/usr/bin/env python3
"""Build and statically inspect the Apple TV 2G firmware from the current Git commit."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile


ELF = "atv_2g_openiboot"
IMAGE = ELF + ".bin"
CROSS = "arm-none-eabi-"


def capture(command, directory, env):
    return subprocess.check_output(command, cwd=directory, env=env, text=True).strip()


def log_command(command, directory, env, log):
    print(shlex.join(command), flush=True)
    with log.open("wb") as stream:
        result = subprocess.run(
            command, cwd=directory, env=env, stdout=stream, stderr=subprocess.STDOUT
        )
    if result.returncode:
        last_lines = log.read_text(encoding="utf-8", errors="replace").splitlines()[-30:]
        print("\n".join(last_lines), file=sys.stderr)
        raise RuntimeError(f"Command exited {result.returncode}. See {log}")


def elf_loads(data):
    if data[:7] != b"\x7fELF\x01\x01\x01":
        raise RuntimeError("Expected an ELF32 little-endian file")
    kind, machine, _, entry, offset, _, flags, _, entry_size, count, *_ = (
        struct.unpack_from("<HHIIIIIHHHHHH", data, 16)
    )
    if kind != 2 or machine != 40 or flags >> 24 != 5 or entry_size != 32:
        raise RuntimeError("Expected a linked ARM EABI5 executable")
    if entry & 3:
        raise RuntimeError("Expected a word-aligned ARM entry point")
    if offset + count * entry_size > len(data):
        raise RuntimeError("ELF program header table exceeds the file")

    loads = []
    for index in range(count):
        kind, start, address, _, file_size, mem_size, flags, _ = struct.unpack_from(
            "<8I", data, offset + index * entry_size
        )
        if kind in (2, 3):  # PT_DYNAMIC and PT_INTERP
            raise RuntimeError("The firmware ELF requires a dynamic loader")
        if kind == 1:  # PT_LOAD
            if file_size > mem_size or start + file_size > len(data):
                raise RuntimeError("ELF load segment bounds are invalid")
            loads.append((start, address, file_size, mem_size, flags))
    if not any(flags & 1 and addr <= entry < addr + size for _, addr, size, _, flags in loads):
        raise RuntimeError("ELF entry is outside executable load data")
    return entry, loads


def inspect_elf(source, logs, env):
    log_command([CROSS + "readelf", "-W", "-h", "-l", "-S", "-A", "-s", "-r", "-d", ELF],
                source, env, logs / "elf.txt")
    log_command([CROSS + "nm", "-n", ELF], source, env, logs / "symbols.txt")
    log_command([CROSS + "nm", "--undefined-only", ELF], source, env, logs / "undefined.txt")
    log_command([CROSS + "objdump", "-dr", ELF], source, env, logs / "disassembly.txt")

    data = (source / ELF).read_bytes()
    entry, loads = elf_loads(data)
    symbols = (logs / "symbols.txt").read_text(encoding="utf-8", errors="replace")
    start = re.search(r"^([0-9a-fA-F]+)\s+[Tt]\s+_start$", symbols, re.MULTILINE)
    if start is None or int(start.group(1), 16) != entry:
        raise RuntimeError("ELF entry does not match _start")
    if re.search(r"\b(?:boot_linux|set_kernel|set_ramdisk)$", symbols, re.MULTILINE):
        raise RuntimeError("Legacy Linux handoff symbols remain in the Apple TV 2G ELF")
    undefined = (logs / "undefined.txt").read_text(encoding="utf-8", errors="replace")
    if re.search(r"^\s*U\s", undefined, re.MULTILINE):
        raise RuntimeError("ELF has unresolved strong symbols")
    build = (logs / "elf-build.log").read_bytes()
    if any(define not in build for define in (b"-DCONFIG_ATV_2G", b"-DMACH_ID=3594")):
        raise RuntimeError("ELF build log is missing Apple TV 2G compilation defines")
    if b" for aTV 2G" not in data:
        raise RuntimeError("ELF is missing the Apple TV 2G build string")
    return data, entry, loads


def inspect_image(image, data, entry, loads):
    if not image or image.startswith(b"\x7fELF"):
        raise RuntimeError("Expected a flat binary image. Check the image converter log")
    for start, addr, size, mem_size, _ in loads:
        image_offset = addr - entry
        if image_offset < 0 or image_offset + mem_size > len(image):
            raise RuntimeError("A load segment is outside the flat image")
        if image[image_offset:image_offset + size] != data[start:start + size]:
            raise RuntimeError("Flat image bytes differ from an ELF load segment")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new directory outside the checkout")
    args = parser.parse_args()
    env = os.environ.copy()
    env.update(CROSS=CROSS, LC_ALL="C", TZ="UTC", PYTHONHASHSEED="0", GIT_OPTIONAL_LOCKS="0")
    tools = ["git", "scons", "cc", *(CROSS + name for name in ("gcc", "ld", "readelf", "nm", "objdump"))]
    missing = [tool for tool in tools if not shutil.which(tool)]
    if missing:
        raise RuntimeError("Missing build tools on PATH: " + ", ".join(missing))

    home = Path(__file__).resolve().parents[1]
    repo = Path(capture(["git", "rev-parse", "--show-toplevel"], home, env)).resolve()
    revision = capture(["git", "rev-parse", "--verify", "HEAD"], repo, env)
    env["FREEIBOOT_BUILD_REVISION"] = revision
    env["SOURCE_DATE_EPOCH"] = capture(["git", "show", "-s", "--format=%ct", revision], repo, env)
    output = args.output.resolve()
    if output.is_relative_to(repo):
        raise RuntimeError("Choose an output directory outside the source checkout")
    output.mkdir(parents=True)
    source = output / "src"
    logs = output / "logs"
    logs.mkdir()

    archive = output / "source.tar"
    log_command(["git", "archive", "--format=tar", f"--output={archive}", revision],
                repo, env, logs / "archive.log")
    with tarfile.open(archive, "r:") as source_archive:
        source_archive.extractall(source, filter="data")
    with (logs / "environment.txt").open("w", encoding="utf-8") as record:
        print(f"Git commit {revision}\n{platform.platform()}\nPython {platform.python_version()}", file=record)
        for tool in tools:
            print(f"\n{capture([tool, '--version'], source, env)}", file=record)

    log_command(["scons", "-j1", ELF], source, env, logs / "elf-build.log")
    data, entry, loads = inspect_elf(source, logs, env)
    log_command(["scons", "-j1", "aTV2G"], source, env, logs / "image-build.log")
    if (source / ELF).read_bytes() != data:
        raise RuntimeError("Image build changed the inspected ELF")
    image = (source / IMAGE).read_bytes()
    inspect_image(image, data, entry, loads)

    results = output / "artifacts"
    results.mkdir()
    with (results / "SHA256SUMS").open("w", encoding="ascii", newline="\n") as checksums:
        for name, contents in ((ELF, data), (IMAGE, image)):
            (results / name).write_bytes(contents)
            checksum = hashlib.sha256(contents).hexdigest()
            print(f"{checksum}  {name}", file=checksums)
            print(f"{name}  {len(contents)} bytes  {checksum}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, struct.error, tarfile.TarError, subprocess.CalledProcessError) as error:
        sys.exit(f"Build stopped: {error}")
