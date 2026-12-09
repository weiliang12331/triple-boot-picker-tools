"""Actual GRUB->Snap EFI wrapper; private FAT/OVMF, all OS dispatch stubbed.
No physical USB, host drives, raw disks, host NVRAM or network are exposed.
"""
from pathlib import Path
import argparse, hashlib, json, os, re, struct, sys, time, uuid
sys.dont_write_bytecode = True
import candidate_qemu as q
ROOT = Path(__file__).resolve().parents[1]
STAGE = q.safe_path(Path(os.environ.get("SNAP_VERIFY_STAGE", str(ROOT / "stage"))), directory=True)
assert STAGE.resolve().is_relative_to(ROOT), "Only local task snapshots may be tested"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--expected-picker-sha256", required=True)
args = parser.parse_args()
expected = args.expected_picker_sha256.lower()
if not re.fullmatch(r"[0-9a-f]{64}", expected):
    parser.error("Expected Picker SHA256 must be 64 hexadecimal characters")
q.ensure_dependencies()
if q.sha_file(STAGE / "EFI/TribootSnap/Picker.efi") != expected:
    raise RuntimeError("Stage hash differs from owner-approved build; no QEMU started")
OLD = Path(r"D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033\usb-ring-ui-20261208-default-candidate")
LOADERS = q.safe_path(OLD / "tests/runs/20261208-104252-local-loader-snapshot-7d8639be/loader-root", directory=True)
OUT = q.safe_path(q.TEST_OUTPUT_ROOT / ("grub-" + time.strftime("%H%M%S") + "-" + uuid.uuid4().hex[:6]), output=True, directory=True, must_exist=False)
OUT.mkdir(parents=True, exist_ok=False)
def sha(data): return hashlib.sha256(data).hexdigest()
def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
source = (STAGE / "boot/grub/grub.cfg").read_text(encoding="utf-8")
start, end = "# BEGIN TRIBOOT MOTION LAUNCH WRAPPER", "# END TRIBOOT MOTION LAUNCH WRAPPER"
assert source.count(start) == source.count(end) == 1
prefix, rest = source.split(start)
block, tail = rest.split(end)
block = start + block + end + "\n"
stubs = ""
for choice in ("windows", "macos", "ubuntu", "install", "safe", "firpe", "firmware"):
    stubs += f"function triboot_dispatch_{choice} {{\n terminal_output console serial\n echo TEST_DISPATCH={choice}\n}}\n"
config = ("set prefix=($root)/boot/grub\ninsmod serial\nserial --unit=0 --speed=115200\n"
          "terminal_output console serial\necho TEST_CONFIG_STARTED\n" + prefix + stubs + block +
          "\nterminal_output console serial\necho TEST_AFTER_WRAPPER\necho TEST_READY=$triboot_dispatch_ready\n"
          "echo TEST_DEFAULT=$triboot_default\necho TEST_MENU_DEFAULT=$default\necho TEST_REPORT_DONE\n"
          'set timeout=-1\nmenuentry "Isolated verification finished" { echo No_OS_payload; sleep 3600; }\n').encode()
(OUT / "instrumented-grub.cfg").write_bytes(config)
loaders, loader_hashes = {}, {}
for p in sorted(LOADERS.rglob("*")):
    if p.is_file():
        rel = p.relative_to(LOADERS).as_posix()
        loaders[rel] = q.safe_path(p).read_bytes()
        loader_hashes[rel] = sha(loaders[rel])
report = {"status": "RUNNING", "sourceRoot": str(STAGE), "run": str(OUT),
          "sourceConfigSHA256": sha(source.encode()), "wrapperSHA256": sha(block.encode()),
          "instrumentedConfigSHA256": sha(config), "pickerSHA256": expected,
          "candidateSourceSHA256": q.candidate_source_hashes(), "loaderSnapshotSHA256": loader_hashes,
          "hostDisksExposed": False, "rawDisksExposed": False, "usbDeviceAccessed": False,
          "networkExposed": False, "physicalUEFITest": False, "OSDispatchUsesStubs": True, "cases": []}
def serial(session): return q.serial_text(session)
def wait_marker(session, marker, timeout=35):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        text = serial(session)
        if marker in text: return text
        time.sleep(.1)
    raise AssertionError("Missing " + marker + ": " + serial(session)[-4000:])
def env(image): return q.parse_env(q.read_fat_file(image, "EFI/TribootSnap/choice.env"))
try:
    for case in ("save-escape", "enter-windows", "timeout-ubuntu", "tools-firpe", "main-firpe"):
        if q.sha_file(STAGE / "EFI/TribootSnap/Picker.efi") != expected:
            raise RuntimeError("Approved EFI changed during GRUB suite")
        run = OUT / case
        run.mkdir(exist_ok=False)
        default = "macos" if case == "enter-windows" else ("ubuntu" if case == "timeout-ubuntu" else "windows")
        files = dict(loaders)
        for name in ("Picker.efi", "assets.bin"):
            files["EFI/TribootSnap/" + name] = (STAGE / "EFI/TribootSnap" / name).read_bytes()
        files["EFI/TribootSnap/choice.env"] = q.env_block("none", default)
        files["boot/grub/grub.cfg"] = config
        files["EFI/boot/grub.cfg"] = b"configfile /boot/grub/grub.cfg\n"
        image = run / "guest.img"
        receipt = q.build_fat_image(image, files)
        with image.open("r+b") as stream:
            for offset in (67, 6 * 512 + 67):
                stream.seek(offset); stream.write(struct.pack("<I", 0x111F3A1C))
            stream.flush(); os.fsync(stream.fileno())
        assert sha(q.read_fat_file(image, "EFI/TribootSnap/Picker.efi")) == expected
        session = run / "session"
        proc = mp = None
        result = {"case": case, "status": "RUNNING", "syntheticFAT": receipt,
                  "imageSHA256Before": q.sha_file(image), "inputDefault": default}
        report["cases"].append(result)
        try:
            proc, mp, variables, command = q.launch_machine(session, image)
            result["command"] = command
            ready, probe = q.wait_for_picker(mp, proc, session, 75)
            result.update(picker=probe, firstPickerFrame=str(ready))
            if case == "main-firpe":
                for _ in range(3):
                    mp.key("right"); time.sleep(.45)
                result["focusFrame"] = str(mp.screenshot(session / "main-firpe-focus.png"))
                mp.key("ret"); text = wait_marker(session, "TEST_REPORT_DONE")
                assert "TEST_DISPATCH=firpe" in text and "TEST_DEFAULT=windows" in text, text[-2000:]
                result["mainFirPEIndex"] = 3
            elif case == "save-escape":
                mp.key("right"); time.sleep(.55); mp.combo("left"); time.sleep(.7)
                still = mp.screenshot(session / "after-save.png")
                assert q.picker_probe(still)["pickerHeuristic"]
                saved = env(image)
                assert saved["choice"] == "none" and saved["default"] == "macos", saved
                assert "TEST_AFTER_WRAPPER" not in serial(session)
                result.update(savedEnvWhilePicker=saved, saveFeedbackFrame=str(still))
                mp.key("esc"); text = wait_marker(session, "TEST_REPORT_DONE")
                assert "TEST_DISPATCH=" not in text and "TEST_DEFAULT=macos" in text, text[-2000:]
            elif case == "enter-windows":
                mp.key("left"); time.sleep(.65)
                result["focusFrame"] = str(mp.screenshot(session / "windows-one-shot-focus.png"))
                mp.key("ret"); text = wait_marker(session, "TEST_REPORT_DONE")
                assert "TEST_DISPATCH=windows" in text and "TEST_DEFAULT=macos" in text, text[-2000:]
            elif case == "timeout-ubuntu":
                before = time.monotonic()
                text = wait_marker(session, "TEST_REPORT_DONE", 40)
                result["waitAfterPickerSeconds"] = round(time.monotonic() - before, 3)
                assert "TEST_DISPATCH=ubuntu" in text and "TEST_DEFAULT=ubuntu" in text, text[-2000:]
            else:
                mp.key("down"); time.sleep(.45); mp.key("ret"); time.sleep(.5)
                mp.key("right"); time.sleep(.45); mp.key("right"); time.sleep(.6)
                result["focusFrame"] = str(mp.screenshot(session / "tools-firpe-index-2.png"))
                mp.key("ret"); text = wait_marker(session, "TEST_REPORT_DONE")
                assert "TEST_DISPATCH=firpe" in text, text[-2000:]
                result["toolFirPEIndex"] = 2
            final = env(image)
            assert final["choice"] == "none", final
            assert "syntax error" not in text and "Incorrect command" not in text, text[-2000:]
            result.update(status="PASSED", envAfter=final, serial=text[-8000:],
                          finalFrame=str(mp.screenshot(session / "stub-dispatch-complete.png")))
        except BaseException as exc:
            result.update(status="FAILED", error=repr(exc), serial=serial(session)[-8000:])
            raise
        finally:
            q.stop_machine(proc, mp)
            result["qemuStopped"] = proc is None or proc.poll() is not None
            result["screenshotsSHA256"] = {str(p.relative_to(run)): q.sha_file(p) for p in sorted(run.rglob("*.png"))}
            write_json(run / "report.json", result)
        print(case + " PASSED", flush=True)
    report["status"] = "PASSED"
except BaseException as exc:
    report.update(status="FAILED", error=repr(exc))
    raise
finally:
    report["caseCount"] = len(report["cases"])
    report["passedCases"] = sum(item["status"] == "PASSED" for item in report["cases"])
    write_json(OUT / "report.json", report)
    print(json.dumps({"status": report["status"], "report": str(OUT / "report.json"),
                      "caseCount": report["caseCount"], "passedCases": report["passedCases"]}, ensure_ascii=False), flush=True)
