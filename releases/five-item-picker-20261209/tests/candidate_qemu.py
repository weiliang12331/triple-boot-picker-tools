"""Isolated QEMU tests for the undeployed Ring default candidate.

This runner creates a disposable FAT32 image containing only the candidate EFI,
assets, and an input choice.env.  It uses the existing sibling QEMU/OVMF files,
with no host disks, raw volumes, USB devices, or network attached.  The tests
exercise the real candidate EFI and capture QEMU framebuffer images.  and all generated files stay below the explicitly approved ASCII test-output root.

The runner deliberately does not import or execute verify_ring.py (or any other
released test script that reads G:).  A physical UEFI boot and hardware frame
rate are outside the claims made by this file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[1]
RELEASE = Path('D:\\Administrator\\MyDocuments\\deepseek-harness\\default-workspace\\triple-boot-prep-20261206\\postinstall-2033\\usb-motion-ui-20261207')
TOOLS = RELEASE / "tools"
QEMU = TOOLS / "qemu-portable" / "qemu-system-x86_64.exe"
OVMF_CODE = TOOLS / "emulator-runtime-extra" / "OVMF_CODE_4M.fd"
OVMF_VARS = TOOLS / "emulator-runtime-extra" / "OVMF_VARS_4M.fd"
STAGED_EFI = ROOT / "stage" / "EFI" / "TribootSnap" / "Picker.efi"
STAGED_ASSETS = ROOT / "stage" / "EFI" / "TribootSnap" / "assets.bin"
STAGED_ENV = ROOT / "stage" / "EFI" / "TribootSnap" / "choice.env"

# Reuse only the deterministic local FAT writer.  This module has no drive or
# USB discovery and never touches G:.  The QMP implementation below is local
# to this candidate runner so key combinations are explicit.
sys.dont_write_bytecode = True
from isolated_default_test import safe_path, load_fat_helper, TEST_OUTPUT_ROOT
_fat_helper = load_fat_helper()

def build_fat_image(path, files):
    return _fat_helper.build(safe_path(path, output=True, must_exist=False), files)

def read_fat_file(path, relative):
    # FAT images are newly created test outputs; permit only the approved
    # candidate/tests and explicit ASCII output roots here.
    return _fat_helper.read_file(safe_path(path, output=True), relative)

HEADER = b"# GRUB Environment Block\n"
ENV_SIZE = 1024
# CHOICES is deliberately the persistent-default whitelist: only these three
# operating systems may be written to triboot_default.  The visible main page
# has two additional non-persistent entries (FirPE and the gear/tools tile).
CHOICES = ("windows", "macos", "ubuntu")
# Target menu contract: main indices 0..4 are Windows/macOS/Ubuntu/FirPE/gear.
# The tools page has three one-shot choices; only CHOICES may be persisted as default.
TOOLS_CHOICES = ("install", "safe", "firpe")
MAIN_CHOICES = CHOICES + ("firpe", "gear")
ALL_CHOICES = CHOICES + ("none",) + TOOLS_CHOICES
MAIN_TILE_LOGICAL_X = (160, 400, 640, 880, 1120)
PREFERRED_MODES = ((2560, 1600), (1920, 1200), (1920, 1080), (1280, 800))


class TestFailure(RuntimeError):
    """An expected test assertion or isolated-machine failure."""


def now() -> str:
    return datetime.now().astimezone().isoformat()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def candidate_source_hashes() -> Dict[str, str]:
    source = ROOT / "src"
    result: Dict[str, str] = {}
    if source.is_dir():
        for path in sorted(source.rglob("*")):
            if path.is_file():
                result[path.relative_to(source).as_posix()] = sha_file(path)
    return result


def ensure_dependencies() -> None:
    required = (QEMU, OVMF_CODE, OVMF_VARS, STAGED_EFI, STAGED_ASSETS, STAGED_ENV)
    for path in required:
        safe_path(path)
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise TestFailure(
            "Candidate build is not ready; missing local inputs: " + ", ".join(missing)
        )
    if STAGED_EFI.stat().st_size < 4096:
        raise TestFailure("Candidate Picker.efi is unexpectedly small")
    if STAGED_ASSETS.stat().st_size < 216:
        raise TestFailure("Candidate assets.bin is unexpectedly small")
    if STAGED_ENV.stat().st_size != ENV_SIZE:
        raise TestFailure("Candidate choice.env must be exactly 1024 bytes")


def env_block(choice: str = "none", default: Optional[str] = "windows") -> bytes:
    """Build one strict local GRUB env block for a FAT test image."""
    if choice not in ALL_CHOICES:
        raise ValueError(f"Unsupported test choice: {choice}")
    if default is not None and default not in CHOICES:
        raise ValueError(f"Unsupported default: {default}")
    data = HEADER + f"triboot_choice={choice}\n".encode("ascii")
    if default is not None:
        data += f"triboot_default={default}\n".encode("ascii")
    if len(data) >= ENV_SIZE:
        raise ValueError("Environment data is too long")
    return data + b"#" * (ENV_SIZE - len(data))


def parse_env(data: bytes) -> Dict[str, Any]:
    """Small strict observer for report assertions; candidate parser is separate."""
    result: Dict[str, Any] = {
        "bytes": len(data),
        "sha256": sha_bytes(data),
        "header": data.startswith(HEADER),
        "choice": None,
        "default": None,
        "trailingPadding": False,
    }
    if len(data) != ENV_SIZE or not data.startswith(HEADER):
        return result
    body = data[len(HEADER) :]
    marker = body.find(b"#")
    if marker < 0:
        marker = len(body)
    lines = body[:marker].splitlines()
    for line in lines:
        if line.startswith(b"triboot_choice="):
            result["choice"] = line[len(b"triboot_choice=") :].decode("ascii", "replace")
        elif line.startswith(b"triboot_default="):
            result["default"] = line[len(b"triboot_default=") :].decode("ascii", "replace")
        elif line:
            result.setdefault("unknownLines", []).append(line.decode("ascii", "replace"))
    result["trailingPadding"] = all(value == 35 for value in body[marker:])
    result["strictShape"] = (
        result["choice"] in ALL_CHOICES
        and (result["default"] is None or result["default"] in CHOICES)
        and result["trailingPadding"]
    )
    return result


def staged_baseline() -> bytes:
    """Require and use the candidate's staged choice.env as the normal input."""
    data = STAGED_ENV.read_bytes()
    parsed = parse_env(data)
    if not parsed.get("strictShape") or parsed.get("choice") != "none":
        raise TestFailure(
            "Candidate staged choice.env must contain strict triboot_choice=none; "
            f"observed {parsed}"
        )
    return data


class QMP:
    """Minimal synchronous QMP client with screenshots and key combinations."""

    def __init__(self, port: int, process: subprocess.Popen, timeout: float = 30.0):
        deadline = time.monotonic() + timeout
        while True:
            if process.poll() is not None:
                raise TestFailure("QEMU exited before QMP connected")
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        self.sock.settimeout(30)
        self.file = self.sock.makefile("rwb", buffering=0)
        greeting = self.recv()
        if "QMP" not in greeting:
            raise TestFailure("QMP greeting missing")
        self.call("qmp_capabilities")

    def recv(self) -> Dict[str, Any]:
        line = self.file.readline()
        if not line:
            raise TestFailure("QMP socket closed")
        return json.loads(line)

    def call(self, execute: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        ident = uuid.uuid4().hex
        request: Dict[str, Any] = {"execute": execute, "id": ident}
        if arguments is not None:
            request["arguments"] = arguments
        self.file.write((json.dumps(request) + "\n").encode("ascii"))
        while True:
            result = self.recv()
            if result.get("id") != ident:
                continue
            if "error" in result:
                raise TestFailure(f"QMP {execute} failed: {result['error']}")
            return result.get("return")

    def key(self, qcode: str) -> None:
        self.call(
            "send-key",
            {"keys": [{"type": "qcode", "data": qcode}], "hold-time": 30},
        )

    def combo(self, ctrl_side: str) -> None:
        if ctrl_side not in ("left", "right"):
            raise ValueError(ctrl_side)
        ctrl = "ctrl" if ctrl_side == "left" else "ctrl_r"
        # QMP presses the listed keys as one chord and releases them together.
        self.call(
            "send-key",
            {
                "keys": [
                    {"type": "qcode", "data": ctrl},
                    {"type": "qcode", "data": "ret"},
                ],
                "hold-time": 50,
            },
        )

    def screenshot(self, path: Path) -> Path:
        path = safe_path(path.with_suffix(".png"), output=True, must_exist=False)
        ppm = safe_path(path.with_suffix(".ppm"), output=True, must_exist=False)
        self.call("screendump", {"filename": str(ppm)})
        with Image.open(ppm) as image:
            image.convert("RGB").save(path)
        try:
            ppm.unlink()
        except FileNotFoundError:
            pass
        return path

    def close(self) -> None:
        try:
            self.file.close()
        finally:
            self.sock.close()


def serial_text(session: Path) -> str:
    log = session / "serial.log"
    return log.read_text("utf-8", errors="replace") if log.exists() else ""


def picker_probe(path: Path) -> Dict[str, Any]:
    """Observe the five main-page tiles and a white logo, excluding OVMF splash."""
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        width, height = rgb.size
        scale = min(width / 1280, height / 800)
        ox, oy = width / 2 - 640 * scale, height / 2 - 400 * scale
        counts = []
        for logical_x in MAIN_TILE_LOGICAL_X:
            x, y, radius = int(ox + logical_x * scale), int(oy + 360 * scale), max(1, int(63 * scale))
            crop = rgb.crop((x-radius, y-radius, x+radius, y+radius))
            counts.append(sum(max(p)-min(p) > 12 and max(p) > 25 for p in crop.getdata()))
        # The center logo remains on the central tile at rest; during motion this
        # probe is only a readiness heuristic, not an OCR or tile identity claim.
        x, y, radius = int(ox + 640 * scale), int(oy + 360 * scale), max(1, int(44 * scale))
        logo = rgb.crop((x-radius, y-radius, x+radius, y+radius))
        white = sum(min(p) > 165 and max(p)-min(p) < 65 for p in logo.getdata())
        return {
            "size": [width, height], "scale": scale,
            "coloredTilePixels": counts, "centerLogoPixels": white,
            "pickerHeuristic": min(counts) > 100*scale*scale and white > 100*scale*scale,
        }


def wait_for_picker(qmp: QMP, process: subprocess.Popen, session: Path,
                    timeout: float = 55.0) -> Tuple[Path, Dict[str, Any]]:
    observations: List[Dict[str, Any]] = []
    start = time.monotonic()
    last: Optional[Path] = None
    deadline = start + timeout
    index = 0
    consecutive = 0
    while time.monotonic() < deadline:
        if "TBUI_EXIT" in serial_text(session):
            break
        try:
            shot = qmp.screenshot(session / f"boot-{index:03}.png")
        except Exception:
            if process.poll() is not None:
                break
            raise
        probe = picker_probe(shot)
        if index < 10 or index % 10 == 0:
            observations.append({"frame": index, **probe})
        last = shot
        consecutive = consecutive + 1 if probe["pickerHeuristic"] else 0
        if consecutive >= 2:
            time.sleep(0.4)  # let the full first presentation/status ornament settle
            shot = qmp.screenshot(session / "picker-ready.png")
            probe = picker_probe(shot)
            if not probe["pickerHeuristic"]:
                consecutive = 0
                index += 1
                continue
            (session / "boot-observations.json").write_text(
                json.dumps(observations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            return shot, {"observations": observations, "probe": probe,
                          "consecutiveReadyFrames": consecutive,
                          "bootObservedSeconds": round(time.monotonic() - start, 3)}
        index += 1
        time.sleep(0.15)
    text = serial_text(session)
    raise TestFailure(
        "Candidate picker framebuffer was not observed; "
        f"last={last}; observations={observations}; serial={text[:1200]!r}"
    )


def wait_for_exit(session: Path, timeout: float = 8.0) -> Tuple[str, float]:
    start = time.monotonic()
    deadline = start + timeout
    while time.monotonic() < deadline:
        text = serial_text(session)
        if "TBUI_EXIT" in text:
            return text, time.monotonic() - start
        time.sleep(0.05)
    return serial_text(session), time.monotonic() - start


def diagnostics(text: str) -> Dict[str, Any]:
    def line_values(name: str, count: int) -> Optional[List[int]]:
        found = re.findall(rf"^{name}(?:[ \t]+(\d+)){{{count}}}[ \t]*$", text, re.MULTILINE)
        if not found:
            return None
        # The repeated capture group returns only its last item in Python; use a
        # second parse against the complete line to retain every numeric field.
        lines = [line for line in text.splitlines() if line.startswith(name + " ")]
        if not lines:
            return None
        numbers = re.findall(r"\d+", lines[-1][len(name):])
        return [int(item) for item in numbers] if len(numbers) == count else None

    default = line_values("TBUI_DEFAULT", 4)
    selection = line_values("TBUI_SELECTION", 2)
    mode = line_values("TBUI_MODE", 6)
    gop = line_values("TBUI_GOP", 2)
    edid = line_values("TBUI_EDID", 2)
    exit_line = line_values("TBUI_EXIT", 1)
    carousel = []
    for line in text.splitlines():
        if line.startswith("TBUI_CAROUSEL "):
            numbers = re.findall(r"\d+", line[len("TBUI_CAROUSEL"):])
            if len(numbers) == 2:
                carousel.append([int(numbers[0]), int(numbers[1])])
    return {"default": default, "selection": selection, "mode": mode,
            "gop": gop, "edid": edid, "carousel": carousel,
            "exit": exit_line[0] if exit_line else None,
            "hasExit": "TBUI_EXIT" in text,
            "rawTail": text[-3000:]}


def image_difference(a: Path, b: Path) -> Dict[str, float]:
    with Image.open(a) as first, Image.open(b) as second:
        left = first.convert("RGB")
        right = second.convert("RGB")
        if left.size != right.size:
            raise TestFailure(f"Framebuffer mode changed from {left.size} to {right.size}")
        diff = ImageChops.difference(left, right)
        stat = ImageStat.Stat(diff)
        changed = sum(1 for value in diff.getdata() if max(value) > 5)
        return {"meanAbsRGB": round(sum(stat.mean) / 3.0, 5),
                "changedPixels": changed,
                "pixels": left.width * left.height}


def parse_diagnostic_or_fail(text: str, label: str) -> Dict[str, Any]:
    parsed = diagnostics(text)
    if not parsed["hasExit"]:
        raise TestFailure(f"{label}: candidate did not emit TBUI_EXIT; serial={text[-1500:]!r}")
    if parsed["default"] is None:
        raise TestFailure(f"{label}: missing TBUI_DEFAULT diagnostic")
    if parsed["selection"] is None:
        raise TestFailure(f"{label}: missing TBUI_SELECTION diagnostic")
    if parsed["mode"] is None:
        raise TestFailure(f"{label}: missing TBUI_MODE diagnostic")
    return parsed


def launch_machine(session: Path, image: Path, read_only: bool = False,
                   qemu_cwd: Optional[Path] = None) -> Tuple[subprocess.Popen, QMP, Any, List[str]]:
    session = safe_path(session, output=True, directory=True, must_exist=False)
    image = safe_path(image, output=True)
    for dependency in (QEMU, OVMF_CODE, OVMF_VARS):
        safe_path(dependency)
    session.mkdir(parents=True, exist_ok=False)
    variables = safe_path(session / "OVMF_VARS.fd", output=True, must_exist=False)
    with variables.open("xb") as output:
        output.write(OVMF_VARS.read_bytes())
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    drive = f"if=none,id=stick,format=raw,file={image}"
    if read_only:
        drive += ",readonly=on"
    command = [
        str(QEMU), "-machine", "q35,accel=tcg", "-m", "512", "-smp", "1",
        "-nodefaults", "-device", "qemu-xhci", "-device", "usb-kbd",
        "-device", "VGA,xres=1280,yres=800,vgamem_mb=64",
        "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={OVMF_CODE}",
        "-drive", f"if=pflash,format=raw,unit=1,file={variables}",
        "-drive", drive, "-device", "usb-storage,drive=stick,removable=true",
        "-display", "none", "-qmp", f"tcp:127.0.0.1:{port},server=on,wait=off",
        "-net", "none", "-no-reboot", "-serial", f"file:{session / 'serial.log'}",
    ]
    stdout = (session / "qemu.stdout.log").open("wb")
    stderr = (session / "qemu.stderr.log").open("wb")
    # Avoid inheriting the Unicode candidate path as QEMU's cwd on Windows.
    # Bound QEMU temporary writes to the same Low-integrity output root.
    working_directory = safe_path(qemu_cwd, output=True, directory=True) if qemu_cwd else session
    temp_root = safe_path(TEST_OUTPUT_ROOT / "tmp", output=True, directory=True, must_exist=False)
    temp_root.mkdir(parents=True, exist_ok=True)
    child_env = os.environ.copy()
    child_env["TEMP"] = str(temp_root)
    child_env["TMP"] = str(temp_root)
    process = subprocess.Popen(command, cwd=str(working_directory), env=child_env,
                               stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
    try:
        qmp = QMP(port, process)
    except Exception:
        stdout.close()
        stderr.close()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        raise
    # Attach streams to the process object for deterministic cleanup without
    # changing the caller's API.
    process._tbui_stdout = stdout  # type: ignore[attr-defined]
    process._tbui_stderr = stderr  # type: ignore[attr-defined]
    return process, qmp, variables, command


def stop_machine(process: Optional[subprocess.Popen], qmp: Optional[QMP]) -> None:
    if process is not None and process.poll() is None:
        try:
            if qmp is not None:
                qmp.call("quit")
            process.wait(timeout=8)
        except Exception:
            try:
                process.kill()
                process.wait(timeout=5)
            except Exception:
                pass
    if qmp is not None:
        try:
            qmp.close()
        except Exception:
            pass
    if process is not None:
        for name in ("_tbui_stdout", "_tbui_stderr"):
            stream = getattr(process, name, None)
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass


def close_picker_with_escape(session: Path, process: subprocess.Popen, qmp: QMP,
                             tools_page: bool = False) -> Tuple[str, float]:
    if tools_page:
        qmp.key("esc")
        time.sleep(0.35)
    qmp.key("esc")
    text, waited = wait_for_exit(session, timeout=8)
    return text, waited


def make_run(case: str, choice: str, ctrl_side: Optional[str]) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    suffix = uuid.uuid4().hex[:8]
    label = case + (f"-{choice}" if choice else "") + (f"-{ctrl_side}" if ctrl_side else "")
    output_root = safe_path(TEST_OUTPUT_ROOT, output=True, directory=True, must_exist=False)
    output_root.mkdir(parents=True, exist_ok=True)
    path = safe_path(output_root / f"{stamp}-{label}-{suffix}", output=True, directory=True, must_exist=False)
    path.mkdir(parents=True, exist_ok=False)
    return path


def make_image(run: Path, input_env: bytes) -> Tuple[Path, Dict[str, Any]]:
    files = {
        "EFI/BOOT/BOOTX64.EFI": STAGED_EFI.read_bytes(),
        "EFI/TribootSnap/assets.bin": STAGED_ASSETS.read_bytes(),
        "EFI/TribootSnap/choice.env": input_env,
    }
    image = run / "isolated-fat32.img"
    receipt = build_fat_image(image, files)
    return image, receipt


def base_report(run: Path, case: str, choice: Optional[str]) -> Dict[str, Any]:
    build_report = ROOT / "build-report.json"
    result: Dict[str, Any] = {
        "status": "CANDIDATE_QEMU_RUNNING",
        "case": case,
        "choice": choice,
        "run": str(run),
        "startedAt": now(),
        "candidateRoot": str(ROOT),
        "preferredModesAfterNativeEDID": [list(mode) for mode in PREFERRED_MODES],
        "candidateSourceSHA256": candidate_source_hashes(),
        "candidateBinarySHA256": sha_file(STAGED_EFI),
        "candidateAssetSHA256": sha_file(STAGED_ASSETS),
        "candidateStagedChoiceSHA256": sha_file(STAGED_ENV),
        "qemu": str(QEMU),
        "ovmfCode": str(OVMF_CODE),
        "ovmfVars": str(OVMF_VARS),
        "hostDrivesExposed": False,
        "rawDisksExposed": False,
        "usbDeviceAccessed": False,
        "networkExposed": False,
        "physicalUEFITest": False,
        "physicalHardwareFPSMeasured": False,
        "commandRunsCandidateEFI": True,
    }
    if build_report.is_file():
        result["buildReportSHA256"] = sha_file(build_report)
    return result


def run_single_case(case: str, choice: str, ctrl_side: str, variant: str) -> Dict[str, Any]:
    run = make_run(case, choice, ctrl_side)
    report = base_report(run, case, choice)
    process: Optional[subprocess.Popen] = None
    qmp: Optional[QMP] = None
    try:
        staged = staged_baseline()
        if case in ("ctrl-enter", "tools-ctrl-enter", "motion-gif"):
            input_env = staged
            expected_default = parse_env(input_env).get("default") or "windows"
        elif case == "plain-enter":
            input_env = env_block("none", choice)
            expected_default = choice
        elif case == "reboot-timeout":
            input_env = staged
            expected_default = parse_env(input_env).get("default") or "windows"
        elif case == "fallback":
            if variant == "legacy":
                input_env = env_block("none", None)
            elif variant == "invalid-default":
                input_env = env_block("none", "windows").replace(
                    b"triboot_default=windows", b"triboot_default=invalid")
            else:
                raise TestFailure(f"Unknown fallback variant: {variant}")
            expected_default = "windows"
        elif case == "malformed":
            input_env = b"THIS IS NOT A GRUB ENVIRONMENT BLOCK\n" + b"#" * (ENV_SIZE - 37)
            expected_default = "windows"
        elif case == "readonly":
            input_env = env_block("none", choice)
            expected_default = choice
        elif case in ("main-cycle", "main-firpe", "main-ctrl-enter", "main-gear-nav", "tools-cycle", "tools-enter"):
            main_default = "windows" if case == "main-cycle" else choice
            input_env = env_block("none", main_default)
            expected_default = main_default
            report["expectedDefault"] = main_default
        else:
            raise TestFailure(f"Unsupported case: {case}")
        if len(input_env) != ENV_SIZE:
            raise TestFailure("Test input choice.env is not 1024 bytes")
        report["inputChoiceEnv"] = parse_env(input_env)
        image, image_receipt = make_image(run, input_env)
        report["isolatedFAT"] = image_receipt
        report["image"] = str(image)

        if case == "reboot-timeout":
            return run_reboot_timeout(run, report, image, choice)
        if case == "motion-gif":
            return run_motion_gif(run, report, image)

        read_only = case == "readonly"
        session = run / "session"
        process, qmp, _vars, command = launch_machine(session, image, read_only=read_only)
        report["command"] = command
        try:
            rendered = False
            try:
                first, boot_info = wait_for_picker(qmp, process, session)
                rendered = True
                report["pickerRendered"] = True
                report["boot"] = boot_info
                report["firstPickerFrame"] = str(first)
            except TestFailure as exc:
                report["pickerRendered"] = False
                report["bootError"] = repr(exc)
                if case not in ("malformed", "readonly"):
                    raise
            if case == "ctrl-enter":
                if not rendered:
                    raise TestFailure("Ctrl+Enter case requires a rendered picker")
                start_index = CHOICES.index(expected_default)
                steps = (CHOICES.index(choice) - start_index) % len(MAIN_CHOICES)
                for _ in range(steps):
                    qmp.key("right")
                    time.sleep(0.42)
                before = qmp.screenshot(session / "before-ctrl-enter.png")
                qmp.combo(ctrl_side)
                time.sleep(0.65)
                after = qmp.screenshot(session / "after-ctrl-enter.png")
                report["ctrlEnter"] = {
                    "side": ctrl_side,
                    "processStillInPicker": process.poll() is None,
                    "before": str(before),
                    "after": str(after),
                    "frameDifference": image_difference(before, after),
                }
                if process.poll() is not None:
                    raise TestFailure("Ctrl+Enter unexpectedly left the picker")
                text, waited = close_picker_with_escape(session, process, qmp)
                report["exitWaitSeconds"] = round(waited, 3)
                parsed = parse_diagnostic_or_fail(text, "Ctrl+Enter")
                report["diagnostics"] = parsed
                if parsed["selection"] != [CHOICES.index(choice), 0]:
                    raise TestFailure(f"Ctrl+Enter selection diagnostic differs: {parsed['selection']}")
                if parsed["default"][0] != CHOICES.index(choice) or parsed["default"][1] != 1:
                    raise TestFailure(f"Ctrl+Enter default diagnostic differs: {parsed['default']}")
                if parsed["default"][2] != 1:
                    raise TestFailure(f"Simple Text Input Ex was not observed: {parsed['default']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if report["choiceEnvAfter"].get("choice") != "none" or report["choiceEnvAfter"].get("default") != choice:
                    raise TestFailure(f"Ctrl+Enter did not save none+default: {report['choiceEnvAfter']}")
                report["status"] = "CANDIDATE_CTRL_ENTER_CASE_PASSED"
            elif case == "plain-enter":
                if not rendered:
                    raise TestFailure("Plain Enter case requires a rendered picker")
                first = qmp.screenshot(session / "before-plain-enter.png")
                # Move once away from the saved default, then make a one-shot
                # selection.  The launch choice must differ while default stays.
                qmp.key("right")
                time.sleep(0.35)
                one_shot = MAIN_CHOICES[(CHOICES.index(choice) + 1) % len(MAIN_CHOICES)]
                qmp.screenshot(session / "one-shot-focus.png")
                qmp.key("ret")
                text, waited = wait_for_exit(session, timeout=10)
                report["exitWaitSeconds"] = round(waited, 3)
                parsed = parse_diagnostic_or_fail(text, "plain Enter")
                report["diagnostics"] = parsed
                report["oneShotChoice"] = one_shot
                if parsed["selection"] != [MAIN_CHOICES.index(one_shot), 0]:
                    raise TestFailure(f"Plain Enter selection diagnostic differs: {parsed['selection']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if report["choiceEnvAfter"].get("choice") != one_shot or report["choiceEnvAfter"].get("default") != choice:
                    raise TestFailure(f"Plain Enter changed default or choice unexpectedly: {report['choiceEnvAfter']}")
                report["status"] = "CANDIDATE_PLAIN_ENTER_PRESERVED_DEFAULT_PASSED"
            elif case == "tools-ctrl-enter":
                if not rendered:
                    raise TestFailure("Tools Ctrl+Enter case requires a rendered picker")
                if variant not in TOOLS_CHOICES:
                    raise TestFailure(f"tools-ctrl-enter requires install/safe/firpe, got {variant}")
                qmp.key("down")
                time.sleep(0.35)
                qmp.key("ret")
                time.sleep(0.35)
                tool_index = TOOLS_CHOICES.index(variant)
                for _ in range(tool_index):
                    qmp.key("right")
                    time.sleep(0.25)
                tools_before = qmp.screenshot(session / "tools-before-ctrl-enter.png")
                qmp.combo(ctrl_side)
                time.sleep(0.65)
                tools_after = qmp.screenshot(session / "tools-after-ctrl-enter.png")
                difference = image_difference(tools_before, tools_after)
                report["toolsCtrlEnter"] = {
                    "side": ctrl_side,
                    "processStillInPicker": process.poll() is None,
                    "before": str(tools_before), "after": str(tools_after),
                    "frameDifference": difference,
                }
                if process.poll() is not None:
                    raise TestFailure("Tools Ctrl+Enter unexpectedly launched/left the menu")
                text, waited = close_picker_with_escape(session, process, qmp, tools_page=True)
                report["exitWaitSeconds"] = round(waited, 3)
                parsed = parse_diagnostic_or_fail(text, "tools Ctrl+Enter")
                report["diagnostics"] = parsed
                if parsed["default"][2] != 1:
                    raise TestFailure(f"Simple Text Input Ex was not observed: {parsed['default']}")
                # Escape clears the transient notice.  The before/after real
                # frame difference records the displayed rejection; the env
                # equality below and live picker observation gate non-launch.
                if difference["changedPixels"] < 100:
                    raise TestFailure("Tools Ctrl+Enter did not display a rejection notice")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if observed != input_env:
                    raise TestFailure("Tools Ctrl+Enter modified choice.env")
                report["status"] = "CANDIDATE_TOOLS_CTRL_ENTER_REJECTED_PASSED"
            elif case == "main-cycle":
                if not rendered:
                    raise TestFailure("Five-item main-cycle case requires a rendered picker")
                directions = ("left",) * 5 + ("right",) * 5
                expected_targets = [4, 3, 2, 1, 0, 1, 2, 3, 4, 0]
                for direction, target in zip(directions, expected_targets):
                    qmp.key(direction)
                    time.sleep(0.42)
                    report.setdefault("requestedSelections", []).append(target)
                frame = qmp.screenshot(session / "five-item-cycle-final.png")
                text, waited = close_picker_with_escape(session, process, qmp)
                parsed = parse_diagnostic_or_fail(text, "five-item main cycle")
                report["diagnostics"] = parsed
                report["finalFrame"] = str(frame)
                report["exitWaitSeconds"] = round(waited, 3)
                sequence = [index for _frame, index in parsed["carousel"]]
                compressed = [value for pos, value in enumerate(sequence)
                              if pos == 0 or value != sequence[pos - 1]]
                report["observedCarouselSelectionRuns"] = compressed
                cursor = 0
                for target in expected_targets:
                    try:
                        cursor = compressed.index(target, cursor) + 1
                    except ValueError as exc:
                        raise TestFailure(
                            f"Five-item carousel did not traverse {expected_targets}; observed {compressed}"
                        ) from exc
                if parsed["selection"] != [0, 0]:
                    raise TestFailure(f"Five-item carousel did not wrap back to Windows: {parsed['selection']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if observed != input_env:
                    raise TestFailure("Arrow-only five-item cycling modified choice.env")
                report["status"] = "CANDIDATE_FIVE_ITEM_BIDIRECTIONAL_CYCLE_PASSED"
            elif case == "tools-cycle":
                if not rendered:
                    raise TestFailure("Three-item tools carousel requires a rendered picker")
                qmp.key("down")
                time.sleep(0.45)
                gear_frame = qmp.screenshot(session / "tools-cycle-gear-index-4.png")
                qmp.key("ret")
                time.sleep(0.45)
                frames = {TOOLS_CHOICES[0]: qmp.screenshot(session / "tools-index-0-install.png")}
                for index, tool in enumerate(TOOLS_CHOICES[1:], start=1):
                    qmp.key("right")
                    time.sleep(0.45)
                    frames[tool] = qmp.screenshot(session / f"tools-index-{index}-{tool}.png")
                qmp.key("right")
                time.sleep(0.45)
                frames["wrappedInstall"] = qmp.screenshot(session / "tools-wrap-index-0-install.png")
                text, waited = close_picker_with_escape(session, process, qmp, tools_page=True)
                parsed = parse_diagnostic_or_fail(text, "Three-item tools carousel")
                sequence = [index for _frame, index in parsed["carousel"]]
                compressed = [value for pos, value in enumerate(sequence)
                              if pos == 0 or value != sequence[pos - 1]]
                report.update({"diagnostics": parsed, "exitWaitSeconds": round(waited, 3),
                    "expectedToolCarousel": list(TOOLS_CHOICES), "observedCarouselSelectionRuns": compressed,
                    "gearIndex4Frame": str(gear_frame), "toolFrames": {key: str(value) for key, value in frames.items()}})
                cursor = 0
                for target in (4, 0, 1, 2, 0):
                    try:
                        cursor = compressed.index(target, cursor) + 1
                    except ValueError as exc:
                        raise TestFailure(f"Gear/tools indices did not traverse 4,0,1,2,0: {compressed}") from exc
                if parsed["selection"] != [CHOICES.index(choice), 0]:
                    raise TestFailure(f"Tools Escape did not restore OS default: {parsed['selection']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if observed != input_env:
                    raise TestFailure("Arrow-only tools carousel modified choice.env")
                report["status"] = "CANDIDATE_THREE_ITEM_TOOLS_CYCLE_PASSED"
            elif case == "tools-enter":
                if not rendered:
                    raise TestFailure("Tools one-shot case requires a rendered picker")
                if variant not in TOOLS_CHOICES:
                    raise TestFailure(f"tools-enter requires a tools-page variant: {variant}")
                tool_index = TOOLS_CHOICES.index(variant)
                qmp.key("down")
                time.sleep(0.45)
                qmp.key("ret")
                time.sleep(0.45)
                for _ in range(tool_index):
                    qmp.key("right")
                    time.sleep(0.45)
                focus = qmp.screenshot(session / f"tools-enter-index-{tool_index}-{variant}.png")
                qmp.key("ret")
                text, waited = wait_for_exit(session, timeout=10)
                parsed = parse_diagnostic_or_fail(text, f"Tools Enter {variant}")
                report.update({"diagnostics": parsed, "exitWaitSeconds": round(waited, 3),
                               "expectedToolIndex": tool_index, "toolChoice": variant, "focusFrame": str(focus)})
                if parsed["selection"] != [tool_index, 1]:
                    raise TestFailure(f"Tools Enter selection differs from index {tool_index}: {parsed['selection']}")
                if parsed["default"][0] != CHOICES.index(choice) or parsed["default"][1] != 1:
                    raise TestFailure(f"Tools Enter changed/missed OS-only saved default: {parsed['default']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if (report["choiceEnvAfter"].get("choice") != variant
                        or report["choiceEnvAfter"].get("default") != choice):
                    raise TestFailure(f"Tools one-shot launch/default mismatch: {report['choiceEnvAfter']}")
                report["status"] = "CANDIDATE_TOOLS_ONESHOT_PRESERVED_OS_DEFAULT_PASSED"
            elif case == "main-firpe":
                if not rendered:
                    raise TestFailure("Main FirPE one-shot case requires a rendered picker")
                start_index = CHOICES.index(choice)
                steps = (MAIN_CHOICES.index("firpe") - start_index) % len(MAIN_CHOICES)
                for _ in range(steps):
                    qmp.key("right")
                    time.sleep(0.24)
                qmp.screenshot(session / "main-firpe-focus.png")
                qmp.key("ret")
                text, waited = wait_for_exit(session, timeout=10)
                report["exitWaitSeconds"] = round(waited, 3)
                parsed = parse_diagnostic_or_fail(text, "Main FirPE Enter")
                report["diagnostics"] = parsed
                if parsed["selection"] != [MAIN_CHOICES.index("firpe"), 0]:
                    raise TestFailure(f"FirPE did not launch as main selection 3: {parsed['selection']}")
                if parsed["default"][0] != start_index or parsed["default"][1] != 1:
                    raise TestFailure(f"FirPE Enter changed the saved OS default: {parsed['default']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if report["choiceEnvAfter"].get("choice") != "firpe" or report["choiceEnvAfter"].get("default") != choice:
                    raise TestFailure(f"FirPE one-shot launch/default mismatch: {report['choiceEnvAfter']}")
                report["status"] = "CANDIDATE_MAIN_FIRPE_ONESHOT_PASSED"
            elif case == "main-ctrl-enter":
                if not rendered:
                    raise TestFailure("Main Ctrl+Enter rejection requires a rendered picker")
                target = MAIN_CHOICES.index("firpe" if variant == "firpe" else "gear")
                start_index = CHOICES.index(choice)
                steps = (target - start_index) % len(MAIN_CHOICES)
                for _ in range(steps):
                    qmp.key("right")
                    time.sleep(0.24)
                time.sleep(0.35)
                before = qmp.screenshot(session / "before-main-ctrl-enter.png")
                qmp.combo(ctrl_side)
                time.sleep(0.55)
                after = qmp.screenshot(session / "after-main-ctrl-enter.png")
                difference = image_difference(before, after)
                report["mainCtrlEnter"] = {"variant": variant, "targetSelection": target,
                    "side": ctrl_side, "processStillInPicker": process.poll() is None,
                    "before": str(before), "after": str(after), "frameDifference": difference}
                if process.poll() is not None:
                    raise TestFailure("Ctrl+Enter on main FirPE/gear unexpectedly left the picker")
                if difference["changedPixels"] < 100:
                    raise TestFailure("Main Ctrl+Enter did not visibly report rejection")
                text, waited = close_picker_with_escape(session, process, qmp)
                report["exitWaitSeconds"] = round(waited, 3)
                parsed = parse_diagnostic_or_fail(text, "Main Ctrl+Enter rejection")
                report["diagnostics"] = parsed
                if parsed["selection"] != [target, 0]:
                    raise TestFailure(f"Main Ctrl+Enter changed selection: {parsed['selection']}")
                if parsed["default"][0] != start_index or parsed["default"][1] != 1:
                    raise TestFailure(f"Main Ctrl+Enter changed the saved OS default: {parsed['default']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if observed != input_env:
                    raise TestFailure("Main FirPE/gear Ctrl+Enter modified choice.env")
                report["status"] = "CANDIDATE_MAIN_NON_OS_CTRL_ENTER_REJECTED_PASSED"
            elif case == "main-gear-nav":
                if not rendered:
                    raise TestFailure("Gear navigation case requires a rendered picker")
                default_index = CHOICES.index(choice)
                qmp.key("down")
                time.sleep(0.55)
                down_gear = qmp.screenshot(session / "down-direct-gear.png")
                qmp.key("up")
                time.sleep(0.55)
                up_default = qmp.screenshot(session / "up-restored-default.png")
                down_up_diff = image_difference(down_gear, up_default)
                qmp.key("tab")
                time.sleep(0.55)
                tab_gear = qmp.screenshot(session / "tab-direct-gear.png")
                qmp.key("up")
                time.sleep(0.55)
                tab_up_default = qmp.screenshot(session / "tab-gear-up-default.png")
                qmp.key("tab")
                time.sleep(0.55)
                qmp.key("ret")
                time.sleep(0.55)
                tools_frame = qmp.screenshot(session / "tools-entered-from-gear.png")
                qmp.key("tab")
                time.sleep(0.55)
                tab_return = qmp.screenshot(session / "tools-tab-main-default.png")
                qmp.key("down")
                time.sleep(0.45)
                qmp.key("ret")
                time.sleep(0.45)
                qmp.key("esc")
                time.sleep(0.55)
                esc_return = qmp.screenshot(session / "tools-esc-main-default.png")
                text, waited = close_picker_with_escape(session, process, qmp)
                parsed = parse_diagnostic_or_fail(text, "Gear/tools navigation")
                report.update({"diagnostics": parsed, "exitWaitSeconds": round(waited, 3),
                    "navigationFrames": {"downGear": str(down_gear), "upDefault": str(up_default),
                        "tabGear": str(tab_gear), "upFromTabGearDefault": str(tab_up_default),
                        "tools": str(tools_frame), "tabReturn": str(tab_return), "escReturn": str(esc_return)},
                    "downGearToDefaultDifference": down_up_diff,
                    "tabGearToDefaultDifference": image_difference(tab_gear, tab_up_default),
                    "toolsToTabDefaultDifference": image_difference(tools_frame, tab_return),
                    "toolsToEscDefaultDifference": image_difference(tools_frame, esc_return)})
                if parsed["selection"] != [default_index, 0]:
                    raise TestFailure(f"Gear/tools return did not restore saved OS default {choice}: {parsed['selection']}")
                for field in ("downGearToDefaultDifference", "tabGearToDefaultDifference",
                              "toolsToTabDefaultDifference", "toolsToEscDefaultDifference"):
                    if report[field]["changedPixels"] < 1000:
                        raise TestFailure(f"Navigation state did not visibly change ({field}): {report[field]}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if observed != input_env:
                    raise TestFailure("Gear/tools navigation unexpectedly modified choice.env")
                report["status"] = "CANDIDATE_GEAR_AND_TOOLS_RETURN_DEFAULT_PASSED"
            elif case == "fallback":
                # ESC must be safe even when the saved default is missing or invalid.
                if not rendered:
                    raise TestFailure("Fallback case did not reach a picker to observe")
                frame = qmp.screenshot(session / "fallback-focus.png")
                text, waited = close_picker_with_escape(session, process, qmp)
                report["fallbackFrame"] = str(frame)
                report["exitWaitSeconds"] = round(waited, 3)
                parsed = parse_diagnostic_or_fail(text, f"fallback {variant}")
                report["diagnostics"] = parsed
                if parsed["default"][0] != 0 or parsed["default"][1] != 0:
                    raise TestFailure(f"Fallback did not select unsaved Windows: {parsed['default']}")
                if parsed["selection"] != [0, 0]:
                    raise TestFailure(f"Fallback focus was not Windows: {parsed['selection']}")
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if observed != input_env:
                    raise TestFailure("Fallback ESC unexpectedly wrote choice.env")
                report["status"] = "CANDIDATE_DEFAULT_FALLBACK_WINDOWS_PASSED"
            elif case in ("malformed", "readonly"):
                if rendered:
                    qmp.key("ret")
                    text, waited = wait_for_exit(session, timeout=10)
                else:
                    text, waited = wait_for_exit(session, timeout=5)
                report["exitWaitSeconds"] = round(waited, 3)
                report["diagnostics"] = diagnostics(text)
                observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = parse_env(observed)
                if observed != input_env:
                    raise TestFailure(f"{case} changed choice.env despite rejection")
                if rendered and "TBUI_EXIT" not in text:
                    raise TestFailure(f"{case} did not complete EFI failure path")
                report["falseSuccess"] = False
                report["status"] = "CANDIDATE_INVALID_INPUT_REJECTED_PASSED"
            else:
                raise TestFailure(f"Unhandled single case: {case}")
        finally:
            stop_machine(process, qmp)
            process = qmp = None
    except BaseException as exc:
        report["status"] = "CANDIDATE_QEMU_CASE_FAILED"
        report["error"] = repr(exc)
        raise
    finally:
        report["finishedAt"] = now()
        (run / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": report.get("status"), "report": str(run / "report.json"),
                          "physicalUEFITest": False}, ensure_ascii=False), flush=True)
    return report


def run_reboot_timeout(run: Path, report: Dict[str, Any], image: Path, choice: str) -> Dict[str, Any]:
    sessions: List[Dict[str, Any]] = []
    for pass_name in ("save-default", "reboot-timeout"):
        session = run / pass_name
        process: Optional[subprocess.Popen] = None
        qmp: Optional[QMP] = None
        try:
            process, qmp, _vars, command = launch_machine(session, image)
            info: Dict[str, Any] = {"name": pass_name, "command": command}
            first, boot_info = wait_for_picker(qmp, process, session)
            info["pickerRendered"] = True
            info["boot"] = boot_info
            info["firstPickerFrame"] = str(first)
            if pass_name == "save-default":
                initial = report["inputChoiceEnv"].get("default") or "windows"
                steps = (CHOICES.index(choice) - CHOICES.index(initial)) % len(MAIN_CHOICES)
                for _ in range(steps):
                    qmp.key("right")
                    time.sleep(0.42)
                qmp.combo("right")
                time.sleep(0.7)
                qmp.screenshot(session / "saved-default-focus.png")
                text, waited = close_picker_with_escape(session, process, qmp)
                info["exitWaitSeconds"] = round(waited, 3)
                info["diagnostics"] = parse_diagnostic_or_fail(text, pass_name)
                if info["diagnostics"]["selection"] != [CHOICES.index(choice), 0]:
                    raise TestFailure(f"Saved default did not focus {choice}: {info['diagnostics']}")
                saved = read_fat_file(image, "EFI/TribootSnap/choice.env")
                info["choiceEnvAfterSave"] = parse_env(saved)
                if info["choiceEnvAfterSave"]["choice"] != "none" or info["choiceEnvAfterSave"]["default"] != choice:
                    raise TestFailure(f"Save before reboot did not persist none+{choice}: {info['choiceEnvAfterSave']}")
            else:
                start = time.monotonic()
                text, waited = wait_for_exit(session, timeout=25)
                info["timeoutWallSeconds"] = round(time.monotonic() - start, 3)
                info["diagnostics"] = parse_diagnostic_or_fail(text, pass_name)
                if info["diagnostics"]["selection"] != [CHOICES.index(choice), 0]:
                    raise TestFailure(f"Timeout did not use saved default {choice}: {info['diagnostics']}")
                if info["timeoutWallSeconds"] < 11 or info["timeoutWallSeconds"] > 24:
                    raise TestFailure(f"Timeout outside expected 15s range: {info['timeoutWallSeconds']}")
            sessions.append(info)
        finally:
            stop_machine(process, qmp)
    observed = read_fat_file(image, "EFI/TribootSnap/choice.env")
    report["sessions"] = sessions
    report["choiceEnvAfter"] = parse_env(observed)
    if report["choiceEnvAfter"].get("choice") != choice or report["choiceEnvAfter"].get("default") != choice:
        raise TestFailure(f"Reboot timeout did not preserve/use default {choice}: {report['choiceEnvAfter']}")
    report["status"] = "CANDIDATE_REBOOT_DEFAULT_TIMEOUT_PASSED"
    report["finishedAt"] = now()
    (run / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(run / "report.json"),
                      "physicalUEFITest": False}, ensure_ascii=False), flush=True)
    return report


def run_motion_gif(run: Path, report: Dict[str, Any], image: Path) -> Dict[str, Any]:
    session = run / "motion"
    process: Optional[subprocess.Popen] = None
    qmp: Optional[QMP] = None
    try:
        process, qmp, _vars, command = launch_machine(session, image)
        report["command"] = command
        first, boot_info = wait_for_picker(qmp, process, session)
        frames: List[Path] = [qmp.screenshot(session / "frame-000.png")]
        report["boot"] = boot_info
        report["firstPickerFrame"] = str(first)
        for direction, prefix in (("right", "right"), ("left", "left")):
            qmp.key(direction)
            for index in range(28):
                frames.append(qmp.screenshot(session / f"{prefix}-{index:03}.png"))
                time.sleep(0.018)
        qmp.key("right")
        for index in range(8):
            frames.append(qmp.screenshot(session / f"reverse-out-{index:03}.png"))
            time.sleep(0.018)
        qmp.key("left")
        for index in range(28):
            frames.append(qmp.screenshot(session / f"reverse-back-{index:03}.png"))
            time.sleep(0.018)
        text, waited = close_picker_with_escape(session, process, qmp)
        report["diagnostics"] = diagnostics(text)
        report["exitWaitSeconds"] = round(waited, 3)
        stop_machine(process, qmp)
        report["qemuStoppedBeforeOfflineAnalysis"] = process.poll() is not None
        process = qmp = None
        if not report["qemuStoppedBeforeOfflineAnalysis"]:
            raise TestFailure("QEMU must stop before motion difference analysis and GIF encoding")
        differences = [image_difference(a, b) for a, b in zip(frames, frames[1:])]
        distinct = len({sha_file(path) for path in frames})
        if distinct < 8 or max(item["changedPixels"] for item in differences) < 1200:
            raise TestFailure(f"Carousel did not produce real framebuffer motion: distinct={distinct}")
        # The GIF is made from the captured QEMU images at an illustrative
        # cadence; its timing is not a hardware or emulator FPS claim.
        sampled = frames[:: max(1, len(frames) // 48)]
        if sampled[-1] != frames[-1]:
            sampled.append(frames[-1])
        gif_frames = []
        for path in sampled:
            with Image.open(path) as image_frame:
                gif_frames.append(image_frame.convert("RGB").resize((960, 600), Image.Resampling.LANCZOS).quantize(colors=96))
        gif = run / "carousel-left-right.gif"
        gif_frames[0].save(gif, save_all=True, append_images=gif_frames[1:], duration=55, loop=0, optimize=True, disposal=2)
        report.update({
            "pickerRendered": True,
            "framesCaptured": len(frames),
            "framesDistinct": distinct,
            "frameHashes": {path.name: sha_file(path) for path in frames},
            "motionDifferenceSummary": {
                "maxChangedPixels": max(item["changedPixels"] for item in differences),
                "meanChangedPixels": round(sum(item["changedPixels"] for item in differences) / len(differences), 2),
            },
            "gif": str(gif),
            "gifSHA256": sha_file(gif),
            "gifBytes": gif.stat().st_size,
            "gifRetimedForViewing": True,
            "actualQemuFramebufferCapture": True,
            "captureTimingIsNotPerformanceEvidence": True,
        })
        report["status"] = "CANDIDATE_QEMU_CAROUSEL_GIF_CAPTURED_NOT_PHYSICAL"
    finally:
        stop_machine(process, qmp)
    report["finishedAt"] = now()
    (run / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(run / "report.json"),
                      "gif": report.get("gif"), "gifSHA256": report.get("gifSHA256"),
                      "framesCaptured": report.get("framesCaptured"),
                      "physicalUEFITest": False}, ensure_ascii=False), flush=True)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case", required=True,
        choices=("ctrl-enter", "plain-enter", "reboot-timeout", "tools-ctrl-enter",
                 "tools-cycle", "tools-enter", "main-cycle", "main-firpe",
                 "main-ctrl-enter", "main-gear-nav", "fallback", "malformed",
                 "readonly", "motion-gif"),
    )
    parser.add_argument("--expected-picker-sha256", required=True,
                        help="Owner-approved final stage hash; required before QEMU")
    parser.add_argument("--choice", choices=CHOICES, default="macos",
                        help="OS choice/default for parameterized cases (default: macos)")
    parser.add_argument("--ctrl", choices=("left", "right"), default="left",
                        help="Ctrl side for Ctrl+Enter cases (QEMU qcodes ctrl/ctrl_r)")
    parser.add_argument("--variant", choices=("legacy", "invalid-default", "gear") + TOOLS_CHOICES, default="invalid-default",
                        help="Fallback, main non-OS, or tools-page variant")
    args = parser.parse_args()
    ensure_dependencies()
    approved = args.expected_picker_sha256.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", approved) or sha_file(STAGED_EFI) != approved:
        raise TestFailure("Candidate EFI differs from the owner-approved SHA256; QEMU was not started")
    if args.case == "fallback" and args.variant not in ("legacy", "invalid-default"):
        raise TestFailure("fallback requires --variant legacy or invalid-default")
    if args.case in ("tools-enter", "tools-ctrl-enter") and args.variant not in TOOLS_CHOICES:
        raise TestFailure("Tools cases require --variant install, safe, or firpe")
    if args.case == "main-ctrl-enter" and args.variant not in ("gear", "firpe"):
        raise TestFailure("main-ctrl-enter requires --variant firpe or gear")
    run_single_case(args.case, args.choice, args.ctrl, args.variant)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
