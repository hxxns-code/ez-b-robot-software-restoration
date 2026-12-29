# Robot Software Restoration & Testing — Animatronic (Synthiam ARC / EZ-B v4)

> Reverse-engineering, restoration, and validation of a consumer animatronic
> robot's software environment, including a custom EZScript interpreter, an
> offline test suite, an emulator-backed software-in-the-loop harness, and an
> incident response on four suspicious executables.

A portfolio case study in **robotics software engineering, debugging, and
security**: I took over a partially-broken Synthiam ARC robot project, mapped its
closed XML format, identified and corrected **18 defects**, built a **custom
offline interpreter + 99-test suite** and an **emulator-backed SIL harness**
(8 scenarios / 36 checks + firmware and project-variant probes) to test the
fixes without hardware, and documented the whole thing for a seamless handover.

---

## Overview

| | |
|---|---|
| **Subject** | A "Lunging Haggard Witch" animatronic prop retrofitted with an **EZ-Robot EZ-B v4** controller (mouth servo, two eye outputs, motion + light sensors, camera, speaker, microphone). |
| **Software** | Synthiam **ARC** (free edition) — robot projects stored as `ConfigurationV2` XML (`.EZB`). |
| **Robot language** | **EZScript** — ARC's built-in scripting language (labels/goto, `if/elseif/else`, variables, `sleep`, `ControlCommand`, servo/digital/speech commands). |
| **My role** | Reverse-engineering, restoration, debugging, test-engineering, security incident response, documentation, handover. |
| **Status** | Software complete and self-testing; **physical commissioning pending** (no robot hardware was available during the work). |

### What the project demonstrates

| Capability | Demonstrated? | Evidence |
|---|---|---|
| Robot control logic | ✅ | EZScript control flow, state, timing (`if/goto/sleep/variables`) |
| Movement / behaviour scripts | ✅ | `Auto Position` frames, `Animation`, `Ani-Kontrolle`, `Demo Modus`, servo limits |
| Sensor integration | ✅ | Motion sensor (ADC2), light sensor (ADC0) — threshold + cooldown logic |
| Camera integration | ✅ | Camera skill, `CameraSnapshot`, `EZB://` auto-bind, tracking config |
| Actuator / servo control | ✅ | Mouth servo D6 (limits), eye outputs D8/D9, switched outputs D0–D3, PWM D23 |
| Robotics simulation & testing | ✅ | Custom EZScript interpreter + emulator-backed SIL harness (`simulation/`, 8 scenarios / 36 checks) + compatibility probes |
| Machine learning / imitation learning / VLA | ❌ | **Not present** — see "Honest limitations" |

---

## Hardware & software environment

- **Controller:** EZ-Robot **EZ-B v4** (firmware `2026.5.11.0`).
- **Platform:** Synthiam **ARC** (free edition), Windows 11.
- **Actuators/sensors implied by the config:** 1× servo (mouth), 2× eye outputs,
  4× switched outputs, 1× PWM output, motion sensor (ADC2), light sensor (ADC0),
  camera, soundboard, microphone.
- **Connectivity:** 5 connection slots (primary / emulator / AP-mode / 2 spare),
  camera auto-binding via bare `EZB://`, UDP-4242 device discovery.
- **Robot language:** EZScript (see `tests/ezscript_sim.py` for the subset I
  reverse-engineered).

## Technical architecture

An ARC project (`.EZB`) is an XML document holding a flat list of "forms"
(skills) — `Connection`, `Camera`, `SpeechRecognition`, `Soundboard`, `Auto
Position`, `Servo Blocker`, ADCMeters, and `Script` forms that carry EZScript.
Behaviour is wired together by `ControlCommand("<Form>", "<Command>")` calls
between forms, triggered by:

1. **`ConnectionEstablished`** — runs on connect, auto-starts the behaviour loops
   and the watchdog on every slot.
2. **Sensor loops** (`Bewegungs-Sensor`, `Licht-Sensor`) — poll ADC channels and
   drive speech / eyes / camera / animation.
3. **Speech Recognition** — maps spoken phrases to `ControlCommand` actions.
4. **`Verbindungs-Wächter`** — a watchdog that reconnects through `Verbinden`
   using ARC's native blocking `ScriptStartWait`.

```
             ┌─────────────────────────  .EZB (ConfigurationV2 XML)  ────────┐
             │  Connection ── ConnectionEstablished ──► Servo Blocker        │
             │        │                                   Bewegungs-Sensor   │
             │        │                                   Licht-Sensor       │
             │        │                                   Verbindungs-Wächter│
             │        └── Verbinden (sequential Connect0..4, stop on success)│
             │  Camera (EZB:// auto-bind)  ◄── Bewegungs-Sensor (snapshot)   │
             │  SpeechRecognition (10 phrases) ──► eyes D8/D9, animations     │
             │  Soundboard / Auto Position / ADCMeter / EZ-B v4 Info          │
             └──────────────────────────────────────────────────────────────┘
```

## My contributions

1. **Reverse-engineered the `.EZB` format** — form model, GUIDs, script
   extraction, connection slots, speech phrases, camera config.
2. **Restored functionality — 18 defects corrected**, including the highest-impact
   bugs (see `docs/RESTORATION-METHODOLOGY.md`):
   - voice commands drove the *mouth* servo instead of the eyes (D6/D7 → D8/D9);
   - a light-sensor busy-loop pinned the CPU when idle;
   - the robot was *deaf after connect* (`PauseOn` / `Paused=true`);
   - a snapshot/animation chain that never fired (moved to the motion event);
   - a non-existent camera command, a dead snapshot path, wrong animation/demo
     timings, an over-limit phrase list.
3. **Built a resilient connection layer** — a 5-slot layout, a sequential
   `Verbinden` connector, and a connection watchdog with native blocking
   `ScriptStartWait` (no re-entrant reconnects).
4. **Built an offline test framework** — a custom EZScript tokenizer + parser +
   simulator (`tests/ezscript_sim.py`) and a **99-test suite** across 4 domains
   (structure, security, sensors, connection).
5. **Built an emulator-backed software-in-the-loop harness** (`simulation/`) —
   drives the real ARC against Synthiam's EZ-B Emulator on temporary copies of
   the project, injects sensor values / clicks real buttons, checks the
   emulator's own command log and cleans up. It covers **8 scenarios / 36
   checks** (latency, camera server, Demo Modus, cooldown, sleep transition,
   watchdog, voice audio path, motion+darkness) and includes probes for all 8
   emulator firmware profiles and all 5 fixed project variants. Findings were
   reported honestly, including an intermittent ARC-side `Say()` stall (O-07),
   fixed in the daily-use scripts with a shared `$SayBusy` guard (3/3 post-fix
   SIM-006 runs passed), an unproven snapshot save (O-01), and one unexplained
   audio-clip run.
6. **Conducted a security incident response** — quarantined four byte-identical
   suspicious executables, audited the project tree and Windows autorun
   persistence, and codified the scan as a repeatable test (`tests/security_scan.py`).
7. **Documented everything** — handover notes, changelog, install/run/test
   guides, acceptance criteria, and an honest limitations register.

## Repository structure

```
├── README.md                        ← this file
├── PORTFOLIO.md                     ← structured presentation + transferable skills
├── GITHUB-PUBLISH-GUIDE.md          ← what to include/exclude + how to publish
├── docs/
│   ├── RESTORATION-METHODOLOGY.md   ← how the restoration was done
│   ├── SECURITY-ASSESSMENT.md       ← the incident response, redacted
│   ├── TESTING-AND-VALIDATION.md    ← test strategy + evidence + limits
│   ├── PRODUCTION-READINESS.md      ← go/no-go audit: software ready, physical deployment blocked
│   └── ON-SITE-SAFETY.md            ← mandatory hazard/heat-stop/security protocol for physical testing
├── tests/
│   ├── ezscript_sim.py              ← custom EZScript interpreter (self-contained)
│   ├── harness.py                   ← test recorder
│   ├── validate_project.py          ← structural validation suite (41 checks)
│   ├── security_scan.py             ← content/filesystem/persistence scan (23 checks)
│   ├── simulate_sensors.py          ← sensor logic simulation (20 checks)
│   ├── simulate_connection.py       ← connection/watchdog simulation (15 checks)
│   ├── run_tests.py                 ← runner
│   ├── demo_standalone.py           ← runnable demo (no project files needed)
│   └── README.md
├── simulation/
│   ├── runner.py                    ← SIL runner: real ARC + EZ-B Emulator, temp project copy
│   ├── environment.py               ← starts/drives/stops ARC and the emulator
│   ├── win32.py                     ← window-message wrapper (no injection)
│   ├── firmware_probe.py            ← all 8 emulator firmware profiles
│   ├── project_probe.py             ← all 5 fixed project variants
│   ├── scenarios/*.yaml             ← SIM-006, 017, 018, 019, 020, 021, 022, 023
│   └── README.md                    ← harness docs, results summary, limits
└── scripts/
    ├── Find-EZB.ps1                 ← UDP-4242 device discovery helper
    ├── find-robot-ip.cmd            ← wrapper
    └── setup-german.ps1             ← German speech-language setup
```

The SIL harness and probes need the private `.EZB` copies, an installed ARC +
EZ-B Emulator, and a desktop Windows session; the raw private reports/logs are
excluded from this repository (see the publish guide), and the evidence is
summarised in `docs/TESTING-AND-VALIDATION.md`.

## Getting started (runnable without the client's files)

```bash
# Python 3.8+ (stdlib only)
cd tests
py demo_standalone.py     # runs synthetic robot-logic through the interpreter
```

The full suite (`py run_tests.py`) reads the client's proprietary `.EZB` files,
which are **intentionally not in this repository** (see the publish guide). The
interpreter core (`ezscript_sim.py`) is self-contained and fully demonstrated by
the standalone demo.

## Testing & validation (summary)

- **99 / 99 offline checks pass** across 4 suites (structural 41, security 23,
  sensors 20, connection 15) — includes the 2026-12-29 pre-O-07-fix backup in
  the security content scan.
- **Emulator-verified** (real ARC runtime, fake hardware): project load (20
  skills), connection + firmware handshake, `EZB://` camera auto-bind, sensor
  auto-start, 3.24 s dead-slot fallback, `ScriptStartWait` blocking,
  `ScriptStart` no-op on a running loop, Disconnect -> watchdog reconnect.
- **SIL harness** (`simulation/`): **8 scenarios / 36 checks** — after fixing
  O-07 in the daily-use sensor scripts with a shared `$SayBusy` speech guard,
  the post-fix full suite passed SIM-006, SIM-017, SIM-018, SIM-019, SIM-021,
  SIM-022 and SIM-023; SIM-006 passed 3/3 post-fix full runs with D8/D9 on
  (pre-fix it was 1 of 5 with 4 O-07 failures). SIM-018 streams the Soundboard
  v4 voice clips to the emulator (8 of 9 kept runs passed; 1 unexplained
  extra-clip run, not reproduced in 5 later runs). SIM-020 connects ARC's
  camera to the emulator camera server but still produces no snapshot JPEG
  (O-01). First runs that failed on harness/check bugs are kept and
  documented.
- **Compatibility probes**: 8 emulator firmware profiles (only the three
  `EZB_v4_OS_*` profiles carry full v4 commands + Soundboard audio), 5 fixed
  project variants (all load/connect; only the daily-use copies auto-start the
  sensor loops), and a read-only speech-recognition diagnosis (de-DE recognizer
  and microphone present, ARC still reports a mismatch and shows its error box).
- **Simulator** (custom interpreter): sensor thresholds/cooldown/branch-isolation,
  fallback chain, watchdog blocking/no-overlap, bounded retry (10 attempts / 5 min).
- Full detail and the limitations of each evidence class are in
  `docs/TESTING-AND-VALIDATION.md`.

## Honest limitations

- **No physical robot was available.** Every servo/sensor/audio behaviour is
  *logically* validated but **not physically verified** — I do not claim
  otherwise.
- **No machine learning, imitation learning, VLA, or PyTorch work** is part of
  this project. The robot uses ARC's *pre-trained* speech recognition and object
  tracking as consumables; I did not train any model.
- The custom interpreter is a **logic simulation**, not an ARC-conformance or
  physics simulation. The SIL harness adds real ARC + EZ-B Emulator evidence,
  but it still does not test servos, sensors, power, optics, speaker or Wi-Fi.
- **Audio was not heard or recorded.** The emulator logs Soundboard command
  traffic only; ARC's PC-side `Say()` output was not captured, and the emulator
  plays no sound.
- **Camera snapshots are unproven.** The emulator camera server accepted a TCP
  connection in SIM-020, but no snapshot JPEG was saved; the physical camera
  remains untested.
- **Speech recognition could not start inside ARC on the test PC** (the
  installed `de-DE` recognizer and microphone were present but ARC logged a
  language mismatch and showed its error box); voice-command handlers were not
  exercised. No Windows setting was changed.
- **O-07 is fixed only as a script-level guard:** `Bewegungs-Sensor` and
  `Licht-Sensor` in the daily-use project serialize their `Say()` calls with
  `$SayBusy`; the underlying ARC overlap bug is not fixed, other project copies
  keep the old scripts, and hardware is untested.
- **One SIM-018 extra-clip anomaly remains unexplained** (1 of 9 kept runs;
  six extra sound-only Soundboard clips streamed after the trigger ended, not
  reproduced in 5 later runs; cause undetermined and not claimed as a defect).
- The malware classification is **strongly suspected** (static evidence), not an
  independent dynamic/AV verdict.

## Relevance to robot-learning roles

This project demonstrates the **software-engineering, debugging, and
testing/validation foundations** that robot-learning work builds on — robot
control logic, sensor-actuator loops, a simulation harness, and reverse
engineering of a robot runtime — but it does **not** yet demonstrate the ML/VLA
stack (PyTorch, imitation learning, policy learning). A candid mapping is in
`PORTFOLIO.md`.

---

*Client-specific files (the `.EZB` projects, scanned manual, and logs containing
account/network identifiers) are excluded from this repository for
confidentiality. See `GITHUB-PUBLISH-GUIDE.md` for the exact inclusion policy.*
