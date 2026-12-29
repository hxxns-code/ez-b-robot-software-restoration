"""Starts, drives and stops the two Synthiam programs used for a run.

Everything here only touches processes this module started itself. If ARC or
the emulator is already running when a run begins, the run refuses to start
instead of interfering with that session.
"""
import hashlib
import os
import re
import shutil
import subprocess
import time
import ctypes

import psutil

import win32

ARC_DIR = r"C:\Program Files (x86)\Synthiam Inc\ARC by Synthiam"
ARC_EXE = os.path.join(ARC_DIR, "ARC.exe")
EMULATOR_EXE = os.path.join(ARC_DIR, "EZ-B Emulator.exe")
PROCESS_NAMES = ("ARC.exe", "EZ-B Emulator.exe")
FIRMWARE = "EZB_v4_OS_With_Comm_2"
EMULATOR_PORT = 23


class EnvironmentError(RuntimeError):
    pass


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def file_version(path):
    """Version string stored in a Windows executable, or None."""
    from ctypes import wintypes as wt

    class FixedFileInfo(ctypes.Structure):
        _fields_ = [("signature", wt.DWORD), ("struct_version", wt.DWORD),
                    ("ms", wt.DWORD), ("ls", wt.DWORD)]

    version = ctypes.WinDLL("version", use_last_error=True)
    version.GetFileVersionInfoSizeW.argtypes = [wt.LPCWSTR, wt.DWORD]
    version.GetFileVersionInfoSizeW.restype = wt.DWORD
    size = version.GetFileVersionInfoSizeW(path, 0)
    if not size:
        return None
    data = ctypes.create_string_buffer(size)
    version.GetFileVersionInfoW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD,
                                            ctypes.c_void_p]
    if not version.GetFileVersionInfoW(path, 0, size, data):
        return None
    length = wt.UINT(0)
    pointer = ctypes.c_void_p()
    version.VerQueryValueW.argtypes = [ctypes.c_void_p, wt.LPCWSTR,
                                       ctypes.POINTER(ctypes.c_void_p),
                                       ctypes.POINTER(wt.UINT)]
    if not version.VerQueryValueW(data, "\\", ctypes.byref(pointer),
                                  ctypes.byref(length)) or not pointer.value:
        return None
    info = ctypes.cast(pointer.value, ctypes.POINTER(FixedFileInfo)).contents
    return "%d.%d.%d.%d" % (info.ms >> 16, info.ms & 0xFFFF,
                            info.ls >> 16, info.ls & 0xFFFF)


def foreign_sessions():
    """Already running ARC / emulator processes that this run does not own."""
    found = []
    for proc in psutil.process_iter(["pid", "name"]):
        if (proc.info["name"] or "").lower() in PROCESS_NAMES:
            found.append((proc.info["pid"], proc.info["name"]))
    return found


def tcp_connections(pid):
    """(status, local_port, remote_port) of the TCP connections of a process."""
    out = []
    for conn in psutil.net_connections(kind="tcp"):
        if conn.pid == pid:
            laddr = conn.laddr or ()
            raddr = conn.raddr or ()
            out.append((conn.status, laddr[1] if laddr else None,
                        raddr[1] if raddr else None))
    return out


def _is_button(hwnd):
    """WinForms buttons and classic dialog buttons ('Button') alike."""
    return "BUTTON" in win32.class_name(hwnd).upper()


def _label(hwnd):
    """Control text without the '&' keyboard mnemonic."""
    return win32.text(hwnd).replace("&", "")


def _find(children, cls=None, text=None):
    for hwnd in children:
        if cls and cls not in win32.class_name(hwnd):
            continue
        if text is not None and _label(hwnd).lower() != text.lower():
            continue
        return hwnd
    return None


class Emulator:
    """The EZ-B Emulator process of this run."""

    def __init__(self, install_dir):
        self.install_dir = install_dir
        self.proc = None
        self.hwnd = None
        self.log_hwnd = None
        self.clear_hwnd = None
        self.adc_hwnd = None
        self.delay_hwnd = None
        self.firmware_combo = None
        self.tab_hwnd = None
        self.video_log_hwnd = None
        self.firmware = None
        self.available_firmware = []
        self.response_delay_ms = None
        self.camera_server = False

    def start(self, firmware=None, response_delay_ms=0, camera_server=False):
        self.proc = subprocess.Popen([EMULATOR_EXE], cwd=self.install_dir)
        self.hwnd = win32.wait_for(self._main_window, timeout_s=20)
        if not self.hwnd:
            raise EnvironmentError("emulator window did not appear")
        # The window is created before its controls; wait until they exist.
        if not win32.wait_for(self._controls_ready, timeout_s=20, poll_s=0.25):
            raise EnvironmentError("emulator controls did not appear")
        kids = win32.children(self.hwnd)
        self.available_firmware = self._firmware_items()
        self._select_firmware(firmware or FIRMWARE)
        self.firmware = win32.combo_selected_text(self.firmware_combo)
        if not self.set_response_delay(response_delay_ms):
            raise EnvironmentError("could not set response delay to %s ms" % response_delay_ms)
        win32.click(self.listening_hwnd)
        listening = win32.wait_for(self._listening, timeout_s=15)
        if not listening:
            raise EnvironmentError("emulator did not open TCP port %d" % EMULATOR_PORT)
        if camera_server:
            self.start_camera_server()
        return self

    def _main_window(self):
        for hwnd in win32.windows_of_pid(self.proc.pid):
            if win32.text(hwnd) == "EZ-B Emulator":
                return hwnd
        return None

    def _controls_ready(self):
        kids = win32.children(self.hwnd)
        try:
            self._locate(kids)
        except EnvironmentError:
            return None
        return bool(_find(kids, "COMBOBOX"))

    def _locate(self, kids):
        # The log is the widest edit control; "Clear Log" is a plain button.
        edits = [(win32.rect(h), h) for h in kids if "EDIT" in win32.class_name(h)]
        if not edits:
            raise EnvironmentError("emulator controls not found: log")
        self.log_hwnd = max(edits, key=lambda e: e[0][2] - e[0][0])[1]
        self.clear_hwnd = _find(kids, "BUTTON", "Clear Log")
        self.listening_hwnd = _find(kids, "BUTTON", "Listening")
        self.firmware_combo = _find(kids, "COMBOBOX")
        self.tab_hwnd = None
        for h in kids:
            if "SysTabControl32" in win32.class_name(h):
                self.tab_hwnd = h
                break
        # Fake Data: the ADC box is the edit between the "ADC:" and "Ping:" labels.
        labels = {win32.text(h): win32.rect(h) for h in kids
                  if "STATIC" in win32.class_name(h)}
        adc = labels.get("ADC:")
        ping = labels.get("Ping:")
        self.adc_hwnd = None
        if adc and ping:
            for (l, t, r, b), h in edits:
                if l >= adc[2] - 8 and r <= ping[0] + 8:
                    self.adc_hwnd = h
        # Options: the delay box is the edit just left of its label.
        delay = labels.get("Delay between responses (ms)")
        self.delay_hwnd = None
        if delay:
            candidates = [
                h for (l, t, r, b), h in edits
                if t < delay[3] and b > delay[1]
                and r <= delay[0] + 10 and delay[0] - r < 120
            ]
            if candidates:
                self.delay_hwnd = max(candidates, key=lambda h: win32.rect(h)[2])
        missing = [n for n, v in (("log", self.log_hwnd),
                                  ("Clear Log", self.clear_hwnd),
                                  ("Listening", self.listening_hwnd),
                                  ("ADC box", self.adc_hwnd),
                                  ("delay box", self.delay_hwnd),
                                  ("firmware combo", self.firmware_combo),
                                  ("tab control", self.tab_hwnd)) if not v]
        if missing:
            raise EnvironmentError("emulator controls not found: %s" % ", ".join(missing))

    def _firmware_items(self):
        combo = self.firmware_combo
        if not combo:
            return []
        count = win32.send(combo, 0x0146)          # CB_GETCOUNT
        items = []
        for index in range(int(count or 0)):
            buf = ctypes.create_unicode_buffer(256)
            if win32._send_buffer(combo, 0x0148, index, buf, 2000) is not None:
                items.append(buf.value)
        return items

    def _select_firmware(self, name):
        combo = self.firmware_combo
        if not combo:
            raise EnvironmentError("firmware combo box not found")
        if win32.combo_selected_text(combo) == name:
            return
        index = win32.combo_select(combo, name)
        if index < 0:
            raise EnvironmentError(
                "firmware %s not offered (available: %s)" % (name, ", ".join(self.available_firmware)))
        selected = win32.wait_for(
            lambda: win32.combo_selected_text(combo) == name, timeout_s=5
        )
        if not selected:
            raise EnvironmentError("firmware selection did not take effect")

    def _listening(self):
        for status, lport, _ in tcp_connections(self.proc.pid):
            if status == psutil.CONN_LISTEN and lport == EMULATOR_PORT:
                return True
        return None

    def _camera_listening(self):
        for status, lport, _ in tcp_connections(self.proc.pid):
            if status == psutil.CONN_LISTEN and lport == 24:
                return True
        return None

    def set_response_delay(self, ms):
        """Set 'Delay between responses (ms)' in the emulator's Options group."""
        ms = int(ms)
        if not self.delay_hwnd:
            raise EnvironmentError("emulator delay box not found")
        win32.set_control_text(self.delay_hwnd, str(ms))
        ok = win32.wait_for(
            lambda: win32.control_text(self.delay_hwnd) == str(ms), timeout_s=2, poll_s=0.05
        )
        if ok:
            self.response_delay_ms = ms
        return bool(ok)

    def _click_tab(self, index):
        """Switch the emulator's owner-drawn tab (0 = EZ-B, 1 = Video)."""
        if not self.tab_hwnd:
            raise EnvironmentError("emulator tab control not found")
        # The two tab headers are fixed at the top-left of the 808x512 tab
        # control (owner-drawn, so there is no control handle to click).
        x = 31 if index == 0 else 81
        if not win32.click_client(self.tab_hwnd, x, 24):
            return False
        return bool(win32.wait_for(
            lambda: win32.send(self.tab_hwnd, 0x130B) == index, timeout_s=3, poll_s=0.05
        ))

    def start_camera_server(self):
        """Video tab: tick Listening, click Start, wait for TCP port 24."""
        if not self._click_tab(1):
            raise EnvironmentError("could not switch emulator to the Video tab")
        time.sleep(0.4)
        kids = [h for h in win32.children(self.hwnd) if win32.visible(h)]
        listen = _find(kids, "BUTTON", "Listening")
        start = _find(kids, "BUTTON", "Start")
        edits = [(win32.rect(h), h) for h in kids if "EDIT" in win32.class_name(h)]
        if not listen or not start or not edits:
            raise EnvironmentError("Video tab controls not found (Listening / Start / log)")
        self.video_log_hwnd = max(edits, key=lambda e: e[0][2] - e[0][0])[1]
        win32.click(listen)
        time.sleep(0.2)
        win32.click(start)
        if not win32.wait_for(self._camera_listening, timeout_s=10):
            raise EnvironmentError("camera server did not open TCP port 24")
        self.camera_server = True
        if not self._click_tab(0):
            raise EnvironmentError("could not switch emulator back to the EZ-B tab")
        time.sleep(0.2)

    def read_video_log(self):
        if not self.video_log_hwnd:
            return ""
        return win32.control_text(self.video_log_hwnd) or ""

    def set_adc(self, value):
        """Set the fake ADC value every getADC() will return (raw units)."""
        win32.set_control_text(self.adc_hwnd, str(int(value)))
        return win32.control_text(self.adc_hwnd) == str(int(value))

    def clear_log(self):
        win32.click(self.clear_hwnd)

    def read_log(self):
        return win32.control_text(self.log_hwnd) or ""

    def stop(self):
        return _stop(self.proc, self.hwnd, name="emulator")


class Arc:
    """The ARC process of this run, opened on a temporary project copy."""

    def __init__(self, install_dir, project_path):
        self.install_dir = install_dir
        self.project_path = project_path
        self.proc = None
        self.hwnd = None
        self.connection_hwnd = None
        self.connect_hwnd = None
        self.skipped_update = False
        self.load_prompts = []

    def start(self, load_timeout_s=120):
        self.proc = subprocess.Popen(
            [ARC_EXE, self.project_path], cwd=self.install_dir
        )
        self.hwnd = win32.wait_for(
            lambda: self._main_window(), timeout_s=30
        )
        if not self.hwnd:
            raise EnvironmentError("ARC main window did not appear")
        loaded = win32.wait_for(
            lambda: self._loaded(), timeout_s=load_timeout_s, poll_s=0.5
        )
        if not loaded:
            # Never leave the ARC process this Arc started behind on a load
            # failure; it is our own child process.
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait(timeout=10)
            raise EnvironmentError("ARC did not finish loading the project")
        return self

    def _answer_limited_phrases_prompt(self):
        """Answer ARC Free's prompt for projects with more than 10 phrases.

        Projects with 12 phrases (the older reference copies) show a modal
        prompt during load: "More than 10 speech recognition phrases requires
        an ARC Pro subscription". The harness is not going to upgrade; it
        clicks the "Do not upgrade / continue" choice, as documented in
        EMULATOR-TEST.md. Projects with 10 phrases never show it.
        """
        for top in self._boxes():
            joined = _box_text(top)
            if "Only the first 10 phrases will be recognized" in joined:
                for button in win32.children(top):
                    if _is_button(button) and _label(button).lower() == "ok":
                        win32.click(button)
                        self.load_prompts.append(joined)
                        return True
        for top in win32.windows_of_pid(self.proc.pid):
            if not win32.visible(top):
                continue
            controls = win32.children(top)
            joined = " / ".join(t for t in (win32.text(c) for c in controls) if t)
            title = win32.text(top) or ""
            if ("ARC Subscription" not in title
                    and "More than 10 speech recognition" not in joined
                    and "ARC Pro subscription" not in joined):
                continue
            for button in controls:
                if not _is_button(button):
                    continue
                label = _label(button).lower()
                if "do not upgrade" in label or "continue using" in label:
                    win32.click(button)
                    self.load_prompts.append(joined or title)
                    return True
        return False

    def _main_window(self):
        # The update prompt's title also starts with "ARC"; the main window is
        # the largest of them. It is corrected again once the project is loaded.
        best, best_area = None, 0
        for hwnd in win32.windows_of_pid(self.proc.pid):
            if win32.text(hwnd).startswith("ARC"):
                r = win32.rect(hwnd) or (0, 0, 0, 0)
                area = max(0, r[2] - r[0]) * max(0, r[3] - r[1])
                if area > best_area:
                    best, best_area = hwnd, area
        return best

    def _loaded(self):
        if self.proc.poll() is not None:
            raise EnvironmentError("ARC exited during start (code %s)" % self.proc.returncode)
        if not self.skipped_update:
            self.skipped_update = _click_skip_update(self.proc.pid)
        if self._answer_limited_phrases_prompt():
            time.sleep(0.3)
            return None
        for top in win32.windows_of_pid(self.proc.pid):
            kids = win32.children(top)
            connection = _find(kids, "Window", "Connection")
            if connection and _find(kids, None, "Bewegungs-Sensor"):
                self.hwnd, self.connection_hwnd = top, connection
                self.connect_hwnd = self._row_button()
                return bool(self.connect_hwnd)
        return None

    def _row_button(self):
        """The Connect/Disconnect button of connection row 0 (the top row)."""
        buttons = [h for h in win32.children(self.connection_hwnd)
                   if _is_button(h)
                   and _label(h) in ("Connect", "Disconnect")]
        if not buttons:
            return None
        return min(buttons, key=lambda h: win32.rect(h)[1])

    def version(self):
        m = re.search(r"Version ([\d.]+)", win32.text(self.hwnd) or "")
        return m.group(1) if m else None

    def message_boxes(self):
        """Text of the classic message boxes ARC is showing (not dismissed)."""
        return [_box_text(top) for top in self._boxes()]

    def dismiss_known_dialogs(self):
        """Click OK on ARC's speech-recognition error box if it is on screen.

        Without a usable listening device ARC shows a modal "Voice recognition
        was not able to start" box a few seconds after the project loads and
        blocks scripts until it is answered. The caller must do this BEFORE
        connecting: in the runs of 2026-12-28 ARC's window stopped responding
        about 6 s after the box was closed once a connection existed, while
        closing it before connecting left ARC responsive. Returns the texts
        of the boxes dismissed.
        """
        dismissed = []
        for top in self._boxes():
            joined = _box_text(top)
            if "Voice recognition was not able to start" in joined:
                for button in win32.children(top):
                    if _is_button(button) and _label(button).lower() == "ok":
                        win32.click(button)
                        dismissed.append(joined)
                        break
        return dismissed

    def _boxes(self):
        return [top for top in win32.windows_of_pid(self.proc.pid)
                if win32.visible(top) and win32.class_name(top) == "#32770"]

    def ready(self):
        """Main window enabled, answering messages and not flagged as hung."""
        return (win32.enabled(self.hwnd) and not win32.hung(self.hwnd)
                and win32.send(self.hwnd, 0, timeout_ms=800) is not None)

    def wait_until_ready(self, timeout_s=15):
        return bool(win32.wait_for(self.ready, timeout_s=timeout_s, poll_s=0.25))

    def is_connected(self):
        for status, _, rport in tcp_connections(self.proc.pid):
            if status == psutil.CONN_ESTABLISHED and rport == EMULATOR_PORT:
                return True
        return False

    def connect(self, timeout_s=30):
        if self.is_connected():
            return True
        if win32.click(self._row_button()) is None:
            return False          # the click itself timed out
        return bool(win32.wait_for(self.is_connected, timeout_s=timeout_s))

    def disconnect(self, timeout_s=15):
        button = self._row_button()
        if _label(button) != "Disconnect":
            raise EnvironmentError("row 0 is not connected; cannot disconnect")
        if win32.click(button) is None:
            return False          # the click itself timed out
        return bool(win32.wait_for(
            lambda: not self.is_connected(), timeout_s=timeout_s
        ))

    def click_script_button(self, script_title, button_label="Start"):
        """Click a button inside an ARC skill pane (e.g. Demo Modus -> Start)."""
        for top in win32.windows_of_pid(self.proc.pid):
            for hwnd in win32.children(top):
                if (win32.text(hwnd) or "").strip() != script_title:
                    continue
                for child in win32.children(hwnd):
                    if _is_button(child) and _label(child).lower() == button_label.lower():
                        return win32.click(child) is not None
        return False

    def stop(self):
        return _stop(self.proc, self.hwnd, name="ARC")


def _click_skip_update(pid):
    """Dismiss ARC's update prompt if it is on screen. Returns True if clicked."""
    for top in win32.windows_of_pid(pid):
        if not win32.visible(top):
            continue
        for hwnd in win32.children(top):
            if _is_button(hwnd) and "Skip" in _label(hwnd):
                win32.click(hwnd)
                return True
    return False


def _box_text(top):
    return " / ".join(t for t in (win32.text(c) for c in win32.children(top)) if t)


def _stop(proc, hwnd, name):
    """Close a program politely; terminate it only if it is our own process."""
    if proc is None or proc.poll() is not None:
        return {"name": name, "closed": "already exited"}
    win32.post_close(hwnd)
    # ARC answers a close request with classic dialogs: "Exit ARC?" (Yes / No)
    # and, once a connection was made, "Save current project?" (Yes / No /
    # Cancel). The project is a temporary copy and is never saved.
    deadline = time.monotonic() + 20
    dialogs = []
    answered = set()
    while proc.poll() is None and time.monotonic() < deadline:
        for top in win32.windows_of_pid(proc.pid):
            if top == hwnd or not win32.visible(top) or top in answered:
                continue
            if win32.class_name(top) != "#32770":
                continue
            controls = win32.children(top)
            joined = " / ".join(t for t in (win32.text(c) for c in controls) if t)
            want = "yes" if "Exit ARC" in joined else "no" if "Save" in joined else None
            if want is None:
                continue
            for button in controls:
                if _is_button(button) and _label(button).lower() in (want, "&" + want):
                    dialogs.append(joined)
                    answered.add(top)
                    win32.click(button)
                    break
        time.sleep(0.3)
    forced = proc.poll() is None
    if forced:
        proc.kill()
        proc.wait(timeout=10)
    return {"name": name, "pid": proc.pid, "closed": "terminated" if forced else "window close",
            "dialogs_answered": dialogs}


def make_temp_project(source, temp_dir, host="127.0.0.1", port=EMULATOR_PORT):
    """Copy a project and point all connection slots at the emulator.

    Nothing outside <ConnectionPorts> is changed; the source file is only read.
    """
    raw = open(source, "rb").read()
    text = raw.decode("utf-8")
    match = re.search(r"<ConnectionPorts>(.*?)</ConnectionPorts>", text, re.S)
    if not match:
        raise EnvironmentError("no <ConnectionPorts> block in %s" % source)
    slots, count = re.subn(r"<string>.*?</string>",
                           "<string>%s:%d</string>" % (host, port), match.group(1))
    if count == 0:
        raise EnvironmentError("no connection slots in %s" % source)
    os.makedirs(temp_dir, exist_ok=True)
    target = os.path.join(temp_dir, "Hexe - SIL Temp.EZB")
    new = text[:match.start(1)] + slots + text[match.end(1):]
    with open(target, "wb") as handle:
        handle.write(new.encode("utf-8"))
    before = text[:match.start(1)] + text[match.end(1):]
    after = new[:match.start(1)] + new[match.start(1) + len(slots):]
    return {
        "path": target,
        "source": source,
        "source_sha256": hashlib.sha256(raw).hexdigest().upper(),
        "temp_sha256": sha256(target),
        "slots_rewritten": count,
        "only_connection_ports_changed": before == after,
    }


def remove_temp_project(temp_dir):
    shutil.rmtree(temp_dir, ignore_errors=True)
    return not os.path.exists(temp_dir)
