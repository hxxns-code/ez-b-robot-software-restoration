"""Probe ARC against each firmware profile offered by the EZ-B Emulator.

    py -B fixed\\simulation\\firmware_probe.py

This is a compatibility probe, not a pass/fail scenario set. For every firmware
profile in the emulator's "EZ-B Version" list it starts a fresh emulator and a
fresh ARC on a temporary copy of the daily-use project, tries to connect, and
records what happened. When ARC connects, it clears the log, leaves the fake ADC
at 0 for 1 s, sets it to 4095 for 8 s (motion/dark branch) and returns it to 0
for 1 s, then records the emulator commands and any ARC message boxes.

Results are written to fixed\\simulation\\reports\\<stamp>-FIRMWARE-profiles\\.
Only emulator-tier behaviour is observed; no physical EZ-B or robot is used.
"""
import ctypes
import datetime as dt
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
REPORT_DIR = os.path.join(HERE, "reports")
PROJECT = os.path.normpath(os.path.join(HERE, "..", "daily-use", "Hexe - Daily Use.EZB"))
EVENT_RE = re.compile(r"^(\d\d):(\d\d):(\d\d\.\d+)\s*-\s*(.*)$")
PROFILES = [
    "EZB_v3_BootLoader",
    "EZB_v4_OS_With_Comm_1",
    "EZB_v4_OS_With_Comm_2",
    "Client_Already_Connected",
    "EZB_v4_OS_IoTiny",
    "EZB_v3_OS",
    "CapabilityController",
    "Unknown",
]


def log(msg):
    print(msg, flush=True)


def event_commands(text):
    commands = []
    for line in text.splitlines():
        match = EVENT_RE.match(line.strip())
        if match:
            commands.append(match.group(4))
    return commands


def count_types(commands):
    counts = {}
    for command in commands:
        key = command.split(" = ")[0]
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text)


def run_profile(firmware, report_dir):
    result = {"firmware_requested": firmware}
    temp_dir = os.path.join(
        os.environ.get("TEMP", "."), "witch-sil", "firmware-probe-" + safe_name(firmware))
    emulator = arc = None
    raw_log = ""
    try:
        foreign = env.foreign_sessions()
        if foreign:
            raise env.EnvironmentError(
                "ARC or the emulator is already running (pid, name): %s" % foreign)
        project = env.make_temp_project(PROJECT, temp_dir)
        if not project["only_connection_ports_changed"]:
            raise env.EnvironmentError("temporary project copy differs outside <ConnectionPorts>")

        t = time.time()
        emulator = env.Emulator(env.ARC_DIR).start(firmware=firmware)
        result["emulator_start_s"] = round(time.time() - t, 1)
        result["firmware_reported"] = emulator.firmware
        result["available_firmware"] = emulator.available_firmware
        emulator.set_adc(0)

        t = time.time()
        arc = env.Arc(env.ARC_DIR, project["path"]).start()
        result["arc_load_s"] = round(time.time() - t, 1)
        result["arc_version"] = arc.version()

        dismissed = []
        last = None
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            got = arc.dismiss_known_dialogs()
            if got:
                dismissed.extend(got)
                last = time.monotonic()
            elif last is not None and time.monotonic() - last >= 2.0:
                break
            time.sleep(0.25)
        result["arc_dialogs_dismissed"] = dismissed
        result["speech_recognition_available"] = not dismissed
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
        interesting = [c for c in handshake
                       if any(k in c for k in ("Firmware", "Clock Speed", "Ping"))
                       or "EZ-B v" in c][:20]
        result["handshake_examples"] = interesting
        result["handshake_tail"] = handshake[-15:]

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
                    "EZ-B v4 Command", "Audio Stream Cmd", "Audio Load",
                    "Reading 256 bytes"))
            ][:40]
            result["arc_ready_at_end"] = arc.ready()
            result["arc_message_boxes_at_end"] = arc.message_boxes()
        raw_log = (
            "=== handshake log (before clear) ===\n" + (handshake_text or "") +
            "\n=== probe log (after clear: ADC 0 1 s, 4095 8 s, 0 1 s) ===\n" + (probe_text or "")
        )
        result["log_file"] = "emulator-%s.txt" % safe_name(firmware)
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
        REPORT_DIR, started.strftime("%Y%m%d-%H%M%S") + "-FIRMWARE-profiles")
    os.makedirs(report_dir, exist_ok=True)
    report = {
        "kind": "firmware-profile probe",
        "started": started.isoformat(timespec="seconds"),
        "scope": "ARC + EZ-B Emulator compatibility probe; not pass/fail; not the physical robot",
        "project": PROJECT,
        "arc_exe": {"version": env.file_version(env.ARC_EXE), "sha256": env.sha256(env.ARC_EXE)},
        "emulator_exe": {"version": env.file_version(env.EMULATOR_EXE),
                         "sha256": env.sha256(env.EMULATOR_EXE)},
        "profiles": [],
    }
    rc = 0
    try:
        for firmware in PROFILES:
            log("probing firmware profile %s ..." % firmware)
            result = run_profile(firmware, report_dir)
            report["profiles"].append(result)
            if result.get("error"):
                rc = 1
            log("  %s -> connected=%s%s" % (
                firmware, result.get("connected"),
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
