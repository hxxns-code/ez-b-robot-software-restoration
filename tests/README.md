# Offline Test Framework — EZScript Interpreter & Suites

A read-only, dependency-free (Python 3 stdlib) test framework for an ARC/EZ-B
robot project. It validates the project files and **simulates** the robot's
sensor and connection scripts against mocked hardware.

> The full suite reads the client's proprietary `.EZB` project files, which are
> **not included** in this repository. The reusable core (`ezscript_sim.py`) and a
> runnable demo are included so the framework can be evaluated standalone.

## Quick start (no client files needed)

```bash
py demo_standalone.py      # runs synthetic robot-logic through the interpreter
```

## Files

| File | What it does |
|---|---|
| `ezscript_sim.py` | A minimal EZScript interpreter (tokenizer + recursive-descent parser + simulator with mocked hardware). **Self-contained — the reusable core.** |
| `harness.py` | Test recorder (named/numbered checks, pass/fail/skip, JSON output). |
| `validate_project.py` | Structural validation (hashes, XML, GUIDs, wiring, backups). **Requires the `.EZB` files.** |
| `security_scan.py` | Content/filesystem/persistence security scan. **Requires the project tree.** |
| `simulate_sensors.py` | Sensor-script simulation (thresholds, cooldown, busy-loop). **Requires the `.EZB` files.** |
| `simulate_connection.py` | Connection/watchdog simulation (fallback, blocking, no-overlap). **Requires the `.EZB` files.** |
| `run_tests.py` | Runner that aggregates the suites into `test-results.json`. Concurrent-safe: each run collects results in its own temp directory and publishes atomically. |

## Running the full suite (against the private project)

The suite is path-relative: it expects `..\daily-use\Hexe - Daily Use.EZB` and
the surrounding `fixed\` layout of the original (private) project. To run it in
full, place this `tests\` folder back inside that project's `fixed\` directory:

```bash
cd fixed\tests
py run_tests.py     # exit 0 = all suites pass (99 checks)
```

## The simulator (`ezscript_sim.py`)

Supported subset (the constructs the project actually uses): labels/goto,
`if/elseif/else/endif`, `sleep`, `$var = expr`, comments, `getADC`,
`IsConnected`, `GetRandom`, `Say`, `controlCommand`, `Set`, `SetServoMin/Max`,
`SetVolume`, `Print`, and expressions with `+ - * / > < >= <= = <>` and
`and`/`or`.

**Concurrency model (approximate, NOT ARC-verified):** `ScriptStartWait` runs the
target inline (blocking), `GetStatus` returns a running-state mock, and each
`ConnectN` burns a ~3 s timeout. This models the *blocking* property (no
overlap) but not ARC's real thread/instance lifecycle.

Results are **simulations** - logic checks, never a substitute for physical or
emulator testing.

## Emulator-backed SIL harness (separate from this offline suite)

The `simulation/` folder contains the software-in-the-loop harness that drives
the real ARC and Synthiam EZ-B Emulator on a temporary copy of the private
project (8 scenarios / 36 checks, plus firmware-profile and project-variant
probes). It is **not** part of `run_tests.py` and needs ARC, the emulator, the
private `.EZB` copies and a desktop Windows session to run. Results and known
limitations (O-07 overlapping `Say()` — fixed in the daily-use scripts with a
shared `$SayBusy` guard and verified 3/3 post-fix SIM-006 runs — O-01 snapshot
save, the one unexplained SIM-018 extra-clip run) are summarised in
`../docs/TESTING-AND-VALIDATION.md` and `../simulation/README.md`. Raw reports
are excluded from this repository.
