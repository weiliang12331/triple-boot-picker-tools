"""Build/run the picker RAM-only rendering regression in a unique ASCII sandbox.

Only render_check.c and this runner belong in the shared native-tests directory.
Every source snapshot, executable, asset fixture, cache and log goes into a new
render-<unique> run directory. The source/fixture are read from local disk only.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUILD_ROOT = Path(r"D:\DSH\triboot-snap-build-20261208")
DEFAULT_ZIG = DEFAULT_BUILD_ROOT / "zig.exe"
DEFAULT_LIB = Path(
    r"D:\Administrator\MyDocuments\deepseek-harness\default-workspace"
    r"\triple-boot-prep-20261206\postinstall-2033\usb-motion-ui-20261207"
    r"\tools\zig-x86_64-windows-0.14.1\lib"
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(paths: list[Path]) -> dict[str, str]:
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in paths}


def execute(command: list[str], cwd: Path, env: dict[str, str], prefix: str,
            timeout: int) -> dict:
    started = time.perf_counter()
    print(prefix + ": " + subprocess.list2cmdline(command), flush=True)
    try:
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True,
                                encoding="utf-8", errors="replace", timeout=timeout)
        record = {"command": command, "returncode": result.returncode,
                  "durationSeconds": round(time.perf_counter() - started, 3),
                  "stdout": result.stdout, "stderr": result.stderr}
    except subprocess.TimeoutExpired as exc:
        def text(value):
            return value.decode("utf-8", "replace") if isinstance(value, bytes) else value or ""
        record = {"command": command, "returncode": None, "timedOut": True,
                  "durationSeconds": round(time.perf_counter() - started, 3),
                  "stdout": text(exc.stdout), "stderr": text(exc.stderr)}
    (cwd / (prefix + "-stdout.txt")).write_text(record["stdout"], encoding="utf-8")
    (cwd / (prefix + "-stderr.txt")).write_text(record["stderr"], encoding="utf-8")
    if record["stdout"]:
        print(record["stdout"], end="", flush=True)
    if record["stderr"]:
        print(record["stderr"], end="", file=sys.stderr, flush=True)
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-root", type=Path, default=DEFAULT_BUILD_ROOT)
    parser.add_argument("--zig", type=Path, default=DEFAULT_ZIG)
    parser.add_argument("--zig-lib-dir", type=Path, default=DEFAULT_LIB)
    parser.add_argument("--assets", type=Path, default=ROOT / "stage/EFI/TribootSnap/assets.bin")
    args = parser.parse_args()
    token = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:10]
    run_dir = args.build_root.resolve() / ("render-" + token)
    if not str(run_dir).isascii():
        parser.error("build root must have an ASCII path")
    run_dir.mkdir(parents=True, exist_ok=False)
    report_path = run_dir / "render-report.json"
    paths = sorted(p for p in (ROOT / "src").iterdir() if p.is_file())
    paths += [ROOT / "native-tests/render_check.c", Path(__file__).resolve()]
    report = {
        "observedAt": datetime.now().astimezone().isoformat(),
        "status": "STARTED", "root": str(ROOT), "runDirectory": str(run_dir),
        "reportPath": str(report_path),
        "scope": {
            "ramOnly": True, "physicalUEFITest": False, "efiEntryExecuted": False,
            "firmwareExecuted": False, "portIOExecuted": False, "usbAccessed": False,
            "localAssetInput": str(args.assets.resolve()),
            "resolutions": [[1280, 800], [1920, 1080], [1024, 768], [2560, 1600]],
            "oracle": "actual dirty redraw and RAM GOP upload compared pixel-for-pixel with full production compositor",
            "cases": ["main five-item left/right wrap including FirPE and gear", "tools three-item repeated FirPE wrap",
                      "rapid reversal and gear focus/default return", "page switch during motion", "snap spring tail",
                      "carousel/snap/gear terminal before budget", "no MiniRect corner visual",
                      "all disjoint regions composed before first Blt", "source coordinates/Delta/call bounds",
                      "Blt failure propagation", "input and wait error propagation", "pool canaries",
                      "valid EDID native priority and invalid EDID fallback", "2560x1600/1920x1200/1920x1080/1280x800 priority",
                      "Direct flag still uses GOP Blt"],
        },
        "compiler": str(args.zig.resolve()), "zigLibDir": str(args.zig_lib_dir.resolve()),
        "python": sys.executable,
    }
    exit_code = 1
    try:
        report["sourceAndTestSHA256"] = manifest(paths)
        report["assetSHA256"] = digest(args.assets)
        report["assetBytes"] = args.assets.stat().st_size
        for source in paths:
            target = run_dir / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        fixture = run_dir / "assets.bin"
        shutil.copyfile(args.assets, fixture)
        report["snapshotSHA256"] = {
            key: digest(run_dir / key) for key in report["sourceAndTestSHA256"]
        }
        if report["snapshotSHA256"] != report["sourceAndTestSHA256"] or digest(fixture) != report["assetSHA256"]:
            raise RuntimeError("source/fixture changed during isolated snapshot")
        env = os.environ.copy()
        for name in ("CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "OBJC_INCLUDE_PATH",
                     "INCLUDE", "LIB", "LIBPATH", "CL", "_CL_", "LINK"):
            env.pop(name, None)
        env["ZIG_LIB_DIR"] = str(args.zig_lib_dir.resolve())
        for name, relative in (("ZIG_GLOBAL_CACHE_DIR", "cache/global"),
                               ("ZIG_LOCAL_CACHE_DIR", "cache/local"),
                               ("TEMP", "temp"), ("TMP", "temp"), ("TMPDIR", "temp")):
            directory = run_dir / relative
            directory.mkdir(parents=True, exist_ok=True)
            env[name] = str(directory)
        report["isolatedEnvironment"] = {
            key: env[key] for key in ("ZIG_LIB_DIR", "ZIG_GLOBAL_CACHE_DIR", "ZIG_LOCAL_CACHE_DIR", "TEMP", "TMP", "TMPDIR")
        }
        binary = run_dir / "render_check.exe"
        command = [str(args.zig.resolve()), "cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                   "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                   str(run_dir / "native-tests/render_check.c"), "-o", str(binary)]
        report["compile"] = execute(command, run_dir, env, "compile", 300)
        if report["compile"]["returncode"] != 0:
            report["status"] = "COMPILE_FAILED"
        else:
            report["binarySHA256"] = digest(binary)
            report["execution"] = execute([str(binary), str(fixture)], run_dir, env, "execution", 180)
            lines = [line[7:] for line in report["execution"]["stdout"].splitlines() if line.startswith("RESULT ")]
            if lines:
                report["result"] = json.loads(lines[-1])
            passed = (report["execution"]["returncode"] == 0 and
                      report.get("result", {}).get("failures") == 0 and
                      report["result"].get("assertions", 0) > 0)
            report["status"] = "RAM_ONLY_RENDER_REGRESSION_PASSED" if passed else "RENDER_REGRESSION_FAILED"
            exit_code = 0 if passed else 1
        report["currentSourceAndTestSHA256"] = manifest(paths)
        report["sharedSourcesUnchangedDuringRun"] = (
            report["currentSourceAndTestSHA256"] == report["sourceAndTestSHA256"])
        if not report["sharedSourcesUnchangedDuringRun"]:
            report["sourceDrift"] = {key: {"tested": value, "current": report["currentSourceAndTestSHA256"].get(key)}
                                     for key, value in report["sourceAndTestSHA256"].items()
                                     if report["currentSourceAndTestSHA256"].get(key) != value}
    except Exception as exc:
        report["status"] = "RUNNER_ERROR"
        report["exception"] = repr(exc)
        print(report["exception"], file=sys.stderr, flush=True)
    finally:
        report["finishedAt"] = datetime.now().astimezone().isoformat()
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("REPORT " + str(report_path), flush=True)
        print("STATUS " + report["status"], flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
