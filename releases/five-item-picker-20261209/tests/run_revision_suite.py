"""Run the actual revised EFI cases serially with an immutable build pin.

This suite uses only candidate/tests synthetic FAT images, QEMU TCG, private
OVMF variables, and stubbed OS dispatch. No host drive, real USB, G:, or host
NVRAM is exposed. Reports are fresh under tests/runs/.
"""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from datetime import datetime
from pathlib import Path
sys.dont_write_bytecode = True
import candidate_qemu as h
ROOT = Path(__file__).resolve().parents[1]

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-sha256", required=True,
                        help="SHA256 explicitly approved after the owner stages the final EFI")
    args = parser.parse_args()
    expected = args.expected_sha256.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        parser.error("--expected-sha256 must be exactly 64 hexadecimal characters")
    h.ensure_dependencies()
    if sha(h.STAGED_EFI) != expected:
        raise RuntimeError("Staged EFI differs from the approved build; not running QEMU")
    cases = [
        ("main-cycle", "windows", "left", "legacy"),
        ("main-firpe", "macos", "left", "legacy"),
        ("main-gear-nav", "ubuntu", "left", "legacy"),
        ("main-ctrl-enter", "macos", "left", "firpe"),
        ("main-ctrl-enter", "macos", "right", "gear"),
        ("ctrl-enter", "windows", "left", "legacy"),
        ("ctrl-enter", "windows", "right", "legacy"),
        ("ctrl-enter", "macos", "left", "legacy"),
        ("ctrl-enter", "macos", "right", "legacy"),
        ("ctrl-enter", "ubuntu", "left", "legacy"),
        ("ctrl-enter", "ubuntu", "right", "legacy"),
        ("plain-enter", "macos", "left", "legacy"),
        ("reboot-timeout", "macos", "right", "legacy"),
        ("tools-cycle", "macos", "left", "legacy"),
        ("tools-enter", "windows", "left", "install"),
        ("tools-enter", "macos", "left", "safe"),
        ("tools-enter", "ubuntu", "left", "firpe"),
        ("tools-ctrl-enter", "macos", "left", "install"),
        ("tools-ctrl-enter", "macos", "left", "safe"),
        ("tools-ctrl-enter", "macos", "right", "firpe"),
        ("fallback", "windows", "left", "legacy"),
        ("fallback", "windows", "left", "invalid-default"),
        ("malformed", "macos", "left", "legacy"),
        ("readonly", "macos", "left", "legacy"),
    ]
    started = datetime.now().astimezone().isoformat()
    results = []
    for case, choice, ctrl, variant in cases:
        try:
            if h.sha_file(h.STAGED_EFI) != expected:
                raise RuntimeError("Owner-approved stage binary changed during suite")
            report = h.run_single_case(case, choice, ctrl, variant)
            results.append({"case": case, "choice": choice, "ctrl": ctrl,
                            "variant": variant, "status": report.get("status"),
                            "report": str(Path(report["run"]) / "report.json")})
        except Exception as exc:
            results.append({"case": case, "choice": choice, "ctrl": ctrl,
                            "variant": variant, "status": "FAILED", "error": repr(exc)})
    failed = [item for item in results if not str(item["status"]).endswith("PASSED") and item["status"] != "CANDIDATE_QEMU_CAROUSEL_GIF_CAPTURED_NOT_PHYSICAL"]
    outdir = h.safe_path(ROOT / "tests" / "runs" / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-revision-suite"),
                         output=True, directory=True, must_exist=False)
    outdir.mkdir(parents=True, exist_ok=False)
    report = {"status": "PASSED" if not failed else "FAILED", "startedAt": started,
              "finishedAt": datetime.now().astimezone().isoformat(), "cases": results,
              "caseCount": len(results), "failedCases": len(failed),
              "candidateBinarySHA256": sha(h.STAGED_EFI),
              "candidateSourceSHA256": h.candidate_source_hashes(),
              "physicalUEFITest": False, "physicalHardwareFPSMeasured": False,
              "hostDrivesExposed": False, "rawDisksExposed": False,
              "usbDeviceAccessed": False, "networkExposed": False,
              "OSDispatchUsesStubs": True}
    target = outdir / "report.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "suiteReport": str(target),
                      "caseCount": len(results), "failedCases": len(failed),
                      "candidateBinarySHA256": report["candidateBinarySHA256"]}, ensure_ascii=False), flush=True)
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
