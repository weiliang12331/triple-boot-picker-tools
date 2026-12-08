"""Run a bounded direct-EFI QEMU matrix and record a suite index.

Only candidate/tests and candidate/test-results are writable. No host volume,
raw disk, USB device, OS payload, or host NVRAM is accessed.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
import candidate_qemu as h


def main():
    h.ensure_dependencies()
    cases = [
        ("ctrl-enter", "windows", "left", "legacy"),
        ("ctrl-enter", "windows", "right", "legacy"),
        ("ctrl-enter", "macos", "left", "legacy"),
        ("ctrl-enter", "macos", "right", "legacy"),
        ("ctrl-enter", "ubuntu", "left", "legacy"),
        ("ctrl-enter", "ubuntu", "right", "legacy"),
        ("plain-enter", "macos", "left", "legacy"),
        ("reboot-timeout", "macos", "right", "legacy"),
        ("tools-ctrl-enter", "macos", "left", "install"),
        ("fallback", "windows", "left", "legacy"),
        ("fallback", "windows", "left", "invalid-default"),
        ("malformed", "macos", "left", "legacy"),
        ("readonly", "macos", "left", "legacy"),
        ("motion-gif", "macos", "left", "legacy"),
    ]
    started = datetime.now().astimezone().isoformat()
    summaries = []
    for case, choice, ctrl, variant in cases:
        try:
            report = h.run_single_case(case, choice, ctrl, variant)
            summaries.append({"case": case, "choice": choice, "ctrl": ctrl, "variant": variant,
                              "status": report["status"], "report": str(Path(report["run"]) / "report.json")})
        except Exception as exc:
            summaries.append({"case": case, "choice": choice, "ctrl": ctrl, "variant": variant,
                              "status": "FAILED", "error": repr(exc)})
    failed = [item for item in summaries if item["status"] == "FAILED"]
    suite = {"status": "CANDIDATE_DIRECT_QEMU_SUITE_PASSED" if not failed else "CANDIDATE_DIRECT_QEMU_SUITE_FAILED",
             "startedAt": started, "finishedAt": datetime.now().astimezone().isoformat(),
             "cases": summaries, "caseCount": len(summaries), "failedCases": len(failed),
             "candidateBinarySHA256": h.sha_file(h.STAGED_EFI),
             "candidateAssetSHA256": h.sha_file(h.STAGED_ASSETS),
             "candidateSourceSHA256": h.candidate_source_hashes(),
             "physicalUEFITest": False, "hostDrivesExposed": False, "networkExposed": False}
    run = h.make_run("suite", "all", None)
    path = run / "report.json"
    path.write_text(json.dumps(suite, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": suite["status"], "suiteReport": str(path), "failedCases": len(failed)}, ensure_ascii=False), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
