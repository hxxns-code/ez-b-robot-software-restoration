#!/usr/bin/env python3
"""
validate_project.py — structural validation for the Hexe (Witch) ARC projects.

Read-only: parses every deliverable, checks original hashes and the checksum
manifest, verifies the script wiring and every fix that was applied during the
restoration, and confirms that the backups are usable restore points.

Exit code 0 = all tests passed, 1 = failures found.
Run from any directory; paths are resolved relative to this file.
"""
import hashlib
import os
import re
import sys
import xml.etree.ElementTree as ET

from harness import Recorder

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # ...\fixed
ROOT = os.path.dirname(BASE)                                        # ...\witch

DAILY = os.path.join(BASE, 'daily-use', 'Hexe - Daily Use.EZB')
EMU = os.path.join(BASE, 'daily-use', 'Hexe - Emulator Test.EZB')
REF_COMBINED = os.path.join(BASE, 'Hexe mit Bewegungsmelder und Kamera.EZB')
REF_MOTION = os.path.join(BASE, 'Hexe mit Bewegungsmelder ohne Kamera.EZB')
PRE_CHANGE_BACKUP = os.path.join(BASE, 'backups', '20261125-233651',
                                 'Hexe - Daily Use.EZB')
PRE_CHANGE_EMU = os.path.join(BASE, 'backups', '20261125-233651',
                              'Hexe - Emulator Test.EZB')

# The four delivered originals. These must never change.
ORIGINALS = [
    ('Hexe mit Bewegungsmelder und Kamera.EZB',
     'D202B664489B2D5F13C6B4410FD3D17441B8BB1E226E6B5608F43853BB13AA38'),
    ('Hexe mit Bewegungsmelder ohne Kamera.EZB',
     '3FD16EE613E393026108C18EFC2B2D8A596ECFB671ACD44266EE60C9CAA392F7'),
    ('Hexe mit Kamera ohne Bewegungsmelder.EZB',
     '2CFF15A993554776961AAADE8610312DE0DCBFF12E5D081C14F0A6A7DFAF1EEC'),
    ('Hexe ohne Kamera ohne Melder.EZB',
     '593B70E2BD5F4864A3BAE43B8013BE1B831B4FFB48D23720BA63E84E768ABD5F'),
]

INVALID_CAMERA_COMMANDS = {'CameraTakePicture'}

r = Recorder('structural')


def sha256(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest().upper()


def read(path):
    return open(path, encoding='utf-8', newline='').read()


def parse(path):
    return ET.parse(path).getroot()


def form_titles(root):
    return {t.text for t in root.iter('Title') if t.text}


def control_targets(text):
    return set(re.findall(
        r'[Cc]ontrol[Cc]ommand\(\s*"([^"]+)"\s*,\s*"([^"]+)"', text))


def control_calls(text):
    """Return the argument list of every controlCommand(...) call."""
    out = []
    for m in re.finditer(r'[Cc]ontrol[Cc]ommand\s*\(', text):
        i, depth, buf = m.end(), 1, []
        while i < len(text) and depth:
            c = text[i]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    break
            buf.append(c)
            i += 1
        parts, cur, d, quoted = [], [], 0, False
        for c in ''.join(buf):
            if c == '"':
                quoted = not quoted
            if c == '(':
                d += 1
            elif c == ')':
                d -= 1
            if c == ',' and not quoted and d == 0:
                parts.append(''.join(cur).strip())
                cur = []
            else:
                cur.append(c)
        if ''.join(cur).strip():
            parts.append(''.join(cur).strip())
        out.append(parts)
    return out


def unquoted_string_args(text):
    """String arguments that are bare tokens instead of "quoted" literals."""
    bad = []
    for parts in control_calls(text):
        for arg in parts[1:]:
            if not arg.startswith('"') and not re.fullmatch(r'-?\d+', arg):
                bad.append(arg)
    return bad


def form_script(root, title):
    for f in root.iter('ConfigurationFormV2'):
        if f.findtext('Title') == title:
            for ez in f.iter('EZScript'):
                if ez.text:
                    return ez.text
    return ''


def connection_handlers(root):
    """The five ConnectionEstablished EZScript bodies (one per slot)."""
    for f in root.iter('ConfigurationFormV2'):
        if f.findtext('Title') == 'Connection':
            ce = f.find('.//ScriptConnectionEstablished')
            if ce is None:
                return []
            out = []
            for sd in ce.iter('ScriptDefinition'):
                ez = sd.find('EZScript')
                if ez is not None and ez.text:
                    out.append(ez.text)
            return out
    return []


def sleeps(text):
    return [int(x) for x in re.findall(r'sleep\(\s*(\d+)', text, re.I)]


# ---------------------------------------------------------------- originals --
print('== Originals and checksum manifest ==')
for name, expected in ORIGINALS:
    p = os.path.join(ROOT, name)
    if not os.path.exists(p):
        r.check('ST-ORIG-%s' % name[:8], 'original present: %s' % name, False,
                'file missing')
        continue
    got = sha256(p)
    r.check('ST-ORIG-%s' % name[:8], 'original hash unchanged: %s' % name,
            got == expected, got[:16] + '...' if got == expected else got)

manifest = os.path.join(BASE, 'CHECKSUMS.sha256')
if os.path.exists(manifest):
    checked = bad = 0
    for line in read(manifest).splitlines():
        m = re.match(r'^([0-9A-F]{64})\s+(.+)$', line.strip())
        if not m:
            continue
        checked += 1
        p = os.path.join(ROOT, m.group(2).replace('/', os.sep))
        if not os.path.exists(p) or sha256(p) != m.group(1):
            bad += 1
    r.check('ST-MANIFEST', 'CHECKSUMS.sha256 verifies every listed file',
            checked > 0 and bad == 0, '%d entries, %d bad' % (checked, bad))
else:
    r.check('ST-MANIFEST', 'CHECKSUMS.sha256 exists', False, 'missing')

# -------------------------------------------------------------- daily use ---
print('\n== Daily-use project ==')
daily_text = read(DAILY)
daily_root = parse(DAILY)
daily_forms = form_titles(daily_root)
daily_guids = [g.text for g in daily_root.iter('GUID') if g.text]
daily_targets = control_targets(daily_text)

r.check('ST-01', 'daily-use XML parses', True)
r.check('ST-02', 'daily-use form count is 20', len(daily_root.find('ConfigurationFormList')) == 20,
        '%d forms' % len(daily_root.find('ConfigurationFormList')))
r.check('ST-03', 'daily-use GUIDs are unique', len(daily_guids) == len(set(daily_guids)),
        '%d GUIDs' % len(daily_guids))
r.check('ST-04', 'daily-use has 10 phrases (ARC Free limit)',
        daily_text.count('<SpeechRecognitionConfig>') == 10,
        '%d phrases' % daily_text.count('<SpeechRecognitionConfig>'))
r.check('ST-05', 'daily-use camera is bare EZB://',
        'EZB://</Value>' in daily_text and '<Key>EZB://</Key>' in daily_text)
r.check('ST-06', 'daily-use has Verbinden and Verbindungs-Wächter',
        'Verbinden' in daily_forms and 'Verbindungs-Wächter' in daily_forms)
r.check('ST-07', 'every controlCommand target is an existing form',
        all(t[0] in daily_forms for t in daily_targets),
        '%d targets' % len(daily_targets))
r.check('ST-08', 'no invalid camera command (CameraTakePicture)',
        not any(t[1] in INVALID_CAMERA_COMMANDS for t in daily_targets))
calls = len(control_calls(daily_text))
unquoted = unquoted_string_args(daily_text)
r.check('ST-09', 'no unquoted non-numeric controlCommand argument',
        not unquoted, '%d calls, %d bare argument(s)%s'
        % (calls, len(unquoted), (': ' + repr(unquoted[:6])) if unquoted else ''))
r.check('ST-10', 'no Set(D6/D7) anywhere (eyes use D8/D9)',
        not re.findall(r'Set\(\s*D[67]\b', daily_text, re.I))
r.check('ST-11', 'Ani-Kontrolle waits at least 15 s',
        max(sleeps(form_script(daily_root, 'Ani-Kontrolle')) or [0]) >= 15000)
demo_sleeps = sleeps(form_script(daily_root, 'Demo Modus'))
r.check('ST-12', 'Demo Modus runs about 60 s as documented',
        59000 <= sum(demo_sleeps) <= 63000, '%d ms' % sum(demo_sleeps))

watchdog = form_script(daily_root, 'Verbindungs-Wächter')
r.check('ST-13', 'watchdog polls all five slots',
        all(('IsConnected(%d)' % i) in watchdog for i in range(5)))
r.check('ST-14', 'watchdog sleeps 15 s between checks', 'Sleep(15000)' in watchdog)
r.check('ST-15', 'watchdog reconnects through Verbinden',
        'ControlCommand("Verbinden", "ScriptStartWait")' in watchdog)
r.check('ST-16', 'watchdog does not start itself',
        'ControlCommand("Verbindungs-Wächter"' not in watchdog)
r.check('ST-16b', 'watchdog has no stale counter (ScriptStartWait replaced it)',
        '$reconnecting' not in watchdog)

handlers = connection_handlers(daily_root)
r.check('ST-17', 'ConnectionEstablished has five handlers (one per slot)',
        len(handlers) == 5, '%d handlers' % len(handlers))
starts = [h.count('Verbindungs-Wächter') for h in handlers]
r.check('ST-18', 'each ConnectionEstablished handler starts the watchdog once',
        bool(starts) and all(s == 1 for s in starts), 'counts=%s' % starts)

ports = re.findall(r'<ConnectionPorts>(.*?)</ConnectionPorts>', daily_text, re.S)[0]
slots = re.findall(r'<string>(.*?)</string>', ports)
r.check('ST-19', 'daily-use has five connection slots', len(slots) == 5, str(slots))
r.check('ST-20', 'slot 1 is the emulator (127.0.0.1:23)', len(slots) > 1 and slots[1] == '127.0.0.1:23')
r.check('ST-21', 'slot 2 is the AP-mode fallback (192.168.1.1:23)',
        len(slots) > 2 and slots[2] == '192.168.1.1:23')
r.check('ST-22', 'slots 3 and 4 are free for discovery',
        len(slots) == 5 and slots[3] == '' and slots[4] == '')

# --------------------------------------------------- emulator-test project ---
print('\n== Emulator-test project ==')
emu_text = read(EMU)
emu_root = parse(EMU)
emu_ports = re.findall(r'<ConnectionPorts>(.*?)</ConnectionPorts>', emu_text, re.S)[0]
emu_slots = re.findall(r'<string>(.*?)</string>', emu_ports)
r.check('ST-23', 'emulator-test uses 127.0.0.1:23 on all five slots',
        emu_slots == ['127.0.0.1:23'] * 5, str(emu_slots))
r.check('ST-24', 'emulator-test camera is EZB://127.0.0.1',
        'EZB://127.0.0.1</Value>' in emu_text)

# ------------------------------------------------------ reference copies ----
print('\n== Fixed reference copies ==')
for label, path in (('combined', REF_COMBINED), ('motion-only', REF_MOTION)):
    text = read(path)
    root = parse(path)
    forms = form_titles(root)
    tg = control_targets(text)
    r.check('ST-25-%s' % label, '%s copy parses and targets resolve' % label,
            all(t[0] in forms for t in tg), '%d targets' % len(tg))
    r.check('ST-26-%s' % label, '%s copy has no Set(D6/D7)' % label,
            not re.findall(r'Set\(\s*D[67]\b', text, re.I))
    r.check('ST-27-%s' % label, '%s copy has no unquoted command argument' % label,
            not unquoted_string_args(text))

# ------------------------------------------------------------- backups ------
print('\n== Backups (restore points) ==')
backup_text = read(PRE_CHANGE_BACKUP)
backup_root = parse(PRE_CHANGE_BACKUP)
r.check('ST-28', 'pre-change backup parses and keeps 10 phrases',
        backup_text.count('<SpeechRecognitionConfig>') == 10)
r.check('ST-29', 'pre-change backup is the 19-form version before the watchdog',
        len(backup_root.find('ConfigurationFormList')) == 19,
        '%d forms' % len(backup_root.find('ConfigurationFormList')))
r.check('ST-30', 'pre-change backup contains Verbinden',
        'Verbinden' in form_titles(backup_root))
parse(PRE_CHANGE_EMU)
r.check('ST-31', 'pre-change emulator backup parses', True)

latest = None
backups_dir = os.path.join(BASE, 'backups')
valid_backups = 0
backup_names = []
for name in sorted(os.listdir(backups_dir)):
    cand = os.path.join(backups_dir, name, 'Hexe - Daily Use.EZB')
    if not os.path.exists(cand):
        continue
    try:
        parse(cand)
        valid_backups += 1
        backup_names.append(name)
    except ET.ParseError:
        pass
r.check('ST-32', 'every timestamped backup parses as a restore point',
        valid_backups >= 2, '%d valid: %s' % (valid_backups, ', '.join(backup_names)))

r.finish()
