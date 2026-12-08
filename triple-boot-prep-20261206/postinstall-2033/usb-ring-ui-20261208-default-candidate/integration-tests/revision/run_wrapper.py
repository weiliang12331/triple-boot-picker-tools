"""Fresh GRUB-wrapper integration matrix pinned to the Chinese/motion EFI.

Imports only the reviewed integration helper and runs in this new directory;
existing integration summaries are not overwritten. Every guest is private
OVMF + synthetic FAT, with OS dispatch stubbed to serial markers.
"""
from __future__ import annotations
import hashlib, json, sys
from datetime import datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
assert ROOT.name == "usb-ring-ui-20261208-default-candidate"
sys.path.insert(0, str(HERE.parent))
import run_wrapper as base
base.HERE = HERE
base.PICKER_SHA = "b7bcb334fdb5edba2d78c9f9b51243d4b773ac7251f06ec6b6f66ce6c23c7381"

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main() -> int:
    if HERE != ROOT / "integration-tests" / "revision":
        raise RuntimeError("Run only from the fresh candidate-local revision folder")
    h = base.load_helpers()
    # Preserve the reviewed input-boundary and hash checks, updating only the
    # allowed candidate EFI pin before the helper collects the local snapshot.
    if sha(base.CFG) != base.CFG_SHA:
        raise RuntimeError("Candidate GRUB config differs from the reviewed hash")
    if sha(base.PICKER) != base.PICKER_SHA:
        raise RuntimeError("Candidate Picker.efi differs from the reviewed hash")
    args, data, records = base.inputs(h)
    if "--preflight" in sys.argv:
        print(json.dumps({"status": "PREFLIGHT_PASSED_NO_QEMU", "candidatePickerSHA256": sha(base.PICKER),
                          "candidateConfigSHA256": sha(base.CFG),
                          "loaderRoot": str(base.SNAP), "inputCount": len(records)}, ensure_ascii=False))
        return 0
    started = datetime.now().astimezone().isoformat()
    results = []
    for name in ("ctrl-enter-then-escape", "enter-windows-keeps-macos-default", "timeout-boots-macos"):
        try:
            results.append(base.run_case(h, args, data, records, name))
        except BaseException as exc:
            results.append({"case": name, "status": "FAILED", "error": repr(exc),
                            "physicalUEFITest": False, "physicalBootOutcomeClaimed": False,
                            "OSDispatchUsesStubs": True})
    failed = [item for item in results if item.get("status") != "PASSED_ISOLATED_ACTUAL_GRUB_WRAPPER"]
    summary = {
        "status": "FAILED" if failed else "PASSED",
        "startedAt": started,
        "finishedAt": datetime.now().astimezone().isoformat(),
        "candidatePickerSHA256": sha(ROOT / "stage/EFI/TribootRing/Picker.efi"),
        "candidateConfigSHA256": sha(ROOT / "stage/boot/grub/grub.cfg"),
        "productionLaunchBlockSHA256": records["productionLaunchBlockSHA256"],
        "loaderRoot": str(base.SNAP),
        "cases": results,
        "caseCount": len(results),
        "failedCases": len(failed),
        "physicalUEFITest": False,
        "physicalBootOutcomeClaimed": False,
        "hostDrivesExposed": False,
        "networkExposed": False,
        "OSDispatchUsesStubs": True,
    }
    target = HERE / "summary.json"
    target.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": summary["status"], "summary": str(target),
                      "caseCount": len(results), "failedCases": len(failed),
                      "candidatePickerSHA256": summary["candidatePickerSHA256"]}, ensure_ascii=False), flush=True)
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
