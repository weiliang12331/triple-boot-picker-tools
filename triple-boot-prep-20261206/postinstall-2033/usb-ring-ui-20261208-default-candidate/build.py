"""Compile/stage only this undeployed candidate; never build or deploy a disk image.

Uses the existing Zig 0.14.1 compiler distribution, not any released EFI binary.
All source inputs and generated files belong to this exact candidate directory.
The staged name stays Picker.efi to match the candidate GRUB chainloader path.
"""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile


EXPECTED_ROOT = Path(
    r"D:\Administrator\MyDocuments\deepseek-harness\default-workspace"
    r"\triple-boot-prep-20261206\postinstall-2033"
    r"\usb-ring-ui-20261208-default-candidate"
)
ROOT = Path(__file__).resolve().parent
TOOLCHAIN = (
    EXPECTED_ROOT.parent / "usb-motion-ui-20261207" / "tools"
    / "zig-x86_64-windows-0.14.1"
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def candidate_path(relative):
    """Refuse escapes or reparse points before reading/writing candidate files."""
    path = ROOT / relative
    if not path.resolve().is_relative_to(ROOT):
        raise RuntimeError(f"Path escapes candidate: {relative}")
    for item in (path, *path.parents):
        if item == ROOT.parent:
            break
        try:
            attrs = item.lstat().st_file_attributes
        except FileNotFoundError:
            continue
        if attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError(f"Candidate reparse point is not allowed: {item}")
    return path


def source_snapshot():
    source_dir = candidate_path("src")
    result = {}
    for path in sorted(source_dir.rglob("*")):
        path = candidate_path(path.relative_to(ROOT))
        if path.is_file():
            result[path.relative_to(source_dir).as_posix()] = sha256(path.read_bytes())
    if "picker.c" not in result:
        raise RuntimeError("Candidate src/picker.c is missing")
    return result


def atomic_write(path, data):
    path = candidate_path(path.relative_to(ROOT))
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="wb", prefix=path.name + ".candidate-", suffix=".tmp",
        dir=path.parent, delete=False,
    ) as stream:
        temporary = candidate_path(Path(stream.name).relative_to(ROOT))
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    if path.read_bytes() != data:
        raise RuntimeError(f"Candidate file readback differs: {path}")


def validate_efi(data):
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise RuntimeError("Missing EFI DOS header")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    optional = pe + 24
    if pe < 0x40 or optional + 240 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise RuntimeError("Invalid EFI PE header")
    machine = struct.unpack_from("<H", data, pe + 4)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    magic = struct.unpack_from("<H", data, optional)[0]
    entry = struct.unpack_from("<I", data, optional + 16)[0]
    subsystem = struct.unpack_from("<H", data, optional + 68)[0]
    directories = struct.unpack_from("<I", data, optional + 108)[0]
    imports = struct.unpack_from("<II", data, optional + 120)
    delay_imports = struct.unpack_from("<II", data, optional + 216)
    if (machine != 0x8664 or optional_size < 240 or magic != 0x20B
            or subsystem != 10 or entry == 0 or directories < 14
            or imports != (0, 0) or delay_imports != (0, 0)):
        raise RuntimeError("Expected a freestanding x86_64 EFI application without imports")
    return subsystem


def main():
    if os.name != "nt" or ROOT != EXPECTED_ROOT or EXPECTED_ROOT.resolve() != EXPECTED_ROOT:
        raise RuntimeError("This script runs only inside the exact Windows candidate directory")
    if TOOLCHAIN.resolve() != TOOLCHAIN:
        raise RuntimeError("Toolchain must not resolve through a reparse point")
    compiler = TOOLCHAIN / "zig.exe"
    if not compiler.is_file():
        raise RuntimeError(f"Existing Zig 0.14.1 compiler is missing: {compiler}")
    source = candidate_path("src/picker.c")
    output = candidate_path("build/Picker.efi")
    destination = candidate_path("stage/EFI/TribootRing/Picker.efi")
    output.parent.mkdir(parents=True, exist_ok=True)
    sources = source_snapshot()
    env = os.environ.copy()
    for key in ("CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "OBJC_INCLUDE_PATH",
                "INCLUDE", "LIB", "LIBPATH", "CL", "_CL_", "LINK", "ZIG_LIB_DIR"):
        env.pop(key, None)
    for key, name in (("ZIG_GLOBAL_CACHE_DIR", "zig-global-cache"),
                      ("ZIG_LOCAL_CACHE_DIR", "zig-local-cache"),
                      ("TEMP", "compiler-tmp"), ("TMP", "compiler-tmp")):
        directory = candidate_path(Path("build-tools") / name)
        directory.mkdir(parents=True, exist_ok=True)
        env[key] = str(directory)
    command = [
        str(compiler), "cc", "-target", "x86_64-uefi", "-std=c11",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
        "-mno-red-zone", "-fshort-wchar", "-mno-stack-arg-probe",
        "-O2", "-Wall", "-Wextra", "-Werror", "-nostdlib",
        "-Wl,--entry,efi_main", str(source), "-o", str(output),
    ]
    subprocess.run(command, check=True, cwd=ROOT, env=env)
    if source_snapshot() != sources:
        raise RuntimeError("Candidate source changed during compile; binary was not staged")
    data = output.read_bytes()
    subsystem = validate_efi(data)
    atomic_write(destination, data)
    report = {
        "compiledAt": datetime.now().astimezone().isoformat(),
        "status": "CANDIDATE_EFI_COMPILED_NOT_RUNTIME_VERIFIED",
        "candidateRoot": str(ROOT),
        "sourcesSHA256": sources,
        "binarySHA256": sha256(data),
        "binaryBytes": len(data),
        "subsystem": subsystem,
        "externalImports": False,
        "warningsAsErrors": True,
        "optimization": "O2",
        "toolchain": str(compiler),
        "command": command,
        "stagedBinary": str(destination),
        "diskImageBuilt": False,
        "deployed": False,
        "physicalUEFITest": False,
    }
    report_path = candidate_path("build-report.json")
    if report_path.exists():
        previous = report_path.read_bytes()
        backup = candidate_path("build-report-superseded-" + sha256(previous)[:16] + ".json")
        if not backup.exists():
            atomic_write(backup, previous)
    serialized = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    atomic_write(report_path, serialized)
    print(serialized.decode("utf-8"), end="")


if __name__ == "__main__":
    main()
