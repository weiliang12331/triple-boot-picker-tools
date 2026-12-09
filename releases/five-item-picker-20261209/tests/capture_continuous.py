"""Continuous, timestamped raw QMP sampling; offline WebP and serial analysis.

Run only after the candidate owner supplies the staged Picker.efi SHA256 and
allows a single isolated QEMU session. Example (from the candidate root)::

    python -B tests/capture_continuous.py --expected-picker-sha256 <approved-sha256>
    python -B tests/capture_continuous.py --offline-run cc-0123456789

Only candidate_qemu's reviewed synthetic FAT/private OVMF launcher is reused.
No host disk, physical USB, host EFI/BCD/NVRAM, boot order, or G: is accessed.
QEMU receives short relative screendump names under its inherited run directory.
The hot loop performs synchronous QMP raw PPM writes and records host clock
brackets, with no Pillow work, hashing, subsampling, or artificial sleep.

Ten 360 ms observation windows (five right, then five left) cover both
five-item wrap directions. A further right/left/right sequence requests reversal after
90 ms, then Ctrl+Enter saves a different default into the disposable image.
All sampling finishes and QEMU stops before any offline pixel analysis/encoding.
A WebP retains every consecutive pixel change at measured sample timing;
consecutive identical samples are coalesced with their full duration retained.
All original raw samples, including duplicates, remain available for audit.

QMP samples are NOT GOP-present notifications. Their true host request/response
times bracket acquisition; midpoints used for playback are estimates. Guest
TBUI_FRAME clocks have a separate epoch and are NOT force-aligned to host time.
This establishes neither complete pixel-frame coverage nor physical performance.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import statistics
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
RESULTS = Path(r"C:\Users\Administrator\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\LocalLow\DSH-Triboot-Menu-20261209") / "continuous-smooth"
# Five forward keys and five reverse keys each complete a full five-item orbit
# from any persisted OS default, guaranteeing one wrap in each direction.
TRANSITIONS = ("right",) * 5 + ("left",) * 5
WINDOW_NS = 360_000_000
SETTLE_NS = 100_000_000
RAPID_NS = 90_000_000
CHOICES = ("windows", "macos", "ubuntu")  # persisted default allowlist
MAIN_CHOICES = CHOICES + ("firpe", "gear")
TOOLS_CHOICES = ("install", "safe", "firpe")
PREFERRED_MODES = ((2560, 1600), (1920, 1200), (1920, 1080), (1280, 800))
LIMITATIONS = [
    "TCG/private OVMF/synthetic FAT only; no physical UEFI or hardware/display FPS evidence.",
    "QMP samples can miss guest presents and can observe a framebuffer during a partial present.",
    "Host request/response brackets are measured; sample/playback midpoints are estimates within those brackets.",
    "Guest TBUI_FRAME times use a different epoch; no host/guest clock alignment is claimed.",
    "Continuous screenshot I/O perturbs emulation; guest draw/present statistics describe this instrumented run only.",
    "Every raw PPM remains stored; only consecutive pixel-identical samples are coalesced for WebP playback.",
    "The last animation endpoint is the measured end of sampling, not a guessed fixed frame duration.",
]


class CaptureFailure(RuntimeError):
    """Keep evidence and exit nonzero when capture/analysis is incomplete."""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, records: Sequence[Dict[str, Any]], fields: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def distribution(values: Sequence[float]) -> Dict[str, Any]:
    """Nearest-rank P95; empty groups remain explicitly empty."""
    ordered = sorted(values)
    if not ordered:
        return {"count": 0, "min": None, "mean": None, "median": None, "p95": None, "max": None}
    return {
        "count": len(ordered), "min": ordered[0],
        "mean": round(statistics.fmean(ordered), 3),
        "median": statistics.median(ordered),
        "p95": ordered[max(0, (95 * len(ordered) + 99) // 100 - 1)],
        "max": ordered[-1],
    }


def local_file(run: Path, name: str) -> Path:
    """Offline metadata may reference only files inside this generated run."""
    relative = Path(name)
    if relative.is_absolute() or relative.drive or ".." in relative.parts:
        raise CaptureFailure(f"Unsafe evidence relative path: {name!r}")
    result = (run / relative).resolve()
    if not result.is_relative_to(run.resolve()):
        raise CaptureFailure("Evidence file escaped its run directory")
    return result


class RawSampler:
    """Nothing decodes, hashes, reads, renames, or deletes a PPM in this loop."""

    def __init__(self, qmp: Any, process: Any, args: argparse.Namespace, estimated_bytes: int):
        self.qmp, self.process = qmp, process
        self.max_samples = args.max_samples
        self.max_bytes = args.max_raw_mib * 1024 * 1024
        self.estimated_bytes = estimated_bytes
        self.records: List[Dict[str, Any]] = []
        self.windows: List[Dict[str, Any]] = []
        self.events: List[Dict[str, Any]] = []
        self.end_ns: Optional[int] = None

    def take(self, label: str) -> Dict[str, Any]:
        if len(self.records) >= self.max_samples:
            raise CaptureFailure("Raw sample safety cap reached; increase --max-samples and rerun")
        if (len(self.records) + 1) * self.estimated_bytes > self.max_bytes:
            raise CaptureFailure("Estimated raw-byte safety cap reached; increase --max-raw-mib")
        if self.process.poll() is not None:
            raise CaptureFailure("QEMU exited during raw sampling")
        index = len(self.records)
        filename = f"s/r/f{index:06d}.ppm"
        request_ns = time.perf_counter_ns()
        self.qmp.call("screendump", {"filename": filename})
        complete_ns = time.perf_counter_ns()
        record = {
            "sample": index, "file": filename, "window": label,
            "requestNs": request_ns, "completeNs": complete_ns,
            "midpointNs": (request_ns + complete_ns) // 2,
            "qmpRoundTripUs": round((complete_ns - request_ns) / 1000, 3),
        }
        self.records.append(record)
        self.end_ns = complete_ns
        return record

    def window(self, label: str, duration_ns: int, start_ns: Optional[int] = None) -> None:
        start_ns = time.perf_counter_ns() if start_ns is None else start_ns
        first = len(self.records)
        deadline = start_ns + duration_ns
        while time.perf_counter_ns() < deadline:
            self.take(label)
        ended = time.perf_counter_ns()
        self.end_ns = ended
        self.windows.append({
            "label": label, "startNs": start_ns, "requestedEndNs": deadline,
            "completeNs": ended, "requestedDurationMs": duration_ns / 1_000_000,
            "actualDurationMs": round((ended - start_ns) / 1_000_000, 6),
            "deadlineOverrunMs": round(max(0, ended - deadline) / 1_000_000, 6),
            "firstSample": first, "samples": len(self.records) - first,
            "sampleLimit": None, "sampleLimitReached": False,
        })
        if len(self.records) == first:
            raise CaptureFailure(f"No sample in {label}; QMP/event timing exceeded the window")

    def key(self, direction: str, label: str, expected: int) -> Dict[str, Any]:
        request_ns = time.perf_counter_ns()
        self.qmp.call("send-key", {
            "keys": [{"type": "qcode", "data": direction}], "hold-time": 30,
        })
        complete_ns = time.perf_counter_ns()
        event = {"label": label, "qcodes": [direction], "requestNs": request_ns,
                 "completeNs": complete_ns, "expectedSelectionAfter": expected}
        self.events.append(event)
        return event

    def save_default(self, side: str) -> Dict[str, Any]:
        codes = ["ctrl" if side == "left" else "ctrl_r", "ret"]
        request_ns = time.perf_counter_ns()
        self.qmp.call("send-key", {
            "keys": [{"type": "qcode", "data": code} for code in codes], "hold-time": 50,
        })
        event = {"label": "save-default", "qcodes": codes, "requestNs": request_ns,
                 "completeNs": time.perf_counter_ns()}
        self.events.append(event)
        return event


def wait_for_raw_picker(cq: Any, qmp: Any, process: Any, run: Path, timeout: float) -> Dict[str, Any]:
    """Pillow probing is limited to readiness, before continuous sampling starts."""
    start = time.perf_counter_ns()
    deadline = start + int(timeout * 1_000_000_000)
    consecutive = 0
    observations: List[Dict[str, Any]] = []
    filename = "s/boot.ppm"
    while time.perf_counter_ns() < deadline:
        if process.poll() is not None:
            raise CaptureFailure("QEMU exited before a complete picker was observed")
        qmp.call("screendump", {"filename": filename})
        probe = cq.picker_probe(run / filename)
        consecutive = consecutive + 1 if probe["pickerHeuristic"] else 0
        observations.append({"elapsedMs": round((time.perf_counter_ns() - start) / 1e6, 3), **probe})
        if consecutive >= 2:
            return {"rawFile": filename, "observations": observations,
                    "elapsedMs": round((time.perf_counter_ns() - start) / 1e6, 3)}
    raise CaptureFailure(f"Picker readiness timed out; last probe: {observations[-1:]}")


def serial_analysis(text: str) -> Dict[str, Any]:
    fields = ("timestampUs", "drawUs", "presentUs", "pixels", "focusX", "episode")
    frames: List[Dict[str, Any]] = []
    carousel: Dict[int, int] = {}
    summary: Dict[str, List[int]] = {}
    malformed: List[str] = []
    for line in text.splitlines():
        parts = line.strip().split()
        if not parts or not parts[0].startswith("TBUI_"):
            continue
        try:
            numbers = [int(item) for item in parts[1:]]
        except ValueError:
            continue  # e.g. TBUI_PCI unknown
        if parts[0] == "TBUI_FRAME":
            if len(numbers) != len(fields):
                malformed.append(line)
                continue
            frame: Dict[str, Any] = {"index": len(frames), **dict(zip(fields, numbers))}
            if frame["focusX"] >= 2 ** 31:
                frame["focusX"] -= 2 ** 32
            frame["drawPlusPresentUs"] = frame["drawUs"] + frame["presentUs"]
            frames.append(frame)
        elif parts[0] == "TBUI_CAROUSEL" and len(numbers) == 2:
            carousel[numbers[0]] = numbers[1]
        else:
            summary[parts[0]] = numbers
    for frame in frames:
        frame["carouselIndex"] = carousel.get(frame["index"])
    groups: Dict[int, List[Dict[str, Any]]] = {}
    for frame in frames:
        groups.setdefault(frame["episode"], []).append(frame)
    episodes = []
    for episode, group in sorted(groups.items()):
        starts = [frame["timestampUs"] for frame in group]
        intervals = [right - left for left, right in zip(starts, starts[1:])]
        ordered = []
        for frame in group:
            if frame["carouselIndex"] is not None and (not ordered or ordered[-1] != frame["carouselIndex"]):
                ordered.append(frame["carouselIndex"])
        episodes.append({
            "episode": episode, "frames": len(group),
            "startUs": starts[0], "lastStartUs": starts[-1],
            "lastPresentEndUs": starts[-1] + group[-1]["drawPlusPresentUs"],
            "startSpanUs": starts[-1] - starts[0],
            "nominalAnimationUs": 360000,
            "drawUs": distribution([frame["drawUs"] for frame in group]),
            "presentUs": distribution([frame["presentUs"] for frame in group]),
            "drawPlusPresentUs": distribution([frame["drawPlusPresentUs"] for frame in group]),
            "frameStartIntervalUs": distribution(intervals),
            "negativeStartIntervals": sum(value < 0 for value in intervals),
            "framesOver16667UsDrawPlusPresent": sum(frame["drawPlusPresentUs"] > 16667 for frame in group),
            "carouselIndicesInOrder": ordered,
            "focusXRange": [min(frame["focusX"] for frame in group), max(frame["focusX"] for frame in group)],
        })
    return {
        "clock": "guest calibrated TSC microseconds; not the host QMP clock",
        "interpretation": "An episode begins when motion starts from idle; rapid retargets can share one episode. Host key windows are listed separately.",
        "carouselChoiceByIndex": {index: name for index, name in enumerate(MAIN_CHOICES)},
        "frameCount": len(frames), "frames": frames, "episodes": episodes,
        "malformedFrameLines": malformed, "diagnostics": summary,
        "stats": summary.get("TBUI_STATS"), "exit": summary.get("TBUI_EXIT"),
        "drawUs": distribution([frame["drawUs"] for frame in frames]),
        "presentUs": distribution([frame["presentUs"] for frame in frames]),
        "drawPlusPresentUs": distribution([frame["drawPlusPresentUs"] for frame in frames]),
    }


def difference(left: Any, right: Any) -> Dict[str, Any]:
    """Full-resolution offline difference; no pixel threshold hides tiny changes."""
    from PIL import ImageChops
    import numpy as np
    if left.size != right.size:
        raise CaptureFailure(f"Framebuffer geometry changed: {left.size} -> {right.size}")
    diff = ImageChops.difference(left, right)
    array = np.asarray(diff)
    maximum = array.max(axis=2)
    changed = int(np.count_nonzero(maximum))
    return {
        "meanAbsRGB": round(float(array.mean()), 6),
        "maxAbsChannel": int(array.max()), "changedPixels": changed,
        "changedPixelsGT5": int(np.count_nonzero(maximum > 5)),
        "pixels": left.width * left.height,
        "changedPercent": round(100 * changed / (left.width * left.height), 6),
        "bbox": diff.getbbox(),
    }


def footer_box(size: Sequence[int]) -> tuple:
    width, height = size
    scale = min(width / 1280, height / 800)
    ox, oy = width / 2 - 640 * scale, height / 2 - 400 * scale
    return tuple(round(value) for value in (ox + 180 * scale, oy + 630 * scale,
                                            ox + 1100 * scale, oy + 690 * scale))


def encode_webp(run: Path, segments: List[Dict[str, Any]], width: int) -> Dict[str, Any]:
    from PIL import Image, features
    if not features.check("webp"):
        raise CaptureFailure("Pillow has no WebP support; raw evidence is intact, no GIF substituted")
    if len(segments) < 2:
        raise CaptureFailure("There are fewer than two consecutive distinct pixel states")
    images = []
    try:
        for segment in segments:
            with Image.open(local_file(run, segment["file"])) as source:
                image = source.convert("RGB")
            if width and image.width > width:
                resized = image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS)
                image.close()
                image = resized
            images.append(image)
        # Quantize cumulative measured endpoints, avoiding per-frame rounding drift.
        cumulative_ns = 0
        previous_ms = 0
        durations = []
        for segment in segments:
            cumulative_ns += segment["durationNs"]
            end_ms = round(cumulative_ns / 1_000_000)
            duration = max(1, end_ms - previous_ms)
            previous_ms += duration
            durations.append(duration)
            segment["encodedDurationMs"] = duration
        target = run / "carousel-timestamped.webp"
        images[0].save(target, format="WEBP", save_all=True, append_images=images[1:],
                       duration=durations, loop=0, lossless=True, quality=100,
                       method=0, minimize_size=False, allow_mixed=False)
        decoded_durations = []
        with Image.open(target) as encoded:
            size = list(encoded.size)
            count = encoded.n_frames
            for index in range(count):
                encoded.seek(index)
                encoded.load()
                decoded_durations.append(encoded.info.get("duration", 0))
        if count < 2 or abs(sum(decoded_durations) - sum(durations)) > 1:
            raise CaptureFailure("Animated WebP frame count/duration verification failed")
        return {
            "file": target.name, "sha256": sha_file(target), "bytes": target.stat().st_size,
            "size": size, "lossless": True, "nativeRawPreserved": True,
            "segmentsSubmitted": len(segments), "encodedFrames": count,
            "measuredDurationMs": cumulative_ns / 1_000_000,
            "submittedDurationsMs": durations, "decodedDurationsMs": decoded_durations,
            "decodedTotalMs": sum(decoded_durations),
            "roundingErrorMs": sum(decoded_durations) - cumulative_ns / 1_000_000,
            "timingSource": "successive measured QMP-bracket midpoints; measured sampling-end endpoint",
            "skippedChangedRawSamples": 0,
            "encoderMayCoalesceIdenticalResizedStates": True,
        }
    finally:
        for image in images:
            image.close()


def offline_analysis(run: Path, width: int) -> Dict[str, Any]:
    """This path never launches QEMU, and may be repeated from capture.json."""
    from isolated_default_test import safe_path
    run = safe_path(run, output=True, directory=True)
    allowed_roots = ((ROOT / "tests").resolve(), RESULTS.resolve())
    if not any(run.is_relative_to(root) for root in allowed_roots):
        raise CaptureFailure("Offline analysis run escaped candidate/tests and the explicit ASCII output root")
    from PIL import Image
    capture = json.loads((run / "capture.json").read_text(encoding="utf-8"))
    if capture.get("qemuStoppedBeforeOfflineAnalysis") is not True:
        raise CaptureFailure("Capture must confirm QEMU has stopped before offline pixel analysis")
    records = capture.get("samples", [])
    report = {key: value for key, value in capture.items() if key != "samples"}
    report.update({"analysisStartedAt": now_iso(), "limitations": LIMITATIONS,
                   "fullPixelFrameCoverage": False, "physicalHardwareFPSMeasured": False,
                   "physicalUEFITest": False, "rawSampleCount": len(records)})
    try:
        if not records:
            raise CaptureFailure("No raw samples available for offline analysis")
        serial_path = run / "s" / "serial.log"
        text = serial_path.read_text("utf-8", errors="replace") if serial_path.exists() else ""
        serial = serial_analysis(text)
        report["serialAnalysis"] = serial
        write_json(run / "serial-analysis.json", serial)
        write_csv(run / "serial-frames.csv", serial["frames"],
                  ("index", "timestampUs", "episode", "carouselIndex", "drawUs", "presentUs", "drawPlusPresentUs", "pixels", "focusX"))
        segments: List[Dict[str, Any]] = []
        differences: List[Dict[str, Any]] = []
        previous = None
        previous_record = None
        total_bytes = 0
        try:
            for index, record in enumerate(records):
                path = local_file(run, record["file"])
                record["rawSHA256"] = sha_file(path)
                record["bytes"] = path.stat().st_size
                total_bytes += record["bytes"]
                with Image.open(path) as source:
                    image = source.convert("RGB")
                record["width"], record["height"] = image.size
                record["pixelSHA256"] = sha_bytes(image.tobytes())
                record["relativeMidpointMs"] = (record["midpointNs"] - records[0]["midpointNs"]) / 1e6
                anchor = capture["clockAnchor"]
                record["estimatedUnixMidpointNs"] = anchor["unixNs"] + record["midpointNs"] - anchor["perfCounterNs"]
                end = records[index + 1]["midpointNs"] if index + 1 < len(records) else capture["samplingEndNs"]
                duration = end - record["midpointNs"]
                if duration <= 0:
                    raise CaptureFailure("Sample timestamps are not strictly increasing")
                record["displayDurationNs"] = duration
                if previous is not None:
                    diff = difference(previous, image)
                    differences.append({"fromSample": previous_record["sample"], "toSample": record["sample"],
                                        "midpointGapMs": (record["midpointNs"] - previous_record["midpointNs"]) / 1e6, **diff})
                if segments and segments[-1]["pixelSHA256"] == record["pixelSHA256"]:
                    segments[-1]["durationNs"] += duration
                    segments[-1]["lastSample"] = record["sample"]
                    segments[-1]["sampleCount"] += 1
                else:
                    segments.append({"file": record["file"], "pixelSHA256": record["pixelSHA256"],
                                     "firstSample": record["sample"], "lastSample": record["sample"],
                                     "sampleCount": 1, "durationNs": duration})
                if previous is not None:
                    previous.close()
                previous, previous_record = image, record
        finally:
            if previous is not None:
                previous.close()
        write_json(run / "frame-manifest.json", {"clockAnchor": capture["clockAnchor"],
                   "timingInterpretation": LIMITATIONS[2], "samplingEndNs": capture["samplingEndNs"],
                   "samples": records, "animationSegments": segments})
        write_csv(run / "frame-manifest.csv", records,
                  ("sample", "file", "window", "requestNs", "completeNs", "midpointNs", "qmpRoundTripUs", "relativeMidpointMs",
                   "estimatedUnixMidpointNs", "displayDurationNs", "width", "height", "bytes", "rawSHA256", "pixelSHA256"))
        write_json(run / "frame-differences.json", differences)
        write_csv(run / "frame-differences.csv", differences,
                  ("fromSample", "toSample", "midpointGapMs", "changedPixels", "changedPixelsGT5", "changedPercent", "meanAbsRGB", "maxAbsChannel", "pixels", "bbox"))
        report["rawBytes"] = total_bytes
        report["distinctPixelHashes"] = len({record["pixelSHA256"] for record in records})
        report["consecutivePixelStates"] = len(segments)
        report["qmpRoundTripUs"] = distribution([record["qmpRoundTripUs"] for record in records])
        gaps = [(right["midpointNs"] - left["midpointNs"]) / 1000 for left, right in zip(records, records[1:])]
        report["sampleMidpointGapUs"] = distribution(gaps)
        report["differenceSummary"] = {
            "changedPairs": sum(item["changedPixels"] > 0 for item in differences),
            "changedPixels": distribution([item["changedPixels"] for item in differences]),
            "meanAbsRGB": distribution([item["meanAbsRGB"] for item in differences]),
        }
        coverage = {}
        for window in capture.get("captureWindows", []):
            selected = [record for record in records if record["window"] == window["label"]]
            coverage[window["label"]] = {**window, "distinctPixels": len({item["pixelSHA256"] for item in selected})}
        report["windowSampleAnalysis"] = coverage
        # Save real, unannotated full-resolution framebuffer evidence after QEMU exits.
        for label, filename in (("beforeSaveSample", "before-default-save.png"),
                                ("feedbackSample", "default-save-zh.png")):
            index = capture.get(label)
            if index is not None:
                with Image.open(local_file(run, records[index]["file"])) as source:
                    source.convert("RGB").save(run / filename)
        before_index, after_index = capture.get("beforeSaveSample"), capture.get("feedbackSample")
        if before_index is None or after_index is None:
            raise CaptureFailure("Save-feedback capture was not completed")
        with Image.open(run / "before-default-save.png") as left, Image.open(run / "default-save-zh.png") as right:
            box = footer_box(right.size)
            before_footer, after_footer = left.convert("RGB").crop(box), right.convert("RGB").crop(box)
            footer_diff = difference(before_footer, after_footer)
            after_footer.save(run / "default-save-zh-status.png")
        report["savedDefaultFeedback"] = {
            "fullFrame": "default-save-zh.png", "fullFrameSHA256": sha_file(run / "default-save-zh.png"),
            "statusCrop": "default-save-zh-status.png", "statusCropSHA256": sha_file(run / "default-save-zh-status.png"),
            "statusCropNativeBox": box, "statusDifference": footer_diff,
            "languageEvidence": "real framebuffer from the approved build, whose src/ui_zh.h supplies Chinese status masks; no OCR assertion",
            "imageEnvironmentReadback": capture.get("choiceEnvAfter"),
        }
        cancel = capture.get("countdownCancellation", {})
        cancel_raw = local_file(run, cancel.get("frame", "s/countdown-cancelled-after16s.ppm"))
        with Image.open(cancel_raw) as source:
            source.convert("RGB").save(run / "countdown-cancelled-after16s.png")
        cancel_png = run / "countdown-cancelled-after16s.png"
        from candidate_qemu import picker_probe
        cancel_probe = picker_probe(cancel_png)
        cancel["screenshot"] = "countdown-cancelled-after16s.png"
        cancel["screenshotSHA256"] = sha_file(cancel_png)
        cancel["rawSHA256"] = sha_file(cancel_raw)
        cancel["pickerProbeAfterWait"] = cancel_probe
        report["countdownCancellation"] = cancel
        report["animation"] = encode_webp(run, segments, width)
        write_json(run / "animation-segments.json", segments)
        diagnostics = serial["diagnostics"]
        expected = capture.get("expectedFinalSelection")
        default = diagnostics.get("TBUI_DEFAULT", [])
        selection = diagnostics.get("TBUI_SELECTION", [])
        stats = serial.get("stats")
        transition_events = [item for item in capture.get("keyEvents", []) if item["label"].startswith("transition-")]
        expected_wraps = [item for item in transition_events if item.get("expectedWrap")]
        wrap_directions = {item["qcodes"][0] for item in expected_wraps}
        rapid_events = [item for item in capture.get("keyEvents", []) if item["label"].startswith("rapid-")]
        rapid_gaps_ms = [(right["requestNs"] - left["completeNs"]) / 1_000_000
                         for left, right in zip(rapid_events, rapid_events[1:])]
        assertions = {
            "captureCompleted": capture.get("captureCompleted") is True,
            "ten360msWindowsCompleted": sum(item["label"].startswith("transition-") and item["requestedDurationMs"] == 360 for item in capture.get("captureWindows", [])) == len(TRANSITIONS),
            "bothCarouselWrapDirectionsRequested": len(transition_events) == len(TRANSITIONS) and len(expected_wraps) == 2 and wrap_directions == {"right", "left"},
            "rapidReversalRequested": len(rapid_events) == 3 and [item["qcodes"][0] for item in rapid_events] == ["right", "left", "right"],
            "rapidKeyGapsUnder360ms": len(rapid_gaps_ms) == 2 and all(0 <= gap < 360 for gap in rapid_gaps_ms),
            "allRawSamplesPreserved": all(local_file(run, record["file"]).is_file() for record in records),
            "hasRealPixelMotion": report["distinctPixelHashes"] >= 8 and report["differenceSummary"]["changedPairs"] >= 7,
            "serialHasFrameRecords": serial["frameCount"] > 0,
            "serialNoMalformedFrames": not serial["malformedFrameLines"],
            "serialNoDiagnosticDrops": bool(stats and len(stats) == 2 and stats[0] == serial["frameCount"] and stats[1] == 0),
            "serialExitObserved": serial["exit"] is not None,
            "savedExpectedDefault": len(default) == 4 and default[:3] == [expected, 1, 1],
            "finalSelectionExpected": selection == [expected, 0],
            "syntheticFATReadbackExpected": capture.get("saveReadbackMatches") is True,
            "saveFeedbackStatusChanged": footer_diff["changedPixelsGT5"] >= 80,
            "inputCancelledCountdownBeyond15s": cancel.get("candidateDidNotExit") is True
                and cancel.get("elapsedSinceFirstInputMs", 0) >= 16000 and cancel_probe["pickerHeuristic"],
        }
        report["assertions"] = assertions
        if not all(assertions.values()):
            raise CaptureFailure("Evidence checks failed: " + ", ".join(name for name, ok in assertions.items() if not ok))
        report["status"] = "CANDIDATE_QEMU_CONTINUOUS_CAPTURE_NOT_PHYSICAL"
        # The inventory hashes artifacts, not itself or report.json (no circular digest).
        inventory = {}
        for filename in ("capture.json", "frame-manifest.json", "frame-manifest.csv", "frame-differences.json", "frame-differences.csv",
                         "serial-analysis.json", "serial-frames.csv", "animation-segments.json", "carousel-timestamped.webp",
                         "before-default-save.png", "default-save-zh.png", "default-save-zh-status.png",
                         "countdown-cancelled-after16s.png", "s/countdown-cancelled-after16s.ppm", "s/serial.log"):
            path = run / filename
            if path.is_file():
                inventory[filename] = {"sha256": sha_file(path), "bytes": path.stat().st_size}
        write_json(run / "artifact-hashes.json", inventory)
        report["artifactInventory"] = "artifact-hashes.json"
        return report
    except BaseException as exc:
        report["status"] = "CANDIDATE_QEMU_CONTINUOUS_ANALYSIS_FAILED"
        report["analysisError"] = repr(exc)
        raise
    finally:
        report["analysisFinishedAt"] = now_iso()
        write_json(run / "report.json", report)
        print(json.dumps({"status": report.get("status"), "report": str(run / "report.json"),
                          "samples": len(records), "physicalUEFITest": False}, ensure_ascii=False), flush=True)


def run_capture(args: argparse.Namespace) -> Path:
    # Only this explicit capture branch imports the existing isolated runner.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "tests"))
    import candidate_qemu as cq
    cq.ensure_dependencies()
    expected_hash = args.expected_picker_sha256.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        raise CaptureFailure("--expected-picker-sha256 must be the owner's 64-digit build hash")
    if sha_file(cq.STAGED_EFI) != expected_hash:
        raise CaptureFailure("Staged Picker.efi does not match the owner-approved SHA256; QEMU was not started")
    staged = cq.staged_baseline()
    staged_parsed = cq.parse_env(staged)
    initial = CHOICES.index(staged_parsed.get("default") or "windows")
    cq.safe_path(RESULTS, output=True, directory=True, must_exist=False).mkdir(parents=True, exist_ok=True)
    run = cq.safe_path(RESULTS / ("cc-" + uuid.uuid4().hex[:10]), output=True, directory=True, must_exist=False)
    run.mkdir(exist_ok=False)
    report = cq.base_report(run, "motion-continuous", None)
    report.update({"captureStartedAt": now_iso(), "captureCompleted": False,
                   "approvedPickerSHA256": expected_hash, "captureScriptSHA256": sha_file(Path(__file__)),
                   "initialSelection": initial, "inputChoiceEnv": staged_parsed,
                   "fullPixelFrameCoverage": False, "limitations": LIMITATIONS,
                   "capturePolicy": "continuous synchronous QMP raw PPM; all pixel processing after stop_machine",
                   "maxRawMiB": args.max_raw_mib, "maxSamples": args.max_samples})
    process = qmp = sampler = None
    original_cwd = Path.cwd()
    try:
        image, receipt = cq.make_image(run, staged)
        report["isolatedFAT"] = receipt
        report["image"] = str(image)
        # QEMU inherits the ASCII run root as cwd; relative QMP filenames stay
        # short and resolve to the same s/ tree consumed by offline analysis.
        os.chdir(run)
        process, qmp, _vars, command = cq.launch_machine(run / "s", image, qemu_cwd=run)
        report["command"] = command
        report["qemuWorkingDirectory"] = str(run)
        report["qmpFilenameExample"] = "s/r/f000000.ppm"
        (run / "s" / "r").mkdir()
        report["boot"] = wait_for_raw_picker(cq, qmp, process, run, args.boot_timeout)
        estimated_bytes = (run / "s" / "boot.ppm").stat().st_size
        if shutil.disk_usage(run).free < max(512 * 1024 * 1024, estimated_bytes * 48):
            raise CaptureFailure("Insufficient free space for retained raw frame evidence")
        if sha_file(cq.STAGED_EFI) != expected_hash or cq.read_fat_file(image, "EFI/BOOT/BOOTX64.EFI") != cq.STAGED_EFI.read_bytes():
            raise CaptureFailure("Approved binary changed during synthetic-image creation")
        before_ns = time.perf_counter_ns()
        unix_ns = time.time_ns()
        after_ns = time.perf_counter_ns()
        report["clockAnchor"] = {"unixNs": unix_ns, "perfCounterNs": (before_ns + after_ns) // 2,
                                 "anchorBracketNs": after_ns - before_ns,
                                 "perfCounter": vars(time.get_clock_info("perf_counter"))}
        sampler = RawSampler(qmp, process, args, estimated_bytes)
        sampler.window("warmup", 80_000_000)
        selection = initial
        for number, direction in enumerate(TRANSITIONS, 1):
            previous = selection
            selection = (selection + (1 if direction == "right" else -1)) % len(MAIN_CHOICES)
            label = f"transition-{number:02d}-{direction}"
            event = sampler.key(direction, label, selection)
            event["expectedFrom"] = previous
            event["expectedWrap"] = (previous == len(MAIN_CHOICES) - 1 and selection == 0) or (previous == 0 and selection == len(MAIN_CHOICES) - 1)
            sampler.window(label, WINDOW_NS, event["completeNs"])
            sampler.window(f"settle-{number:02d}", SETTLE_NS)
        rapid_events = []
        for number, direction in enumerate(("right", "left", "right"), 1):
            selection = (selection + (1 if direction == "right" else -1)) % len(MAIN_CHOICES)
            label = f"rapid-{number:02d}-{direction}"
            event = sampler.key(direction, label, selection)
            rapid_events.append(event)
            if number < 3:
                # Deliberately create a fast reversal without framebuffer I/O
                # between key events; screenshots begin after the last retarget.
                time.sleep(RAPID_NS / 1_000_000_000)
        sampler.window("rapid-combined", WINDOW_NS + SETTLE_NS, rapid_events[-1]["completeNs"])
        # The rapid sequence can land on FirPE or gear. Move to Windows before
        # saving so every capture still demonstrates an OS-only default save.
        if selection >= len(CHOICES):
            for number in range((len(MAIN_CHOICES) - selection) % len(MAIN_CHOICES)):
                selection = (selection + 1) % len(MAIN_CHOICES)
                event = sampler.key("right", f"return-to-os-{number + 1:02d}", selection)
                sampler.window(f"return-to-os-{number + 1:02d}", WINDOW_NS + SETTLE_NS, event["completeNs"])
        report["expectedFinalSelection"] = selection
        report["beforeSaveSample"] = sampler.take("before-save")["sample"]
        save_event = sampler.save_default(args.ctrl)
        sampler.window("save-feedback", 520_000_000, save_event["completeNs"])
        report["feedbackSample"] = sampler.records[-1]["sample"]
        report["samplingEndNs"] = sampler.end_ns
        # Stay in this already-running session beyond the original 15-second
        # deadline. Arrow input must cancel auto-launch; this adds no samples
        # or pixel analysis to the continuous hot loop.
        first_input_ns = sampler.events[0]["completeNs"]
        cancel_deadline = first_input_ns + 16_000_000_000
        cancel_wait_start_ns = time.perf_counter_ns()
        while time.perf_counter_ns() < cancel_deadline:
            if process.poll() is not None or "TBUI_EXIT" in cq.serial_text(run / "s"):
                raise CaptureFailure("Countdown auto-launched after keyboard input should have cancelled it")
            time.sleep(.05)
        cancel_capture_started_ns = time.perf_counter_ns()
        qmp.call("screendump", {"filename": "s/countdown-cancelled-after16s.ppm"})
        cancel_frame_ns = time.perf_counter_ns()
        cancel_serial = cq.serial_text(run / "s")
        report["countdownCancellation"] = {
            "input": "right", "firstInputCompleteNs": first_input_ns,
            "waitStartNs": cancel_wait_start_ns, "waitEndNs": cancel_frame_ns,
            "frameRequestStartNs": cancel_capture_started_ns, "frameRequestCompleteNs": cancel_frame_ns,
            "elapsedSinceFirstInputMs": (cancel_frame_ns - first_input_ns) / 1e6,
            "processAlive": process.poll() is None,
            "serialExitAbsent": "TBUI_EXIT" not in cancel_serial,
            "candidateDidNotExit": process.poll() is None and "TBUI_EXIT" not in cancel_serial,
            "frame": "s/countdown-cancelled-after16s.ppm",
        }
        # Only after the hot loop: Escape flushes buffered guest TBUI_FRAME data.
        text, waited = cq.close_picker_with_escape(run / "s", process, qmp)
        report["exitWaitSeconds"] = waited
        report["serialBytes"] = len(text.encode("utf-8", "replace"))
        report["captureCompleted"] = True
    except BaseException as exc:
        report["captureError"] = repr(exc)
        raise
    finally:
        cq.stop_machine(process, qmp)
        os.chdir(original_cwd)
        report["qemuStoppedBeforeOfflineAnalysis"] = process is None or process.poll() is not None
        report["captureFinishedAt"] = now_iso()
        report["samples"] = sampler.records if sampler is not None else []
        report["captureWindows"] = sampler.windows if sampler is not None else []
        report["keyEvents"] = sampler.events if sampler is not None else []
        if sampler is not None and "samplingEndNs" not in report:
            report["samplingEndNs"] = sampler.end_ns
        if "image" in report:
            try:
                observed = cq.read_fat_file(Path(report["image"]), "EFI/TribootSnap/choice.env")
                report["choiceEnvAfter"] = cq.parse_env(observed)
                report["saveReadbackMatches"] = (report["choiceEnvAfter"].get("choice") == "none"
                    and report["choiceEnvAfter"].get("default") == CHOICES[report.get("expectedFinalSelection", initial)])
            except Exception as exc:
                report["readbackError"] = repr(exc)
        report["status"] = "RAW_CAPTURE_READY_FOR_OFFLINE" if report["captureCompleted"] else "RAW_CAPTURE_FAILED"
        write_json(run / "capture.json", report)
        print(json.dumps({"status": report["status"], "run": str(run), "samples": len(report["samples"]),
                          "offlineCommandSuffix": f"--offline-run {run.name}"}, ensure_ascii=False), flush=True)
    return run


def argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--expected-picker-sha256", help="Owner-approved staged Picker.efi SHA256, required for capture")
    parser.add_argument("--offline-run", help="Analyze an existing cc-0123456789 run under the approved ASCII output root; no QEMU")
    parser.add_argument("--capture-only", action="store_true", help="Stop after raw capture; encode later with --offline-run")
    parser.add_argument("--max-samples", type=int, default=600, help="Fail, rather than silently drop samples, at this bound")
    parser.add_argument("--max-raw-mib", type=int, default=6144, help="Estimated raw PPM safety bound (default 6 GiB)")
    parser.add_argument("--max-width", type=int, default=1280, help="Lossless WebP width; 0 preserves native size; all raw/PNG stay native")
    parser.add_argument("--boot-timeout", type=float, default=55.0)
    parser.add_argument("--ctrl", choices=("left", "right"), default="right")
    return parser


def main() -> int:
    parser = argument_parser()
    args = parser.parse_args()
    if not 64 <= args.max_samples <= 2000 or not 512 <= args.max_raw_mib <= 16384:
        parser.error("Raw safety bounds: 64..2000 samples, 512..16384 MiB")
    if args.max_width != 0 and not 640 <= args.max_width <= 2560:
        parser.error("--max-width must be 0 (native), or 640..2560")
    if not 10 <= args.boot_timeout <= 120:
        parser.error("--boot-timeout must be 10..120 seconds")
    if args.offline_run:
        if not re.fullmatch(r"cc-[0-9a-f]{10}", args.offline_run):
            parser.error("--offline-run accepts only this runner's short cc-0123456789 directory name")
        if args.capture_only:
            parser.error("--capture-only cannot be combined with --offline-run")
        run = RESULTS / args.offline_run
    else:
        if not args.expected_picker_sha256:
            parser.error("Capture requires --expected-picker-sha256 from the candidate owner")
        run = run_capture(args)
        if args.capture_only:
            return 0
    offline_analysis(run, args.max_width)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
