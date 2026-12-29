# GitHub Publishing Guide

How to publish this portfolio safely. **Nothing here is published or pushed
without your explicit approval.**

---

## 1. Recommended repository

| | |
|---|---|
| **Name** | `ez-b-robot-software-restoration` |
| **Description** | "Reverse-engineering, restoration, and testing of a Synthiam ARC / EZ-B v4 animatronic robot, including a custom EZScript interpreter, 98-test offline suite, and an emulator-backed SIL harness." |
| **Topics** | `robotics`, `reverse-engineering`, `testing`, `simulation`, `security`, `embedded`, `arc`, `ez-b` |
| **License** | MIT (for *your* code — see the note in §5) |

Alternatives: `arc-robot-restoration`, `ezscript-interpreter`, or
`animatronic-robot-restoration`.

## 2. What is safe to publish (included in this folder)

| Path | Safe? | Note |
|---|---|---|
| `README.md`, `PORTFOLIO.md`, `GITHUB-PUBLISH-GUIDE.md` | ✅ | redacted |
| `docs/*.md` | ✅ | redacted |
| `tests/*.py` + `tests/README.md` | ✅ | your original code, no PII |
| `simulation/*.py`, `simulation/scenarios/*.yaml`, `simulation/README.md` | ✅ | original harness code/scenarios; requires the private `.EZB` files to run; README is redacted |
| `scripts/Find-EZB.ps1`, `find-robot-ip.cmd`, `setup-german.ps1` | ✅ | no PII |

## 3. What must NOT be published

| File / content | Why |
|---|---|
| The four original `.EZB` files and all derived `.EZB` copies | client's proprietary robot configuration, scripts, soundboard audio, trained object model |
| `Docs-Proj/*.pdf` | manufacturer's manual (copyrighted) |
| `fixed/logs/usage-speech-*.txt` | contains the account email |
| `fixed/HANDOFF.md` (and its backups) | contains email, Wi-Fi SSID, hostname, PC IP |
| Any `.exe` / malware samples | never (they are quarantined locally, outside this folder) |
| Screenshots (`camera-ezb-auto.png`, `emulator-window3.png`) | review before including — may contain window/device names |
| `Start EZ-B Emulator.lnk` | points at a local install path |
| `simulation/reports/` (and any emulator logs) | raw emulator logs contain local network addresses, temporary paths and project hashes; publish the summary in `docs/TESTING-AND-VALIDATION.md` instead |

**Rule of thumb:** publish only your *original work* (code + redacted writing).
The client's robot project and any identifier-bearing artifacts stay private.

## 4. Step-by-step publishing

```bash
# 1. Review this folder once more for anything you don't want public.
# 2. Create the repo on GitHub (do NOT enable README/license/gitignore — use ours).
# 3. From this folder:
git init
git add .
git commit -m "Initial commit: ARC/EZ-B robot restoration portfolio"
git branch -M main
git remote add origin https://github.com/<you>/ez-b-robot-software-restoration.git
git push -u origin main
```

Then add the topics/license in the GitHub web UI.

## 5. License / ownership note

- **Your code** (`tests/*.py`, `scripts/*.ps1`) — license as you wish (MIT is
  suggested).
- **The described robot project** — the client's property; do **not** include or
  license it. If you want to show the scripts themselves, ask the client, and
  even then consider publishing only *short, representative excerpts* in the
  README rather than the full `.EZB` files.

## 6. Pre-push checklist

- [ ] No `.EZB`, `.pdf`, `.exe`, `.lnk`, `.png`, `logs\`, or `simulation/reports\` files are staged.
- [ ] `git grep -n` for the account email, the Wi-Fi SSID, the machine
  hostname, and the home LAN subnet (see the private `HANDOFF.md` §5 for the
  exact values) returns nothing in tracked files (including `simulation/`).
- [ ] `git grep -n "@" docs README.md PORTFOLIO.md simulation/` shows no email address.
- [ ] You have read the final diff before `git push`.
