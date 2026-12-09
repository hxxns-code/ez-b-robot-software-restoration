# Robot Software Restoration & Testing — Animatronic (Synthiam ARC / EZ-B v4)

> Reverse-engineering, restoration, and validation of a consumer animatronic
> robot's software environment, including a custom EZScript interpreter and
> offline test suite, and an incident response on four suspicious executables.

A portfolio case study in **robotics software engineering, debugging, and
security**: I took over a partially-broken Synthiam ARC robot project, mapped its
closed XML format, identified and corrected **18 defects**, built a **custom
offline interpreter + 98-test suite** to prove the fixes without hardware, and
documented the whole thing for a seamless handover.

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
| Robotics simulation & testing | ✅ | Custom EZScript interpreter + emulator-based verification |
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
   simulator (`tests/ezscript_sim.py`) and a **98-test suite** across 4 domains
   (structure, security, sensors, connection).
5. **Conducted a security incident response** — quarantined four byte-identical
   suspicious executables, audited the project tree and Windows autorun
   persistence, and codified the scan as a repeatable test (`tests/security_scan.py`).
6. **Documented everything** — handover notes, changelog, install/run/test
   guides, acceptance criteria, and an honest limitations register.

## Repository structure

```
├── README.md                        ← this file
├── PORTFOLIO.md                     ← structured presentation + transferable skills
├── GITHUB-PUBLISH-GUIDE.md          ← what to include/exclude + how to publish
├── docs/
│   ├── RESTORATION-METHODOLOGY.md   ← how the restoration was done
│   ├── SECURITY-ASSESSMENT.md       ← the incident response, redacted
│   └── TESTING-AND-VALIDATION.md    ← test strategy + evidence + limits
├── tests/
│   ├── ezscript_sim.py              ← custom EZScript interpreter (self-contained)
│   ├── harness.py                   ← test recorder
│   ├── validate_project.py          ← structural validation suite (41 checks)
│   ├── security_scan.py             ← content/filesystem/persistence scan (22 checks)
│   ├── simulate_sensors.py          ← sensor logic simulation (20 checks)
│   ├── simulate_connection.py       ← connection/watchdog simulation (15 checks)
│   ├── run_tests.py                 ← runner
│   ├── demo_standalone.py           ← runnable demo (no project files needed)
│   └── README.md
└── scripts/
    ├── Find-EZB.ps1                 ← UDP-4242 device discovery helper
    ├── find-robot-ip.cmd            ← wrapper
    └── setup-german.ps1             ← German speech-language setup
```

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

- **98 / 98 automated checks pass** across 4 suites (structural 41, security 22,
  sensors 20, connection 15).
- **Emulator-verified** (real ARC runtime, fake hardware): project load (20
  skills), connection + firmware handshake, `EZB://` camera auto-bind, sensor
  auto-start, 3.24 s dead-slot fallback.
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
  physics simulation.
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
