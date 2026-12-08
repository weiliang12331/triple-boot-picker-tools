"""Actual GRUB wrapper integration test using private FAT32 + QEMU/OVMF.

Writes only beneath candidate/integration-tests. The production wrapper block is
copied byte-for-byte into an isolated config; OS dispatch functions are stubs.
No host disks, physical USB, NVRAM, network, OS payloads, or OS boots are used.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import time
import types
from argparse import ArgumentParser, Namespace

sys.dont_write_bytecode = True
ROOT = Path(r"D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-ring-ui-20261208-default-candidate")
HERE = Path(__file__).resolve().parent
RUNNER = ROOT / "tests" / "isolated_default_test.py"
RUNNER_SHA = "888187f55e5ab2b1ca5032b2069bc8365d29c7629ccb14b73d11534ecd1d1313"
CFG = ROOT / "stage" / "boot" / "grub" / "grub.cfg"
CFG_SHA = "eace79ea0a08aeb4aa32f12c6943718df41c54adaf9913aa0370ae1a328283f5"
PICKER = ROOT / "stage" / "EFI" / "TribootRing" / "Picker.efi"
PICKER_SHA = "f4c71cc7fe6568e5b257e5f7a3c9ffb5d38771f1791cf1a120aac7ae1de72a45"
ASSETS = ROOT / "stage" / "EFI" / "TribootRing" / "assets.bin"
ENV = ROOT / "stage" / "EFI" / "TribootRing" / "choice.env"
SNAP = ROOT / "tests" / "runs" / "20261208-104252-local-loader-snapshot-7d8639be" / "loader-root"
PROJECT = ROOT.parent
TOOLS = PROJECT / "usb-motion-ui-20261207" / "tools"
QEMU = TOOLS / "qemu-portable" / "qemu-system-x86_64.exe"
OVMF_CODE = TOOLS / "emulator-runtime-extra" / "OVMF_CODE_4M.fd"
OVMF_VARS = TOOLS / "emulator-runtime-extra" / "OVMF_VARS_4M.fd"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_helpers():
    if sha(RUNNER.read_bytes()) != RUNNER_SHA:
        raise RuntimeError("Pinned evidence runner changed; inspect before use")
    ns = {"__name__": "wrapper_test_reviewed_helpers", "__file__": str(RUNNER)}
    exec(compile(RUNNER.read_bytes(), str(RUNNER), "exec"), ns)
    # Redirect every helper output boundary to this new folder; do not run its main.
    ns["TESTS"] = HERE
    return ns


def inputs(h):
    expected = {"cfg": (CFG, CFG_SHA), "picker": (PICKER, PICKER_SHA)}
    for label, (path, digest) in expected.items():
        if sha(path.read_bytes()) != digest:
            raise RuntimeError(label + " hash differs from the reviewed candidate")
    args = Namespace(mode="grub", case="wrapper-integration", picker=PICKER,
                     assets=ASSETS, env=ENV, qemu=QEMU, ovmf_code=OVMF_CODE,
                     ovmf_vars=OVMF_VARS, grub=CFG, loader_root=SNAP,
                     boot_timeout=75, countdown_seconds=15)
    data, records = h["collect_sources"](args)
    return args, data, records


def make_guest(h, args, data, records, case, default):
    # Keep QEMU's screendump paths below Windows MAX_PATH.
    short = {"ctrl-enter-then-escape": "ce", "enter-windows-keeps-macos-default": "enter",
             "timeout-boots-macos": "timeout"}[case]
    run = h["new_run"]("grub-" + short)
    files = {
        "EFI/TribootRing/Picker.efi": data["picker"],
        "EFI/TribootRing/assets.bin": data["assets"],
        "EFI/TribootRing/choice.env": h["make_env"](choice="none", default=default),
    }
    files.update(data["loaders"])
    files["boot/grub/grub.cfg"] = data["instrumented_grub"]
    files["EFI/boot/grub.cfg"] = b"configfile /boot/grub/grub.cfg\n"
    fat = h["load_fat_helper"]()
    image = run / "isolated-fat32.img"
    fat_report = fat.build(image, files)
    # Match the synthetic FAT volume to the production search UUID 111F-3A1C.
    with image.open("r+b") as stream:
        for offset in (67, 6 * 512 + 67):
            stream.seek(offset)
            stream.write(struct.pack("<I", 0x111F3A1C))
        stream.flush()
        os.fsync(stream.fileno())
    variables = run / "private-OVMF-vars.fd"
    h["write_new"](variables, data["ovmf_vars"])
    guest = h["Guest"](args, run, image, variables, "qemu-grub")
    phase = {"run": str(run), "fat": fat_report, "imageSHA256": sha(image.read_bytes()),
             "instrumentedConfigSHA256": sha(data["instrumented_grub"]),
             "wrapperBlockSHA256": records["productionLaunchBlockSHA256"],
             "command": guest.command}
    return run, image, guest, phase, fat


def run_case(h, args, data, records, name):
    default = "windows" if name == "ctrl-enter-then-escape" else "macos"
    run, image, guest, phase, fat = make_guest(h, args, data, records, name, default)
    result = {"case": name, "status": "RUNNING", "phase": phase,
              "physicalUEFITest": False, "physicalBootOutcomeClaimed": False,
              "hostDrivesExposed": False, "networkExposed": False,
              "OSDispatchUsesStubs": True}
    try:
        visible = guest.wait_picker(args.boot_timeout)
        if not visible:
            raise AssertionError("Actual candidate picker did not render; inspect serial/screenshots")
        phase["pickerProbe"] = visible
        guest.qmp.shot(guest.phase / "picker-confirmed.png")
        if name == "ctrl-enter-then-escape":
            # Seed Windows, move to macOS, save with Ctrl+Enter, then ESC back to GRUB.
            guest.qmp.keys("right")
            guest.qmp.keys("ctrl", "ret")
            time.sleep(0.8)
            phase["afterCtrlEnterEnv"] = h["assert_env"](fat, image, "none", "macos")
            still_picker = h["picker_visible"](guest.qmp.shot(guest.phase / "after-ctrl-enter.png"))
            if not still_picker["rendered"]:
                raise AssertionError("Ctrl+Enter did not leave the picker active")
            serial = h["serial_text"](guest.serial)
            if "TEST_AFTER_WRAPPER" in serial or "TEST_DISPATCH=" in serial:
                raise AssertionError("Ctrl+Enter returned from EFI or dispatched")
            phase["pickerRemainedActiveAfterCtrlEnter"] = True
            guest.qmp.keys("esc")
            serial = guest.wait_return(15)
            phase["serialAfterEscape"] = serial
            h["check_serial"](serial, None, "macos")
            phase["envAfterEscape"] = h["assert_env"](fat, image, "none", "macos")
            guest.qmp.shot(guest.phase / "fallback-menu.png")
        elif name == "enter-windows-keeps-macos-default":
            # Saved default opens on macOS. Move to Windows and boot once.
            guest.qmp.keys("left")
            guest.qmp.keys("ret")
            serial = guest.wait_return(15)
            phase["serialAfterEnter"] = serial
            h["check_serial"](serial, "windows", "macos")
            phase["envAfterEnter"] = h["assert_env"](fat, image, "none", "macos")
        elif name == "timeout-boots-macos":
            # No input; use the actual compiled 15-second picker countdown.
            serial = guest.wait_return(35)
            phase["serialAfterTimeout"] = serial
            h["check_serial"](serial, "macos", "macos")
            phase["envAfterTimeout"] = h["assert_env"](fat, image, "none", "macos")
        else:
            raise ValueError(name)
        h["ensure_unchanged"](records)
        result["status"] = "PASSED_ISOLATED_ACTUAL_GRUB_WRAPPER"
    except BaseException as exc:
        result["status"] = "FAILED"
        result["error"] = repr(exc)
        result["serialTail"] = h["serial_text"](guest.serial)[-5000:]
        raise
    finally:
        guest.close()
        result["finishedAt"] = h["now"]()
        result["screenshotsSHA256"] = {
            str(p.relative_to(run)): sha(p.read_bytes()) for p in run.rglob("*.png")
        }
        h["write_new"](run / "report.json", (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    return result


def main():
    if HERE != ROOT / "integration-tests" or not HERE.is_dir():
        raise RuntimeError("Run only from the candidate integration-tests folder")
    parser = ArgumentParser()
    parser.add_argument("--case", choices=("ctrl-enter-then-escape", "enter-windows-keeps-macos-default", "timeout-boots-macos"),
                        default="enter-windows-keeps-macos-default")
    opts = parser.parse_args()
    h = load_helpers()
    args, data, records = inputs(h)
    prior_path = HERE / "summary.json"
    prior_bytes = prior_path.read_bytes()
    prior = json.loads(prior_bytes)
    aggregate = prior
    aggregate["cases"] = [case for case in prior["cases"] if case.get("case") != opts.case]
    try:
        aggregate["cases"].append(run_case(h, args, data, records, opts.case))
    except BaseException as exc:
        aggregate["cases"].append({"case": opts.case, "status": "FAILED", "error": repr(exc)})
    aggregate["rerunCase"] = opts.case
    aggregate["priorSummarySHA256"] = sha(prior_bytes)
    aggregate["finishedAt"] = h["now"]()
    aggregate["status"] = "PASSED" if all(c["status"].startswith("PASSED_") for c in aggregate["cases"]) else "FAILED"
    out = HERE / "summary-final-integration.json"
    h["write_new"](out, (json.dumps(aggregate, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps({"status": aggregate["status"], "summary": str(out), "rerunCase": opts.case,
                      "cases": [c["status"] for c in aggregate["cases"]]}, ensure_ascii=False))
    if aggregate["status"] != "PASSED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
