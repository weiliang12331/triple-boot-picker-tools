"""Local-only safety review of patch_usb.py; never import its real USB helpers.

All prepare/apply calls below execute source compiled into a mock module whose
identity, path, reads, writes and validation gate use a fresh TemporaryDirectory.
Even literal G:/ assertions are redirected to that local fixture. An audit hook
rejects file opens/mutations outside the active fixture; no real USB I/O occurs.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import uuid
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "patch_usb.py"
RUN_ROOT = Path(r"D:\DSH\triboot-snap-build-20261208")
SOURCE = SCRIPT.read_text(encoding="utf-8")
SOURCE_HASH = hashlib.sha256(SOURCE.encode("utf-8")).hexdigest()
REAL_REPLACE = os.replace
ACTIVE_ROOT: Path | None = None
AUDIT_EVENTS = 0
DENIED_EVENTS: list[str] = []


def safe_path(value) -> Path:
    if isinstance(value, int):
        raise RuntimeError("file descriptors are not fixture paths")
    path = Path(os.fsdecode(value)).resolve()
    if ACTIVE_ROOT is None or not path.is_relative_to(ACTIVE_ROOT):
        raise RuntimeError("I/O outside local fixture forbidden: " + str(path))
    if path.drive.upper() == "G:":
        raise RuntimeError("G: forbidden")
    return path


def audit(event, args):
    global AUDIT_EVENTS
    if ACTIVE_ROOT is None:
        return
    positions = {"open": (0,), "os.mkdir": (0,), "os.remove": (0,), "os.rmdir": (0,),
                 "os.scandir": (0,), "os.listdir": (0,), "os.rename": (0, 1)}.get(event)
    if positions is None:
        return
    for index in positions:
        if isinstance(args[index], int):
            continue
        try:
            safe_path(args[index])
        except RuntimeError as exc:
            DENIED_EVENTS.append(str(exc))
            raise
        AUDIT_EVENTS += 1


sys.addaudithook(audit)


class InjectedFailure(RuntimeError):
    pass


class Fixture:
    old = b"known-old-picker-local-fixture\x00" * 5
    new = b"known-new-picker-local-fixture\x00" * 9
    unknown = b"concurrent-unknown-picker-do-not-overwrite"

    def __init__(self, directory: Path, optimize=0):
        self.directory = directory
        self.usb = directory / "mock-volume"
        self.local = directory / "mock-project"
        self.writes: list[str] = []
        self.replaces: list[dict] = []
        self.identity_calls = 0
        self.identity_bad = False
        self.last_output = ""
        self.last_stderr = ""
        self.identity_info = {"DiskNumber": 2, "SerialNumber": "LOCAL-ONLY", "BusType": "MOCK",
                              "PartitionGuid": "LOCAL-ONLY", "VolumeSerial": "LOCAL-ONLY"}
        self.usb.mkdir(parents=True)
        self.local.mkdir()
        prepare_stub = types.ModuleType("prepare_usb")
        deploy_stub = types.ModuleType("deploy_usb")
        prepare_stub.identity = self.identity
        prepare_stub.usbpath = self.usbpath
        prepare_stub.write_new = self.write_new
        deploy_stub.read_bypass_cache = self.read
        deploy_stub.assert_identity_same = self.assert_identity_same
        module = types.ModuleType("local_patch_under_test")
        module.__file__ = str(self.local / "patch_usb.py")
        before_path = list(sys.path)
        before_bytecode = sys.dont_write_bytecode
        try:
            with patch.dict(sys.modules, {"prepare_usb": prepare_stub, "deploy_usb": deploy_stub}):
                exec(compile(SOURCE, str(SCRIPT), "exec", optimize=optimize), module.__dict__)
        finally:
            sys.path[:] = before_path
            sys.dont_write_bytecode = before_bytecode
        self.module = module
        # Functions retain real production logic. All external/local paths now
        # point into this fixture, including hard-coded G:/ comparison paths.
        module.Path = self.path_factory
        module.ROOT = self.local
        module.OLD = directory / "mock-old-project"
        module.BACKUP = self.local / "patch-backup"
        module.PLAN = self.local / "patch-plan.json"
        module.JOURNAL = self.local / "patch-journal.jsonl"
        module.RECEIPT = self.local / "patch-receipt.json"
        module.OLD_PICKER = module.sha(self.old)
        module.NEW_PICKER = module.sha(self.new)
        self.files = {
            module.TARGET: self.old,
            "EFI/TribootSnap/assets.bin": b"local-assets-only",
            "boot/grub/grub.cfg": b"local-grub-do-not-change",
            "md5sum.txt": b"local-checksum-without-picker-entry",
            module.ENV: (b"# GRUB Environment Block\ntriboot_choice=none\ntriboot_default=macos\n").ljust(1024, b"#"),
            "EFI/boot/bootx64.efi": b"unchanged-bootloader",
            "EFI/Microsoft/Boot/BCD": b"unchanged-bcd",
        }
        module.FIXED_FILES = {name: module.sha(self.files[name]) for name in module.FIXED_FILES}
        for name, data in self.files.items():
            self.seed(self.usbpath(name), data)
        self.seed(self.local / "stage" / module.TARGET, self.new)
        self.validation = {"pickerSHA256": module.NEW_PICKER, "sourcesSHA256": {"fixture.c": "local"}}
        module.validation_gate = lambda: self.validation
        self.initial = self.inventory()

    def path_factory(self, value=".", *parts):
        text = os.fsdecode(value).replace("\\", "/")
        if text.upper().startswith("G:/"):
            return self.usbpath(text[3:]).joinpath(*parts)
        return safe_path(Path(value, *parts))

    def usbpath(self, relative):
        text = str(relative).replace("\\", "/")
        if ":" in text or text.startswith("/") or ".." in Path(text).parts:
            raise RuntimeError("non-relative mock volume path")
        path = safe_path(self.usb / text)
        if not path.is_relative_to(self.usb):
            raise RuntimeError("mock volume escape")
        return path

    def seed(self, path, data):
        path = safe_path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def write_new(self, path, data):
        path = safe_path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if path.read_bytes() != data:
            raise RuntimeError("local readback mismatch")
        self.writes.append(str(path.relative_to(self.directory)))

    def read(self, path):
        return safe_path(path).read_bytes()

    def identity(self):
        self.identity_calls += 1
        if self.identity_bad:
            raise RuntimeError("injected mock identity change")
        return dict(self.identity_info)

    def assert_identity_same(self, info):
        current = self.identity()
        if current != info:
            raise RuntimeError("mock identity mismatch")
        return current

    def replace(self, src, dst):
        src, dst = safe_path(src), safe_path(dst)
        if src != self.usbpath(self.module.TEMP) or dst != self.usbpath(self.module.TARGET):
            raise RuntimeError("unexpected mock replacement target")
        self.replaces.append({"source": str(src.relative_to(self.directory)),
                              "target": str(dst.relative_to(self.directory)),
                              "newHash": self.module.sha(src.read_bytes())})
        REAL_REPLACE(src, dst)

    def inventory(self):
        return {p.relative_to(self.usb).as_posix(): p.read_bytes()
                for p in sorted(self.usb.rglob("*")) if p.is_file()}

    def target(self):
        return self.read(self.usbpath(self.module.TARGET))

    def journal(self):
        p = self.module.JOURNAL
        return [json.loads(line)["step"] for line in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def call(self, name):
        output = io.StringIO()
        errors = io.StringIO()
        with patch.object(os, "replace", self.replace), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            getattr(self.module, name)()
        self.last_output = output.getvalue()
        self.last_stderr = errors.getvalue()
        return self.last_output

    def expect_error(self, operation, kind, text=""):
        try:
            operation()
        except kind as exc:
            if text and text not in str(exc):
                raise AssertionError("wrong exception: " + repr(exc)) from exc
            return repr(exc)
        raise AssertionError("expected exception was not raised")

    def unchanged(self):
        assert self.inventory() == self.initial


def case_success(f):
    m = f.module
    f.call("prepare")
    f.unchanged()
    assert m.PLAN.exists() and not m.JOURNAL.exists()
    f.call("apply")
    assert f.target() == f.new
    final = f.inventory()
    assert final[m.ENV] == f.initial[m.ENV]
    for name, data in f.initial.items():
        if name != m.TARGET:
            assert final[name] == data
    assert final[m.USB_BACKUP] == f.old
    assert set(final) - set(f.initial) == {m.USB_BACKUP, m.USB_NOTE}
    assert m.RECEIPT.exists(), ("receipt missing", f.journal(), f.writes, f.last_output, f.inventory())
    receipt = json.loads(m.RECEIPT.read_text(encoding="utf-8"))
    assert receipt["newPickerSHA256"] == m.sha(f.target()) and f.journal()[-1] == "SUCCESS"
    before = (list(f.writes), list(f.replaces), f.inventory())
    f.expect_error(lambda: f.call("prepare"), AssertionError, "Prepare already exists")
    f.expect_error(lambda: f.call("apply"), AssertionError, "Patch already started")
    assert before == (f.writes, f.replaces, f.inventory())
    return {"replayRejected": True, "envPreserved": True, "replaceCount": len(f.replaces), "identityChecks": f.identity_calls}


def case_unknown_prepare(f):
    f.seed(f.usbpath(f.module.TARGET), f.unknown)
    before = f.inventory()
    f.expect_error(lambda: f.call("prepare"), AssertionError, "USB preimage differs")
    assert f.inventory() == before and not f.writes and not f.module.PLAN.exists()
    return {"unknownPreimageRejectedBeforeAnyWrite": True}


def case_unknown_replace(f):
    f.seed(f.usbpath(f.module.TARGET), f.unknown)
    before = f.inventory()
    f.expect_error(lambda: f.module.replace_picker(f.identity_info, f.new, f.module.OLD_PICKER),
                   AssertionError, "preimage differs")
    assert f.inventory() == before and not f.writes and not f.replaces
    return {"unknownReplacementRejected": True}


def case_protected_drift(f):
    f.call("prepare")
    f.seed(f.usbpath(f.module.ENV), b"concurrent-default-change".ljust(1024, b"#"))
    before = f.inventory()
    f.expect_error(lambda: f.call("apply"), AssertionError, "Protected USB files changed")
    assert f.inventory() == before and not f.replaces and not f.module.JOURNAL.exists()
    return {"changedEnvRejectedBeforeUSBWrite": True}


def case_bad_backup(f):
    f.call("prepare")
    f.seed(f.module.BACKUP / f.module.TARGET, b"corrupt-local-backup")
    before = f.inventory()
    f.expect_error(lambda: f.call("apply"), AssertionError)
    assert f.inventory() == before and not f.replaces
    return {"corruptLocalBackupRejected": True}


def case_wrong_plan(f):
    f.call("prepare")
    plan = json.loads(f.module.PLAN.read_text(encoding="utf-8"))
    plan["target"] = "EFI/boot/bootx64.efi"
    f.module.PLAN.write_text(json.dumps(plan), encoding="utf-8")
    before = f.inventory()
    f.expect_error(lambda: f.call("apply"), AssertionError)
    assert f.inventory() == before and not f.replaces
    return {"wrongTargetRejected": True}


def case_identity(f):
    f.call("prepare")
    f.identity_bad = True
    f.expect_error(lambda: f.call("apply"), RuntimeError, "identity change")
    f.unchanged()
    assert not f.module.JOURNAL.exists() and not f.replaces
    return {"identityChangeRejected": True}


def case_existing_temp(f):
    f.call("prepare")
    f.seed(f.usbpath(f.module.TEMP), b"prior-incomplete-attempt")
    before = f.inventory()
    f.expect_error(lambda: f.call("apply"), AssertionError)
    assert before == f.inventory() and not f.replaces and not f.module.JOURNAL.exists()
    return {"existingTempRejected": True}


def failure_branch(f, state):
    f.call("prepare")
    m = f.module
    original = m.replace_picker
    injected = False

    def replace(info, data, expected):
        nonlocal injected
        if not injected:
            injected = True
            if state != "old":
                original(info, data, expected)
            if state == "unknown":
                f.seed(f.usbpath(m.TARGET), f.unknown)
            raise InjectedFailure("after " + state)
        return original(info, data, expected)

    m.replace_picker = replace
    if state == "unknown":
        f.expect_error(lambda: f.call("apply"), RuntimeError, "Unknown current Picker")
        assert f.target() == f.unknown and len(f.replaces) == 1
        assert f.journal()[-1] == "ROLLBACK_REFUSED_UNKNOWN_CONCURRENT_CONTENT"
    else:
        f.expect_error(lambda: f.call("apply"), InjectedFailure, "after " + state)
        assert f.target() == f.old
        assert f.journal()[-1] == ("OLD_PICKER_ALREADY_PRESENT" if state == "old" else "OLD_PICKER_RESTORED")
        assert len(f.replaces) == (0 if state == "old" else 2)
    assert f.read(f.usbpath(m.ENV)) == f.initial[m.ENV] and not m.RECEIPT.exists()
    before = f.inventory()
    f.expect_error(lambda: f.call("apply"), AssertionError, "Patch already started")
    assert f.inventory() == before
    return {"failedState": state, "finalState": "unknown" if state == "unknown" else "old",
            "journalBranch": f.journal()[-1], "replayRejected": True, "replaceCount": len(f.replaces)}


def case_post_receipt_log_failure(f):
    f.call("prepare")
    original = f.module.log

    def log(step, **fields):
        if step == "SUCCESS":
            raise OSError("injected final success journal failure")
        return original(step, **fields)

    f.module.log = log
    f.call("apply")
    receipt = json.loads(f.module.RECEIPT.read_text(encoding="utf-8"))
    assert f.target() == f.new
    assert receipt["newPickerSHA256"] == f.module.sha(f.target())
    assert receipt["status"] == "USB_PICKER_PATCH_WRITTEN_UNBUFFERED_READBACK_VERIFIED"
    assert "Receipt is committed; final journal append failed" in f.last_stderr
    assert f.journal()[-1] == "PICKER_REPLACED"
    return {"finalLogFailureDoesNotRollback": True, "target": "new",
            "receiptMatchesTarget": True, "warningPrinted": True,
            "lastJournalStep": f.journal()[-1]}


def case_optimized_rejected(f):
    # Import just the updated script with optimized bytecode. Its explicit guard
    # must fire before sys.path edits or imports of any USB helper. No prepare or
    # apply function can become callable in this module.
    module = types.ModuleType("optimized_patch_probe")
    module.__file__ = str(f.local / "patch_usb.py")
    before_path = list(sys.path)
    before_bytecode = sys.dont_write_bytecode
    try:
        exec(compile(SOURCE, str(SCRIPT), "exec", optimize=1), module.__dict__)
    except RuntimeError as exc:
        assert "Optimized Python is forbidden" in str(exc)
    else:
        raise AssertionError("optimized module import was not blocked")
    assert list(sys.path) == before_path and sys.dont_write_bytecode == before_bytecode
    assert "prepare" not in module.__dict__ and "apply" not in module.__dict__
    assert f.identity_calls == 0 and not f.writes and not f.replaces
    assert f.inventory() == f.initial
    return {"optimizedImportRejectedBeforeHelpers": True, "identityCalls": f.identity_calls,
            "usbWrites": len(f.writes), "replaceCalls": len(f.replaces)}


def main():
    global ACTIVE_ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-root", type=Path, default=RUN_ROOT)
    args = parser.parse_args()
    run = args.report_root / ("patch-safety-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    rows = []
    cases = [("known-old-to-new-and-replay", case_success, 0),
             ("unknown-prepare-preimage", case_unknown_prepare, 0),
             ("unknown-replace-preimage", case_unknown_replace, 0),
             ("protected-env-drift", case_protected_drift, 0),
             ("corrupt-local-backup", case_bad_backup, 0),
             ("wrong-plan-target", case_wrong_plan, 0),
             ("identity-change", case_identity, 0),
             ("existing-temp", case_existing_temp, 0),
             ("failure-current-old", lambda f: failure_branch(f, "old"), 0),
             ("failure-current-new", lambda f: failure_branch(f, "new"), 0),
             ("failure-current-unknown", lambda f: failure_branch(f, "unknown"), 0),
             ("post-receipt-log-failure", case_post_receipt_log_failure, 0),
             ("optimized-mode-import-guard", case_optimized_rejected, 0)]
    for name, function, optimize in cases:
        started = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="local-", dir=run) as temporary:
            ACTIVE_ROOT = Path(temporary).resolve()
            try:
                fixture = Fixture(ACTIVE_ROOT, optimize=optimize)
                evidence = function(fixture)
                row = {"case": name, "status": "PASSED", "evidence": evidence}
            except BaseException as exc:
                row = {"case": name, "status": "FAILED", "exception": repr(exc)}
            finally:
                ACTIVE_ROOT = None
        row["durationSeconds"] = round(time.perf_counter() - started, 3)
        rows.append(row)
        print(row["status"], name, json.dumps(row.get("evidence", row.get("exception")), ensure_ascii=False), flush=True)
    report = {
        "observedAt": datetime.now().astimezone().isoformat(),
        "status": "LOCAL_MOCK_REGRESSION_PASSED" if all(r["status"] == "PASSED" for r in rows) else "TEST_FAILED",
        "patchSource": str(SCRIPT), "patchSHA256": SOURCE_HASH,
        "patchSHA256After": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
        "testSHA256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cases": rows, "caseCount": len(rows), "failedCases": sum(r["status"] == "FAILED" for r in rows),
        "scope": {"realPrepareOrApplyInvoked": False, "allOperationsInTemporaryDirectory": True,
                  "realUSBHelpersImported": False, "GDriveAccessed": False, "realFirmwareOrRawIO": False,
                  "productionModified": False, "validationGateMocked": True},
        "ioAudit": {"checkedEvents": AUDIT_EVENTS, "deniedEvents": DENIED_EVENTS},
        "findings": [row["evidence"] for row in rows if "finding" in row.get("evidence", {})],
    }
    path = run / "patch-safety-report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("REPORT", path, flush=True)
    return int(report["failedCases"] > 0 or bool(DENIED_EVENTS))


if __name__ == "__main__":
    raise SystemExit(main())
