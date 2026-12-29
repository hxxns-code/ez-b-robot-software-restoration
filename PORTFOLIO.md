# Portfolio Presentation — Robot Software Restoration

**Target:** Working Student – Robot Learning, RoboService GmbH (Berlin).
**Project:** Restoration + inspection of a Synthiam ARC / EZ-B v4 animatronic
robot's software environment.

This document is written to be read *by an interviewer*, mapping what was done to
skills a robot-learning team cares about — with honest boundaries on what this
project does **not** demonstrate.

---

## 1. The story in one paragraph

I inherited a broken consumer robot: a Synthiam ARC project for a Halloween
animatronic driven by an EZ-B v4 controller. The software loaded but behaved
wrongly — voice commands moved the wrong motor, the robot went deaf after every
connection, a sensor loop pinned the CPU, and a camera/animation chain never
fired. I reverse-engineered the closed `.EZB` XML format, corrected 18 defects,
built a **custom EZScript interpreter and a 99-test offline suite** to prove the
fixes without hardware, quarantined four suspicious executables found in the
delivery, and produced a fully documented handover. The result is a
self-verifying software package that needs only physical calibration to run.

## 2. Transferable skills → role relevance

### Software engineering (core strength)
- **Reverse engineering** a closed, undocumented XML format (`.EZB`) into a
  working model (forms, GUIDs, scripts, slots, speech, camera).
- **Debugging** real behavioural bugs — wrong output pin, busy-loop, state
  left paused, event chain that never fired, timing errors.
- **Test engineering** - building a custom interpreter + 99-check regression
  suite so fixes are *provable*, not asserted.
- **Self-review** — the suite caught and fixed defects in its *own* framework
  (interpreter branch-isolation bug, wrong original-identification, a scan that
  skipped the originals).

### Robotics fundamentals (directly relevant)
- **Sensor–actuator control loops** — ADC thresholds, debounce/cooldown,
  hysteresis planning, digital output toggling.
- **State & timing** — animation timing, demo-duration arithmetic, servo limit
  clamping vs. authored frames.
- **Runtime understanding** — connection lifecycle, `ConnectionEstablished`
  hooks, blocking vs. async script commands (`ScriptStart` vs `ScriptStartWait`).
- **Resilience design** — layered connection fallback, watchdog reconnect.

### Simulation & testing (relevant to "simulation" in the job description)
- Built a **deterministic offline simulator** of the robot's scripting language
  with mocked sensors and connection - the same *category* of tooling a robot
  pipeline uses to test policies before deployment (though logic-level, not a
  physics engine).
- Built an **emulator-backed software-in-the-loop harness** (`simulation/`)
  that runs the unmodified project in real ARC against Synthiam's EZ-B Emulator
  on temporary copies, injects sensor values / clicks real buttons, and checks
  the emulator's own command log. It covers 8 scenarios / 36 checks (watchdog
  reconnect, latency, camera server, Demo Modus, motion cooldown, 100 s light
  sleep transition, voice audio path, overlapping sensor triggers) plus
  compatibility probes over 8 firmware profiles, 5 project variants and a
  read-only speech-recognition diagnosis.
- **Honest runtime findings:** discovered an intermittent ARC-side stall when
  two scripts call `Say()` together (O-07), then fixed it in the daily-use
  scripts with a shared `$SayBusy` speech guard (3 of 3 post-fix SIM-006 runs
  passed with D8/D9 on), showed the snapshot JPEG is still unproven even with
  the emulator camera server (O-01), and kept/reported one unexplained
  extra-audio run instead of hiding it.

### Security (transferable)
- Malware triage, quarantine, integrity hashing, persistence-surface audit,
  content scanning, and honest evidence classification.

### Documentation / technical operations (transferable)
- Install/run/test/handover docs, discovery tooling, a reproducible setup
  script, and an honest limitations register.

## 3. Honest relevance assessment vs. RoboService

RoboService's role emphasises **imitation learning, VLA policies, PyTorch,
simulation, and robot learning**. I assess this project against that honestly:

| Requirement | This project's position |
|---|---|
| **PyTorch / model training** | ❌ Not demonstrated. No model was trained or loaded in Python. |
| **Imitation learning / VLA** | ❌ Not demonstrated. |
| **Simulation** | ⚠️ *Adjacent* — I built a custom logic-level interpreter/simulator plus a real-ARC + EZ-B Emulator SIL harness with injected inputs and command-log checks, but **not** a physics/RL simulator (MuJoCo/Isaac/NVIDIA Isaac Lab). |
| **Robot control / actuation / sensors** | ✅ Demonstrated at the logic/config level (no physical robot). |
| **Software engineering & testing** | ✅ Strongly demonstrated. |
| **Real robot debugging / runtime understanding** | ✅ Demonstrated (via emulator + static analysis). |

**Bottom line:** this project is strong evidence of the **engineering
foundations** a robot-learning team needs (control logic, sensors, simulation
harness, rigorous testing, debugging real robot software) — and it is an honest
"gap" on the **ML/VLA/PyTorch** side. The recommended framing: *"strong robotics
software engineering + testing foundation, currently learning the ML/VLA stack"*
rather than claiming machine-learning experience that the source files do not
support.

## 4. Suggested talking points (interview)

1. **The busy-loop fix** — explain how a missing `else` branch turned an idle
   sensor into a CPU peg, and how a simulation made it measurable (5 ADC reads
   vs. thousands per 5 s).
2. **The watchdog re-entrancy problem** — why `ScriptStartWait` (blocking) beats
   a timing-guess counter, and how the simulator proved "no overlap" by
   strict start/end alternation.
3. **The branch-isolation bug in my own interpreter** — finding and fixing a bug
   in my own test tooling, and adding a regression test for it.
4. **The reverse-engineering method** — how I inferred the `.EZB` schema from
   samples and turned it into validation rules.
5. **Security honesty** - why I reported the malware as "strongly suspected"
   rather than "confirmed", and what would be needed to confirm it.
6. **Runtime testing honesty** - how the SIL harness found an intermittent
   ARC-side `Say()` stall (O-07), verified a script-level `$SayBusy` fix in the
   daily-use project, kept failed/anomalous reports instead of cherry-picking,
   and clearly marked emulator results as not hardware proof.

## 5. Evidence map

| Claim | Where it's evidenced |
|---|---|
| 18 defects corrected | `docs/RESTORATION-METHODOLOGY.md` (register) |
| 99/99 tests | `tests/` + `docs/TESTING-AND-VALIDATION.md` |
| Custom interpreter | `tests/ezscript_sim.py` |
| SIL harness (8 scenarios / 36 checks) + probes | `simulation/` + `docs/TESTING-AND-VALIDATION.md` |
| Runtime findings O-07 / O-01 / SIM-018 anomaly | `docs/TESTING-AND-VALIDATION.md` + `simulation/README.md` |
| Security incident | `docs/SECURITY-ASSESSMENT.md` |
| No physical robot / no ML | stated explicitly in `README.md` and here |
