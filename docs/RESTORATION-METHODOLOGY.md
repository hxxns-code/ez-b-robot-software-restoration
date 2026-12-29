# Restoration & Debugging Methodology

How a broken robot project was reconstructed, debugged, and made provably
correct — without physical hardware.

> Confidentiality note: the client's `.EZB` project files are **not** included in
> this repository. This document describes *what* was done and *how*, referencing
> the scripts and test IDs in `../tests/`.

---

## 1. Phase 0 — Reverse engineering the format

The input was four ARC projects (`.EZB`), each a `ConfigurationV2` XML document
with no public schema. I reconstructed the model by inspection:

- **Forms ("skills")** — a flat `ConfigurationFormList` of `ConfigurationFormV2`
  elements, each with a `Title`, a `GUID`, and type-specific payloads.
- **Scripts** — `Script` forms carry `EZScript` text (the robot's behaviour).
- **Cross-form wiring** — behaviours call each other via
  `ControlCommand("<Form>", "<Command>")`; target resolution became a validation
  rule (every target must be an existing form).
- **Connection** — a `ConnectionPorts` list (the slots) and per-slot
  `ConnectionEstablished` handlers (the auto-start hook).
- **Speech** — `SpeechRecognitionConfig` elements (the phrase list).
- **Camera** — `CameraDeviceName` (device binding) and media folder.

This model is encoded as machine-checkable rules in `tests/validate_project.py`.

## 2. Phase 1 — Defect discovery

I audited the scripts and configuration against expected behaviour and produced a
**defect register**. Distinct defects were counted once, each with a root cause
and an evidence tier. The register (18 confirmed) falls into groups:

### A. Logic bugs — the robot did the wrong thing
| ID | Defect | Root cause | Fix |
|---|---|---|---|
| D-01 | Four voice commands moved the **mouth** servo | handlers wrote D6/D7; eyes are D8/D9 | retarget to D8/D9 |
| D-02 | `Licht-Sensor` busy-loop at idle | `if >140 / elseif >1` with **no else** | `else Sleep(1000)` |
| D-06 | Robot **deaf after connect** | `ConnectionEstablished` sent `PauseOn`; skill saved `Paused=true` | remove `PauseOn`, `Paused=false` |
| D-10 | Snapshot+animation chain **never fired** | lived in `ScriptObjectFound` while `CameraTrackingObject=false` | moved to motion event |
| D-11 | `CameraTakePicture` **does not exist** | wrong command name | `controlCommand("Camera","CameraSnapshot")` |
| D-08 | Animation stopped mid-pose | `sleep(11000)` vs a 15 s animation | `sleep(16000)` |
| D-09 | `Demo Modus` ran 67 s, claiming 60 s | sleep arithmetic | rebalanced to exactly 60 s |
| D-07 | Last two phrases never loaded | 12 phrases, ARC Free loads 10 | remove 2 duplicates → 10 |

### B. Robustness gaps — only the happy path worked
| Defect | Fix |
|---|---|
| Hard-coded `192.168.1.1` everywhere | 5-slot layout + `Verbinden` + discovery helper |
| Only `Servo Blocker` auto-started | `ConnectionEstablished` on all 5 slots |
| No reconnect | `Verbindungs-Wächter` watchdog |
| Motion repeated ~every 20 s | 30 s cooldown |
| Camera IP had to be kept in sync | bare `EZB://` auto-bind |
| 32 bare string arguments | quoted (robustness, not an observed failure) |

### C. Missing / broken configuration
| Defect | Fix |
|---|---|
| `Start Kamera` form referenced but absent | added (unique GUID) |
| Snapshot path pointed at a non-existent profile | valid path |

## 3. Phase 2 — Correction discipline

- **Backup before every change** — 7 timestamped restore points, each verified to
  parse as a restore point (`validate_project.py` ST-32).
- **Byte-preserving edits** — CRLF/UTF-8 preserved when editing `.EZB`; forms
  added with fresh `uuid4()` GUIDs before `</ConfigurationFormList>`.
- **Originals immutable** — the four delivered `.EZB` files were never modified
  (SHA-256 re-verified before and after every session).

## 4. Phase 3 — Prove each fix

Every correction has a named, numbered test (`tests/`):

| Fix | Test evidence |
|---|---|
| Eyes D8/D9 | `validate_project.py` ST-10 (no `Set(D6/D7)` anywhere) |
| Busy-loop | `simulate_sensors.py` SN-15/16 (5 ADC reads / 5 s, not thousands) |
| Quoted args | ST-09 (99 calls, 0 bare) |
| Phrase limit | ST-04 (10 phrases) |
| Snapshot command | ST-08 (no `CameraTakePicture`) |
| Cooldown | SN-02/03 (≥45 s gap, ≤3 in 120 s) |
| Watchdog no-overlap | `simulate_connection.py` CN-07/08 (strict alternation) |

## 5. Phase 4 — Honest evidence classification

Every claim was labelled by how it was proven, so "verified" is never overstated:

- **EMULATOR** — ran against the official EZ-B Emulator (real ARC runtime, fake
  hardware).
- **SIMULATED** — ran through the custom interpreter (logic check, **not** ARC
  conformance).
- **INSPECTED** — proven by static configuration/code analysis.
- **UNVERIFIED** — needs the physical robot (explicitly not claimed).

This taxonomy is preserved throughout `../docs/TESTING-AND-VALIDATION.md` and was
a deliberate guard against overstating what was accomplished without hardware.

## 6. Phase 5 - Emulator concurrency and runtime testing

After the restoration, I built a software-in-the-loop harness (`../simulation/`)
that runs the unmodified project in real ARC against the official EZ-B Emulator
on temporary copies and checks the emulator's own command log. It added
runtime-tier evidence the offline interpreter cannot provide:

- **Confirmed:** `ScriptStartWait` blocks until the target script finishes,
  `ScriptStart` on a running script neither duplicates nor restarts it, and the
  Disconnect-button path reconnects through the watchdog with one loop instance
  each.
- **Found and fixed an ARC-side limitation (O-07):** when two scripts call
  `Say()` at almost the same moment, the later call finishes and the earlier
  one can stall indefinitely; the emulator log shows it only as missing output
  commands. This was reproduced intermittently and confirmed with marker
  scripts in temporary copies. On 2026-12-29 the daily-use sensor scripts were
  changed to serialize `Say()` through a shared `$SayBusy` guard; 3 of 3
  post-fix SIM-006 runs passed with D8/D9 on (the underlying ARC bug itself is
  not fixed, and hardware remains untested).
- **Confirmed software limits:** the emulator camera server accepts ARC's camera
  TCP connection but no snapshot JPEG is saved (O-01), and only the v4 firmware
  profiles carry the full Soundboard audio path in the firmware probe.
- **Honest reporting:** failed first runs caused by harness/check bugs and one
  unexplained extra-audio run (SIM-018) were kept and documented rather than
  discarded; emulator-tier results are never presented as hardware evidence.
