"""Probe the fixed project variants against the EZ-B Emulator.

    py -B fixed\\simulation\\project_probe.py

For each `.EZB` file under fixed\\ (except the originals in the parent folder
and backups) this loads a temporary copy, rewrites only the connection slots to
127.0.0.1:23 and opens it in ARC against the emulator. It records ARC dialogs,
connection, handshake, then clears the log and holds the shared fake ADC at 0
for 1 s, 4095 for 8 s and 0 for 1 s, recording the resulting commands and any
ARC message boxes. This is a compatibility probe, not a pass/fail scenario set;
results are emulator-tier only and not hardware evidence.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import traceback

sys.dont_write_bytecode = True

import environment as env
import win32

HERE = os.path.dirname(os.path.abspath(__file__))
FIXED = os.path.normpath(os.path.join(HERE, ".."))
REPORT_DIR = os.path.join(HERE, "reports")
EVENT_RE = re.compile(r"^(\d\d):(\d\d):(\d\d\.\d+)\s*-\s*(.*)$")
PROJECTS = [
    ("fixed-bewegungsmelder-ohne-kamera", "Hexe mit Bewegungsmelder ohne Kamera.EZB"),
    ("fixed-bewegungsmelder-und-kamera", "Hexe mit Bewegungsmelder und Kamera.EZB"),
    ("daily-emulator-test", os.path.join("daily-use", "Hexe - Emulator Test.EZB")),
    ("emulator-test-old", os.path.join("emulator-test", "Hexe - Emulator Test.EZB")),
    ("daily-use-baseline", os.path.join("daily-use", "Hexe - Daily Use.EZB")),
]


def log(msg):
    print(msg, flush=True)


def event_commands(text):
    out = []
    for line in text.splitlines():
        match = EVENT_RE.match(line.strip())
        if match:
            out.append(match.group(4))
    return out


def count_types(commands):
    counts = {}
    for command in commands:
        key = command.split(" = ")[0]
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text)


def handle_dialogs(arc):
    """Answer the two known pre-connect ARC prompts; return their texts."""
    handled = []
    for top in arc._boxes():
        joined = env._box_text(top)
        buttons = [c for c in win32.children(top) if env._is_button(c)]
        labels = [(env._label(b), b) for b in buttons]
        target = None
        if "Voice recognition was not able to start" in joined:
            for label, button in labels:
                if label.lower() == "ok":
                    target = button
                    break
        elif "Do not upgrade" in joined or "More than 10 speech recognition phrases" in joined:
            for label, button in labels:
                low = label.lower()
                if "do not upgrade" in low or "continue using" in low:
                    target = button
                    break
        if target is not None:
            win32.click(target)
            handled.append(joined)
    return handled


def run_project(label, rel_path, report_dir):
    path = os.path.join(FIXED, rel_path)
    raw = open(path, "rb").read()
    result = {
        "label": label,
        "path": rel_path.replace("\\", "/"),
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest().upper(),
    }
    temp_dir = os.path.join(os.environ.get("TEMP", "."), "witch-sil", "project-probe-" + safe_name(label))
    emulator = arc = None
    raw_log = ""
    try:
        foreign = env.foreign_sessions()
        if foreign:
            raise env.EnvironmentError("ARC or the emulator is already running: %s" % foreign)
        project = env.make_temp_project(path, temp_dir)
        if not project["only_connection_ports_changed"]:
            raise env.EnvironmentError("temporary project copy differs outside <ConnectionPorts>")

        t = time.time()
        emulator = env.Emulator(env.ARC_DIR).start()
        result["emulator_start_s"] = round(time.time() - t, 1)
        result["emulator_firmware"] = emulator.firmware
        emulator.set_adc(0)

        t = time.time()
        arc = env.Arc(env.ARC_DIR, project["path"])
        arc.start()
        result["arc_load_s"] = round(time.time() - t, 1)
        result["arc_version"] = arc.version()
        result["arc_load_prompts"] = list(getattr(arc, "load_prompts", []))

        dismissed = []
        last = None
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            got = handle_dialogs(arc)
            if got:
                dismissed.extend(got)
                last = time.monotonic()
            elif last is not None and time.monotonic() - last >= 2.0:
                break
            time.sleep(0.25)
        result["arc_dialogs_dismissed"] = dismissed
        result["speech_recognition_available"] = not any(
            "Voice recognition" in text for text in dismissed)
        result["arc_ready_before_connect"] = arc.wait_until_ready(15)

        t = time.time()
        connected = bool(arc.connect(timeout_s=12))
        result["connected"] = connected
        result["connect_s"] = round(time.time() - t, 1)
        result["arc_message_boxes_after_connect"] = arc.message_boxes()
        time.sleep(1.5)

        handshake_text = emulator.read_log()
        handshake = event_commands(handshake_text)
        result["handshake_event_count"] = len(handshake)
        result["handshake_event_types"] = count_types(handshake)
        result["handshake_head"] = handshake[:20]

        probe_text = ""
        if connected:
            emulator.clear_log()
            time.sleep(1.0)
            emulator.set_adc(0)
            time.sleep(1.0)
            emulator.set_adc(4095)
            time.sleep(8.0)
            emulator.set_adc(0)
            time.sleep(1.0)
            probe_text = emulator.read_log()
            commands = event_commands(probe_text)
            result["probe_event_count"] = len(commands)
            result["probe_event_types"] = count_types(commands)
            result["probe_examples"] = [
                c for c in commands
                if not any(c.startswith(p) for p in (
                    "Get ADC Value", "Get CPU Temp", "Get Battery Voltage",
                    "EZB v4 Command", "Audio Stream Cmd", "Audio Load",
                    "Reading 256 bytes"))
            ][:40]
            result["arc_ready_at_end"] = arc.ready()
            result["arc_message_boxes_at_end"] = arc.message_boxes()
        raw_log = (
            "=== handshake log (before clear) ===\n" + (handshake_text or "") +
            "\n=== probe log (after clear: ADC 0 1 s, 4095 8 s, 0 1 s) ===\n" + (probe_text or "")
        )
        result["log_file"] = "emulator-%s.txt" % safe_name(label)
    except Exception as exc:
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
        result["traceback"] = traceback.format_exc()
        log("  ERROR: %s" % result["error"])
    finally:
        shutdown = []
        for proc in (arc, emulator):
            if proc is not None:
                try:
                    shutdown.append(proc.stop())
                except Exception as exc:
                    shutdown.append({"name": type(proc).__name__, "closed": "error: %s" % exc})
        result["shutdown"] = shutdown
        result["temporary_project_removed"] = env.remove_temp_project(temp_dir)
        result["leftover_processes"] = env.foreign_sessions()
        if "log_file" in result:
            with open(os.path.join(report_dir, result["log_file"]), "w", encoding="utf-8") as handle:
                handle.write(raw_log)
    return result


def main():
    started = dt.datetime.now()
    if env.foreign_sessions():
        log("ARC or the emulator is already running: %s" % env.foreign_sessions())
        return 1
    report_dir = os.path.join(
        REPORT_DIR, started.strftime("%Y%m%d-%H%M%S") + "-PROJECT-variants")
    os.makedirs(report_dir, exist_ok=True)
    report = {
        "kind": "project-variant probe",
        "started": started.isoformat(timespec="seconds"),
        "scope": "ARC + EZ-B Emulator compatibility probe; not pass/fail; not the physical robot",
        "arc_exe": {"version": env.file_version(env.ARC_EXE), "sha256": env.sha256(env.ARC_EXE)},
        "emulator_exe": {"version": env.file_version(env.EMULATOR_EXE),
                         "sha256": env.sha256(env.EMULATOR_EXE)},
        "projects": [],
    }
    rc = 0
    try:
        for label, rel_path in PROJECTS:
            log("probing project %s ..." % rel_path)
            result = run_project(label, rel_path, report_dir)
            report["projects"].append(result)
            if result.get("error"):
                rc = 1
            log("  %s -> connected=%s%s" % (
                label, result.get("connected"),
                "  error: %s" % result["error"] if result.get("error") else
                "  probe events=%s  boxes=%s" % (
                    result.get("probe_event_count"),
                    result.get("arc_message_boxes_at_end"))))
    finally:
        report["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        report["leftover_processes"] = env.foreign_sessions()
        with open(os.path.join(report_dir, "report.json"), "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
        log("report: %s" % report_dir)
    return rc


if __name__ == "__main__":
    sys.exit(main())
