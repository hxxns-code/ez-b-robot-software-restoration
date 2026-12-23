#!/usr/bin/env python3
"""
security_scan.py — content-level security scan of the Hexe project files.

Read-only.  Scans every delivered and derived ARC project (including the four
untouched originals in the parent folder and the stray ``.EZB.tmp``), plus the
filesystem and startup-persistence surface around them.

It looks for what a legitimate ARC project should not contain:
  - non-schema URLs
  - public / non-private IP literals
  - base64 blobs that decode to a PE header or a script
  - references to executables, powershell, cmd, scripts, or autorun keys

The XML schema URLs (w3.org) are expected and ignored.
"""
import base64
import os
import re
import sys

from harness import Recorder

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # ...\fixed
ROOT = os.path.dirname(BASE)                                        # ...\witch

SCHEMA = {'http://www.w3.org/2001/XMLSchema-instance',
          'http://www.w3.org/2001/XMLSchema'}
# Vendor documentation links written by ARC itself into the EZRobot section.
VENDOR_URLS = ('https://synthiam.com/', 'https://www.synthiam.com/')
PRIVATE_PREFIXES = ('192.168.', '127.', '10.', '172.16', '172.17', '172.18',
                    '172.19', '172.20', '172.21', '172.22', '172.23', '172.24',
                    '172.25', '172.26', '172.27', '172.28', '172.29', '172.30',
                    '172.31', '169.254.', '0.')
SUSPICIOUS_TOKENS = re.compile(
    r'\.exe|\.dll|\.bat|\.cmd|\.ps1|\.vbs|\.scr|'
    r'powershell|cmd\.exe|regedit|'
    r'System\.Net\.Sockets|CreateObject\(|WScript\.Shell',
    re.IGNORECASE)

KNOWN_MALWARE_SHA256 = '2E6346CE1ADF15BFFCA31A0C96274F615E3E0BBF53235E4B4C85555BC012B9D9'
QUARANTINE = os.path.join(os.environ.get('TEMP', ''), 'opencode', 'quarantine-witch')

r = Recorder('security')


def project_files():
    out = []
    for dirpath, _dirs, files in os.walk(ROOT):
        for f in sorted(files):
            if f.lower().endswith('.ezb') or f.lower().endswith('.ezb.tmp'):
                out.append(os.path.join(dirpath, f))
    return sorted(out)


def scan(path):
    """Return (findings, notes) for one project file."""
    raw = open(path, 'rb').read()
    text = raw.decode('utf-8', errors='replace')
    findings = []

    urls = set(re.findall(r'https?://[^\s"<>]+', text))
    foreign = sorted(u for u in urls
                     if not any(u.startswith(s) for s in SCHEMA)
                     and not any(u.startswith(v) for v in VENDOR_URLS))
    if foreign:
        findings.append('foreign URL(s): %s' % foreign)

    ips = set(re.findall(r'\b(\d{1,3}(?:\.\d{1,3}){3})\b', text))
    public = sorted(i for i in ips
                    if not (i.startswith(PRIVATE_PREFIXES) or i == '255.255.255.255'))
    if public:
        findings.append('public IP(s): %s' % public)

    stripped = re.sub(r'[A-Za-z0-9+/=]{40,}', '.', text)
    toks = sorted(set(SUSPICIOUS_TOKENS.findall(stripped)))
    if toks:
        findings.append('suspicious token(s): %s' % toks)

    for blob in re.findall(r'<Data>([A-Za-z0-9+/=]{100,})</Data>', text):
        try:
            decoded = base64.b64decode(blob)
        except Exception:
            findings.append('undecodable base64 blob')
            continue
        if decoded[:2] == b'MZ' or b'powershell' in decoded.lower():
            findings.append('base64 blob decodes to an executable/script')

    return findings


print('== Project-file content scan ==')
files = project_files()
for idx, path in enumerate(files, 1):
    rel = os.path.relpath(path, ROOT)
    findings = scan(path)
    r.check('SC-%02d' % idx, 'clean content: %s' % rel, not findings,
            '; '.join(findings))
print('  (%d project files scanned: %d originals/derived in root, %d in fixed)'
      % (len(files),
         sum(1 for f in files if os.path.dirname(f) == ROOT),
         sum(1 for f in files if os.path.dirname(f) != ROOT)))

# --- no executable files anywhere in the project tree ----------------------
print('\n== Filesystem surface ==')
pe_ext = ('.exe', '.dll', '.scr', '.com', '.sys', '.cpl', '.msi')
pe = []
for dirpath, _dirs, names in os.walk(ROOT):
    for n in names:
        if n.lower().endswith(pe_ext):
            pe.append(os.path.relpath(os.path.join(dirpath, n), ROOT))
r.check('SC-PE', 'no executable files in the project tree', not pe,
        'none' if not pe else repr(pe))

# --- quarantine integrity --------------------------------------------------
qfiles = []
if os.path.isdir(QUARANTINE):
    qfiles = sorted(f for f in os.listdir(QUARANTINE)
                    if os.path.isfile(os.path.join(QUARANTINE, f)))
if qfiles:
    import hashlib
    hashes = {hashlib.sha256(open(os.path.join(QUARANTINE, f), 'rb').read())
              .hexdigest().upper() for f in qfiles}
    # At least one sample must remain in quarantine, and every remaining file
    # must be the known sample.  The duplicate copies may legitimately be
    # trimmed down to a single retained sample; integrity is about the hash,
    # not the number of copies.
    r.check('SC-QUAR', 'quarantine still holds only the known sample hash',
            hashes == {KNOWN_MALWARE_SHA256},
            '%d file(s), %d distinct hash(es)' % (len(qfiles), len(hashes)))
else:
    r.skip('SC-QUAR', 'quarantine integrity',
           'quarantine folder not present (%s)' % QUARANTINE, kind='environment')

# --- startup persistence ---------------------------------------------------
print('\n== Startup persistence ==')
try:
    import winreg

    def run_values():
        out = {}
        keys = [
            (winreg.HKEY_CURRENT_USER,
             r'Software\Microsoft\Windows\CurrentVersion\Run'),
            (winreg.HKEY_LOCAL_MACHINE,
             r'Software\Microsoft\Windows\CurrentVersion\Run'),
            (winreg.HKEY_LOCAL_MACHINE,
             r'Software\Wow6432Node\Microsoft\Windows\CurrentVersion\Run'),
        ]
        for hive, sub in keys:
            try:
                with winreg.OpenKey(hive, sub) as k:
                    i = 0
                    while True:
                        try:
                            name, val, _t = winreg.EnumValue(k, i)
                        except OSError:
                            break
                        out['%s\\%s' % (sub, name)] = str(val)
                        i += 1
            except OSError:
                continue
        return out

    vals = run_values()
    bad = [k for k, v in vals.items()
           if 'ezcache' in v.lower() or 'system volume information.exe' in v.lower()
           or 'quarantine-witch' in v.lower()
           or ('arc.exe' in v.lower() and 'program files' not in v.lower())]
    r.check('SC-RUN', 'no Run key references the quarantined samples', not bad,
            '%d Run value(s) checked' % len(vals))
except Exception as exc:  # non-Windows or access denied
    r.skip('SC-RUN', 'Run-key persistence check',
           'registry unavailable: %s' % exc, kind='environment')

r.finish()
