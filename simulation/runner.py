"""Software-in-the-loop runner: real ARC + real EZ-B Emulator + the real project.

    py fixed\\simulation\\runner.py                 # all scenarios
    py fixed\\simulation\\runner.py --scenario SIM-006

Each run starts its own emulator and ARC, loads a temporary copy of the project
that points at the emulator, executes the scenario steps, checks the emulator's
command log against the scenario's expectations, writes a report and closes the
two programs it started. It never touches a running ARC session it did not
start, and it never changes a project file.

Exit code 0 means every scenario passed or reproduced only a documented known
limitation (an expectation marked with known_limitation that failed as
expected). With --strict, only fully passing scenarios count.

The results describe ARC's behaviour against the emulator. They are not a test
of the physical robot.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import time
import traceback

sys.dont_write_bytecode = True    # keep the project folder free of __pycache__

import yaml

import environment as env
import win32

HERE = os.path.dirname(os.path.abspath(__file__))
SCENARIO_DIR = os.path.join(HERE, "scenarios")
REPORT_DIR = os.path.join(HERE, "reports")
EVENT_RE = re.compile(r"^(\d\d):(\d\d):(\d\d\.\d+)\s*-\s*(.*)$")


def log(msg):
    print(msg, flush=True)


def parse_events(text, run_start):
    """Emulator log text -> [(unix time, command)]."""
    events = []
    for line in text.splitlines():
        match = EVENT_RE.match(line.strip())
        if not match:
            continue
        h, m, s, command = match.groups()
        today = dt.datetime.fromtimestamp(run_start)
        stamp = dt.datetime(today.year, today.month, today.day, int(h), int(m))
        when = stamp.timestamp() + float(s)
        if when < run_start - 3600:          # the run crossed midnight
            when += 86400
        events.append((when, command))
    return events


class Run:
    def __init__(self, scenario):
        self.scenario = scenario
        self.start = time.time()
        self.steps = []
        self.connection = []                  # [(unix time, connected)]
        self.monitor_stop = False

    # -- evidence helpers -------------------------------------------------
    def _monitor(self, arc):
        def sample():
            self.connection.append((time.time(), arc.is_connected()))
            return self.monitor_stop
        win32.wait_for(sample, timeout_s=24 * 3600, poll_s=0.5)

    def connection_at(self, when):
        """Last sampled connection state at or before `when`."""
        states = [c for t, c in self.connection if t <= when]
        return states[-1] if states else None

    def label_time(self, label):
        for step in self.steps:
            if step.get("label") == label:
                return step["time"]
        raise KeyError("scenario has no step labelled %r" % label)

    def run_steps(self, arc, emulator):
        adc_values = self.scenario.get("adc", {})
        for n, step in enumerate(self.scenario.get("steps", []), 1):
            record = {"step": n}
            record.update(step)
            if "wait" in step:
                time.sleep(float(step["wait"]))
                record["result"] = "waited %.1f s" % float(step["wait"])
            elif "adc" in step:
                value = step["adc"]
                if isinstance(value, str):
                    value = adc_values[value]
                record["result"] = "set" if emulator.set_adc(value) else "NOT set"
            elif step.get("do") == "disconnect":
                record["result"] = "disconnected" if arc.disconnect() else "still connected"
            elif step.get("do") == "arc_button":
                ok = arc.click_script_button(step["script"], step.get("button", "Start"))
                record["result"] = "clicked" if ok else "button NOT found"
            else:
                raise ValueError("unknown step %r" % step)
            record["time"] = time.time()      # after the action, for adc/disconnect
            self.steps.append(record)
            log("  [%5.1f s] %s" % (record["time"] - self.start, record))

    # -- checks -----------------------------------------------------------
    def check(self, name, arc, emulator):
        """Evaluate one expectation. Returns (status, detail)."""
        if name.get("source") == "video":
            events = parse_events(emulator.read_video_log(), self.start)
        else:
            events = parse_events(emulator.read_log(), self.start)
        anchor = self.label_time(name["after"]) if "after" in name else self.start
        begin = anchor + float(name.get("from", 0))
        end = begin + float(name.get("within", 1))
        window = [(t, c) for t, c in events if begin <= t <= end]

        if "requires" in name:
            # e.g. "no Set Off while dark" only means something once the eyes
            # were actually switched on in this window.
            absent = [p for p in name["requires"]
                      if not any(c.startswith(p) for _, c in window)]
            if absent:
                return "inconclusive", "not exercised: missing %s" % absent
        if "requires_anywhere" in name:
            # Like requires, but looks at the whole run: for follow-up checks
            # that only mean something if an earlier check actually happened.
            absent = [p for p in name["requires_anywhere"]
                      if not any(c.startswith(p) for t, c in events if t >= self.start)]
            if absent:
                return "inconclusive", "not exercised: missing %s" % absent

        if "until_event" in name:
            # e.g. "until the watchdog reconnects": the window ends at the first
            # matching event if that is earlier than the fixed end.
            stops = [t for t, c in events if t > begin and c.startswith(name["until_event"])]
            if stops:
                end = min(end, stops[0])
                window = [(t, c) for t, c in events if begin <= t <= end]
                if end - begin < 1.0:
                    return "inconclusive", "only %.1f s between window start and %r" % (
                        end - begin, name["until_event"])
        detail_window = "%.1f s window" % (end - begin)

        if "at_end_of_window" in name or "at_end" in name:
            wanted = name.get("at_end_of_window") or name["at_end"]
            when = end if "at_end_of_window" in name else time.time()
            state = self.connection_at(when)
            ok = state is (wanted == "connection_established")
            return ("pass" if ok else "fail",
                    "connection at %s: %s" % (
                        "window end" if "at_end_of_window" in name else "end of run", state))
        if "all_of" in name:
            missing = [p for p in name["all_of"] if not any(c.startswith(p) for _, c in window)]
            return ("pass" if not missing else "fail",
                    "missing %s" % missing if missing else "all %d found" % len(name["all_of"]))
        if "any_of" in name:
            hit = sorted({c for _, c in window if c.startswith(tuple(name["any_of"]))})
            return ("pass" if hit else "fail", "found %s" % hit[:4] if hit else "none found")
        if "none_of" in name:
            hits = sorted({c for _, c in window if c.startswith(tuple(name["none_of"]))})
            return ("fail" if hits else "pass",
                    "unexpected %s" % hits[:4] if hits else "none in " + detail_window)
        if "max_rate" in name:
            rule = name["max_rate"]
            count = sum(1 for _, c in window if c.startswith(rule["of"]))
            rate = count / float(end - begin)
            return ("pass" if rate <= rule["per_second"] else "fail",
                    "%.2f events/s (limit %.2f)" % (rate, rule["per_second"]))
        if "min_count" in name:
            rule = name["min_count"]
            count = sum(1 for _, c in window if c.startswith(rule["of"]))
            return ("pass" if count >= rule["count"] else "fail",
                    "%d matching events (need %d)" % (count, rule["count"]))
        if "files_appeared" in name:
            rule = name["files_appeared"]
            directory = os.path.normpath(os.path.join(SCENARIO_DIR, rule["dir"]))
            pattern = rule.get("pattern", "*")
            hits = []
            for path in glob.glob(os.path.join(directory, pattern)):
                try:
                    modified = os.path.getmtime(path)
                    size = os.path.getsize(path)
                except OSError:
                    continue
                if begin <= modified <= end:
                    hits.append("%s (%d bytes)" % (os.path.basename(path), size))
            need = int(rule.get("min_count", 1))
            return ("pass" if len(hits) >= need else "fail",
                    "appeared: %s" % sorted(hits)[:5] if hits
                    else "no %s in %s during %.1f s window" % (pattern, directory, end - begin))
        raise ValueError("unknown expectation %r" % name)

    def evaluate(self, arc, emulator):
        results = []
        for expect in self.scenario.get("expect", []):
            known = expect.get("known_limitation")
            try:
                status, detail = self.check(expect, arc, emulator)
            except Exception as exc:                    # a broken expectation is a result too
                status, detail = "error", "%s: %s" % (type(exc).__name__, exc)
            record = {"name": expect["name"], "status": status, "detail": detail}
            if known:
                record["known_limitation"] = known
                if status == "fail":
                    # an expected failure of a documented open issue is not a
                    # regression; it is reported as its own status.
                    record["status"] = "known-limitation"
                    record["limitation_reproduced"] = True
                elif status == "pass":
                    record["limitation_reproduced"] = False
                    record["detail"] = detail + " (known limitation %s not reproduced)" % known
            results.append(record)
            log("  %-16s %s (%s)" % (record["status"].upper(), record["name"], record["detail"]))
        return results


def load_scenarios(only=None):
    paths = sorted(f for f in os.listdir(SCENARIO_DIR) if f.endswith(".yaml"))
    scenarios = []
    for path in paths:
        with open(os.path.join(SCENARIO_DIR, path), encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
        data["_file"] = path
        scenarios.append(data)
    if only:
        scenarios = [s for s in scenarios if s["id"] == only]
    return scenarios


def run_scenario(scenario, project_override=None):
    run = Run(scenario)
    report = {
        "scenario": {"id": scenario["id"], "name": scenario["name"], "file": scenario["_file"]},
        "started": dt.datetime.now().isoformat(timespec="seconds"),
        "scope": "ARC + EZ-B Emulator; not the physical robot",
        "status": "error",
        "error": None,
        "arc_dialogs_dismissed": [],
        "speech_recognition_available": None,
        "known_limitations": [],
    }
    emulator = arc = None
    temp_dir = os.path.join(
        os.environ.get("TEMP", "."), "witch-sil",
        dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + scenario["id"],
    )
    try:
        foreign = env.foreign_sessions()
        if foreign:
            raise env.EnvironmentError(
                "ARC or the emulator is already running (pid, name): %s - "
                "close it first; this runner never stops a session it did not start" % foreign)
        source = project_override or os.path.normpath(
            os.path.join(SCENARIO_DIR, scenario["project"]))
        project = env.make_temp_project(source, temp_dir)
        report["project"] = project
        if not project["only_connection_ports_changed"]:
            raise env.EnvironmentError("temporary project copy differs outside <ConnectionPorts>")
        report["arc_exe"] = {"version": env.file_version(env.ARC_EXE), "sha256": env.sha256(env.ARC_EXE)}
        report["emulator_exe"] = {"version": env.file_version(env.EMULATOR_EXE),
                                  "sha256": env.sha256(env.EMULATOR_EXE)}
        report["python"] = sys.version.split()[0]

        t = time.time()
        log("starting emulator ...")
        emu_cfg = scenario.get("emulator") or {}
        emulator = env.Emulator(env.ARC_DIR)
        emulator.start(
            firmware=emu_cfg.get("firmware"),
            response_delay_ms=emu_cfg.get("response_delay_ms", 0),
            camera_server=bool(emu_cfg.get("camera_server", False)),
        )
        report["emulator_start_s"] = round(time.time() - t, 1)
        report["emulator_settings"] = {
            "firmware": emulator.firmware,
            "available_firmware": emulator.available_firmware,
            "response_delay_ms": emulator.response_delay_ms,
            "camera_server": emulator.camera_server,
        }
        emulator.set_adc(0)

        t = time.time()
        log("starting ARC with the temporary project copy ...")
        arc = env.Arc(env.ARC_DIR, project["path"])
        arc.start()
        report["arc_load_s"] = round(time.time() - t, 1)
        report["arc_version"] = arc.version()
        report["update_prompt_skipped"] = arc.skipped_update
        report["arc_message_boxes_at_load"] = arc.message_boxes()
        log("ARC %s loaded" % report["arc_version"])
        # Without a usable listening device ARC's VoiceRecognition skill shows
        # a modal "Voice recognition was not able to start" box 2-3 s after
        # the project loads. Dismiss it BEFORE connecting: in the runs of
        # 2026-12-28 closing the box after a connection had been made left
        # ARC's window unresponsive ~6 s later, while closing it before
        # connecting did not. With working speech recognition no box appears
        # and this waits only the grace period.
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
        report["arc_dialogs_dismissed"] = dismissed
        report["speech_recognition_available"] = not dismissed
        log("voice recognition: %s" % (
            "unavailable, error box dismissed before connecting" if dismissed
            else "no error box before connecting"))
        report["arc_ready_before_connect"] = arc.wait_until_ready(15)
        log("connecting row 0 ...")
        connect_started = time.time()
        connect_timeout = float(scenario.get("connect_timeout_s", 15))
        for attempt in range(1, 4):
            report["connect_attempts"] = attempt
            if arc.connect(timeout_s=connect_timeout):
                break
            log("connect attempt %d did not succeed; retrying ..." % attempt)
            arc.wait_until_ready(10)
            time.sleep(1.0)
        else:
            report["connect_s"] = round(time.time() - connect_started, 1)
            raise env.EnvironmentError("ARC could not connect to the emulator")
        report["connect_s"] = round(time.time() - connect_started, 1)
        time.sleep(1.5)       # let ARC finish initialising the board
        report["arc_message_boxes_after_connect"] = arc.message_boxes()
        # Before the log is cleared, keep what ARC sent while initialising the
        # board: these commands show ARC treated the emulator as an EZ-B v4.
        handshake = [c for _, c in parse_events(emulator.read_log(), time.time() - 120)
                     if "Clock Speed" in c or c.startswith("Get Firmware") or c == "Ping"]
        report["connect"] = {"v4_init_commands": handshake[:3],
                             "v4_init_command_count": len(handshake)}
        emulator.clear_log()
        run.start = time.time()
        run.connection = [(run.start, True)]

        import threading
        monitor = threading.Thread(target=run._monitor, args=(arc,), daemon=True)
        monitor.start()
        log("running %s ..." % scenario["id"])
        run.run_steps(arc, emulator)
        run.monitor_stop = True
        monitor.join(timeout=5)

        text = emulator.read_log()
        events = parse_events(text, run.start)
        report["event_count"] = len(events)
        report["event_types"] = _count_types(events)
        report["connection_always_up"] = (
            all(state for _, state in run.connection) if run.connection else None)
        report["arc_ready_at_end"] = arc.ready()
        results = run.evaluate(arc, emulator)
        report["arc_message_boxes_at_end"] = arc.message_boxes()
        report["checks"] = results
        statuses = [r["status"] for r in results]
        if any(s in ("fail", "error") for s in statuses):
            report["status"] = "fail"
        elif any(s == "known-limitation" for s in statuses):
            report["status"] = "known-limitation"
        elif not statuses or any(s == "inconclusive" for s in statuses):
            report["status"] = "inconclusive"
        else:
            report["status"] = "pass"
        report["known_limitations"] = sorted({
            r["known_limitation"] for r in results
            if r["status"] == "known-limitation" and r.get("known_limitation")})
        report["raw_emulator_log"] = text
        if emulator.camera_server:
            report["raw_video_log"] = emulator.read_video_log()
    except Exception as exc:
        report["error"] = "%s: %s" % (type(exc).__name__, exc)
        report["traceback"] = traceback.format_exc()
        log("ERROR: %s" % report["error"])
    finally:
        run.monitor_stop = True
        report["steps"] = run.steps
        shutdown = []
        for proc in (arc, emulator):
            if proc is not None:
                try:
                    shutdown.append(proc.stop())
                except Exception as exc:
                    shutdown.append({"name": type(proc).__name__, "closed": "error: %s" % exc})
        report["shutdown"] = shutdown
        report["temporary_project_removed"] = env.remove_temp_project(temp_dir)
        report["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        report["duration_s"] = round(time.time() - run.start, 1)
        report["leftover_processes"] = env.foreign_sessions()
        report_dir = os.path.join(
            REPORT_DIR, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + scenario["id"])
        os.makedirs(report_dir, exist_ok=True)
        raw = report.pop("raw_emulator_log", None)
        if raw is not None:
            with open(os.path.join(report_dir, "emulator-log.txt"), "w", encoding="utf-8") as handle:
                handle.write(raw)
        raw_video = report.pop("raw_video_log", None)
        if raw_video is not None:
            with open(os.path.join(report_dir, "camera-log.txt"), "w", encoding="utf-8") as handle:
                handle.write(raw_video)
        with open(os.path.join(report_dir, "report.json"), "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
        report["_report_dir"] = report_dir
    return report


def _count_types(events):
    counts = {}
    for _, command in events:
        key = command.split(" = ")[0] if "=" in command else command
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1])[:15])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", help="run only the scenario with this id")
    parser.add_argument("--list", action="store_true", help="list scenarios and exit")
    parser.add_argument("--strict", action="store_true",
                        help="return non-zero if a scenario only reproduces a known limitation")
    args = parser.parse_args(argv)
    scenarios = load_scenarios(args.scenario)
    if args.list:
        for s in scenarios:
            print("%s  %s" % (s["id"], s["name"]))
        return 0
    if not scenarios:
        log("no scenario matches %r" % args.scenario)
        return 2
    statuses = []
    for scenario in scenarios:
        report = run_scenario(scenario)
        statuses.append(report["status"])
        log("%s %s -> %s%s" % (
            scenario["id"], scenario["name"], report["status"].upper(),
            "  (%s)" % report["error"] if report["error"] else ""))
        if report["status"] == "known-limitation":
            log("  known limitation reproduced: %s" % ", ".join(report["known_limitations"]))
        log("report: %s" % report["_report_dir"])
    allowed = ("pass",) if args.strict else ("pass", "known-limitation")
    return 0 if all(s in allowed for s in statuses) else 1


if __name__ == "__main__":
    sys.exit(main())
