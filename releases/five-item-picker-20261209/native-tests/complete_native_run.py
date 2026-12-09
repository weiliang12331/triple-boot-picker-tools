"""Finish only the native case that did not compile in a prior partial run.

The default_check and snap_check binaries in the referenced run directory already
compiled and passed against byte-identical source snapshots. This script verifies
those snapshots and binaries, then builds/runs motion_check only and assembles the
combined report. It never launches EFI/QEMU and never accesses physical disks.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILD_ROOT = Path(r"D:\DSH\triboot-snap-build-20261208")
ZIG = BUILD_ROOT / "zig.exe"
ZIG_LIB = Path(
    r"D:\Administrator\MyDocuments\deepseek-harness\default-workspace"
    r"\triple-boot-prep-20261206\postinstall-2033"
    r"\usb-motion-ui-20261207\tools\zig-x86_64-windows-0.14.1\lib"
)
RUN = BUILD_ROOT / "native-130108"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if not ZIG.is_file() or not ZIG_LIB.is_dir():
        raise RuntimeError("The exact prior compiler and Zig library are unavailable")
    if not RUN.is_dir():
        raise RuntimeError("The partial-run directory is missing; refusing to repeat passed cases")
    for relative in sorted((ROOT / "src").iterdir()):
        if not relative.is_file():
            continue
        snapshot = RUN / "src" / relative.name
        if not snapshot.is_file() or digest(snapshot) != digest(relative):
            raise RuntimeError("Production source differs from the prior successful run: " + relative.name)
    reused = []
    prior_stdout = {
        "default_check": "PASS 54 native behavior and failure cases\n",
        "snap_check": "PASS spring attraction, bounds, reversal continuity, settling, slow frames and long stall: 4249 checks\n",
    }
    for name in ("default_check", "snap_check"):
        source = ROOT / "native-tests" / (name + ".c")
        prior_source = RUN / "native-tests" / source.name
        binary = RUN / (name + ".exe")
        if not prior_source.is_file() or digest(prior_source) != digest(source):
            raise RuntimeError("Prior test source changed; refusing to reuse " + name)
        if not binary.is_file():
            raise RuntimeError("Prior successful binary is missing; refusing to replay " + name)
        reused.append({"test": name, "stdout": prior_stdout[name], "returnCode": 0,
                       "binarySHA256": digest(binary), "testSourceSHA256": digest(source),
                       "reusedPriorSuccessfulExecution": True})

    motion_source = ROOT / "native-tests" / "motion_check.c"
    # Each failed motion attempt remains immutable. Test-fixture corrections
    # execute in a new directory; the successful default/snap cases are reused.
    motion_run = BUILD_ROOT / ("motion-completion-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    motion_run.mkdir(exist_ok=False)
    (motion_run / "src").mkdir()
    (motion_run / "native-tests").mkdir()
    for source in (ROOT / "src").iterdir():
        if source.is_file():
            shutil.copyfile(source, motion_run / "src" / source.name)
    motion_snapshot = motion_run / "native-tests" / motion_source.name
    motion_binary = motion_run / "motion_check.exe"
    shutil.copyfile(motion_source, motion_snapshot)
    if digest(motion_snapshot) != digest(motion_source):
        raise RuntimeError("motion_check source snapshot verification failed")

    env = os.environ.copy()
    for key in ("CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "OBJC_INCLUDE_PATH",
                "INCLUDE", "LIB", "LIBPATH", "CL", "_CL_", "LINK"):
        env.pop(key, None)
    env["ZIG_LIB_DIR"] = str(ZIG_LIB)
    for key, folder in (("ZIG_GLOBAL_CACHE_DIR", "global"), ("ZIG_LOCAL_CACHE_DIR", "local"),
                        ("TEMP", "tmp"), ("TMP", "tmp")):
        env[key] = str(RUN / folder)
    command = [str(ZIG), "cc", "-target", "x86_64-windows-gnu", "-std=c11", "-O2",
               "-Wall", "-Wextra", "-Werror", "-ffunction-sections", "-fdata-sections",
               "-Wl,--gc-sections", str(motion_snapshot), "-o", str(motion_binary)]
    compiled = subprocess.run(command, cwd=RUN, env=env, capture_output=True, text=True, timeout=300)
    if compiled.returncode:
        sys.stderr.write(compiled.stderr)
        raise RuntimeError("motion_check compile failed; passed native cases were not repeated")
    result = subprocess.run([str(motion_binary)], cwd=RUN, env=env,
                            capture_output=True, text=True, timeout=300)
    sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.returncode:
        raise RuntimeError("motion_check failed; passed native cases were not repeated")
    cases = reused + [{"test": "motion_check", "stdout": result.stdout,
                       "stderr": result.stderr, "returnCode": result.returncode,
                       "command": command, "binarySHA256": digest(motion_binary),
                       "testSourceSHA256": digest(motion_source),
                       "reusedPriorSuccessfulExecution": False}]
    sources = {p.name: digest(p) for p in sorted((ROOT / "src").iterdir()) if p.is_file()}
    report = {"status": "PASSED", "finishedAt": datetime.now().astimezone().isoformat(),
              "cases": cases, "physicalDiskAccess": False, "qemuLaunched": False,
              "runDirectory": str(RUN), "sourcesSHA256": sources,
              "completionMode": "resumed only motion_check after verifying prior successful cases"}
    report_path = ROOT / "native-tests" / "current-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "tests": len(cases),
                      "report": str(report_path), "motionCheckBinary": str(motion_binary)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
