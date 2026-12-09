# Security Assessment (redacted)

Incident response performed during the restoration. **No suspicious file was
executed at any point**; analysis was static.

> Redacted for publication: account identifiers, hostnames, and network addresses
> are removed. The malware samples are **not** in this repository (they remain
> quarantined locally).

---

## 1. Finding

Four **byte-identical** executables were present in the delivered project folder:

| Filename | Masquerade | Size | SHA-256 |
|---|---|---|---|
| `Arc.exe` | imitates the legitimate ARC application | 1,466,368 B | `2E6346CE1ADF15BFFCA31A0C96274F615E3E0BBF53235E4B4C85555BC012B9D9` |
| `.ezcache.exe` | imitates a cache file | same | same |
| `System Volume Information.exe` | imitates the Windows system folder | same | same |
| *(a fourth, differently-named copy)* | — | same | same |

### Objective indicators (no interpretation)
- All copies are **byte-identical** (one SHA-256) — one binary, four names.
- **Deceptive names** are classic masquerading.
- **No legitimate role** in an ARC project: ARC projects are `.EZB` XML; no
  project-supplied executable is expected.

## 2. Confirmed vs. suspected

- **Confirmed (evidenced):** four identical, deceptively-named executables of no
  legitimate purpose were present; they were isolated and removed from the
  project; no autorun persistence referenced them.
- **Suspected (not independently re-verified):** classification as a
  remote-access trojan (RAT). This is consistent with the objective indicators
  but was **not** confirmed by dynamic analysis, a sandbox run, or an AV verdict
  during this work. Reported as **strongly suspected**, with the evidence basis
  documented rather than a flat "confirmed malware" claim.
- **Not claimed:** that the machine was infected, that the malware executed, or
  that damage occurred. No evidence of execution exists.

## 3. Remediation

1. **Quarantined** all four samples (moved out of the project).
2. **Filesystem audit** — verified the project tree contains no
   `.exe/.dll/.scr/.com/.sys/.cpl/.msi`.
3. **Content scan** — every `.EZB` scanned for foreign URLs, public IPs,
   base64 PE-headers, and script/`powershell`/`regedit` references → clean.
4. **Persistence audit** — `HKCU/HKLM/Wow6432Node ...\Run` keys checked → only
   legitimate entries; nothing points at the quarantined files.
5. **Codified the scan** as a repeatable test (`../tests/security_scan.py`,
   22 checks, incl. quarantine-integrity and persistence checks).

## 4. Limitations (stated plainly)

- Static analysis only; no execution, no network capture, no AV engine run.
- The "RAT" classification is inherited from an earlier finding and corroborated
  by (but not independently re-proven from) on-disk evidence.

## 5. Recommended follow-up

- VirusTotal lookup of the SHA-256 for an independent verdict if a formal
  statement is ever required.
- Full AV scan of the machine if there is any doubt the files were executed
  (no evidence they were).
