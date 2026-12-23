# Testing & Validation

How the restoration was proven correct — and the honest limits of each evidence
class.

---

## 1. Test strategy

No physical robot was available, so correctness was established at three
increasingly-weak-but-cheap tiers:

| Tier | Tool | What it proves |
|---|---|---|
| **Emulator** | official EZ-B Emulator + ARC | real ARC runtime behaviour against fake hardware |
| **Simulator** | `tests/ezscript_sim.py` (custom) | script *logic* — control flow, thresholds, timing |
| **Static** | `tests/validate_project.py` | structure, integrity, wiring |

Every result is tagged with its tier so "verified" is never overstated.

## 2. The offline test suite — 98 checks, 4 suites

| Suite | Checks | Scope |
|---|---|---|
| `validate_project.py` | 41 | original hashes, XML validity, GUID uniqueness, control-command target resolution, phrase limit, no invalid camera command, backup restorability |
| `security_scan.py` | 22 | content scan (12 files), filesystem, quarantine integrity, autorun persistence |
| `simulate_sensors.py` | 20 | motion/light thresholds, cooldown, busy-loop, branch isolation |
| `simulate_connection.py` | 15 | fallback chain, watchdog blocking, no-overlap, bounded retry |

**Result: 98 / 98 passed.**

```bash
cd tests
py run_tests.py        # exit 0 = all suites pass
```

The runner is safe to invoke concurrently: each run aggregates its suites in a
private temporary directory and publishes `results-*.json` / `test-results.json`
with atomic replaces, so parallel runs cannot delete or half-read each other's
output.

## 3. The custom interpreter (`ezscript_sim.py`)

A self-contained (stdlib-only) EZScript interpreter built for the project:

- **Tokenizer** — numbers, strings, `$variables`, words, operators.
- **Recursive-descent expression parser** — precedence (`or` < `and` < comparison
  < `+/-` < `*//`), function calls, grouping.
- **Interpreter/simulator** — labels/goto, `if/elseif/else/endif`, assignment,
  `sleep`, and mocked hardware: `getADC`, `IsConnected`, `GetRandom`, `Say`,
  `Set`, servos, `ControlCommand`.
- **Blocking-script model** — `ScriptStartWait` runs the target inline and
  `ConnectN` burns a ~3 s timeout, modelling the *no-overlap* property.

Run it standalone (no client files) with `py demo_standalone.py`.

## 4. What the simulation proved

- **Sensors:** the motion branch announces + snapshots + starts animation on a
  threshold crossing, enforces a ≥45 s cooldown, and is silent when idle; the
  light branch selects exactly one branch and toggles the eyes.
- **Connection:** `Verbinden` stops at the first live slot; the watchdog blocks
  on `ScriptStartWait` (start/end strictly alternate → no overlapping reconnects)
  and retries at a bounded rate (10 attempts in 5 min).

## 5. Emulator-level evidence (real ARC, fake hardware)

- Project loads with **20 skills**, no errors.
- Connection → `5 EZBs, 1 connected`; firmware handshake `2026.5.11.0`.
- Camera at bare `EZB://` **auto-bound** to the connected EZ-B and streamed the
  test pattern.
- `ConnectionEstablished` auto-started the servo/motion/light scripts.
- Dead-slot fallback cost **3.24 s** before the next slot connected.

## 6. Honest limitations

- **No physical actuation.** Servo angles, torque, end stops, supply sag, optics
  and acoustics are outside every tier above.
- **Mocked sensors.** ADC values are chosen *around* the configured thresholds;
  they do not validate the thresholds themselves.
- **Mocked connection.** `ConnectN` is a boolean; real TCP/DHCP/Wi-Fi are not
  modelled.
- **ARC scheduling** (single-instance vs. spawning) is *assumed*, not proven.
- **No ML/VLA/PyTorch.** The project consumes ARC's pre-trained speech/object
  models; nothing was trained.
- The interpreter supports the EZScript subset the project uses; unknown
  constructs are recorded as `unparsed`, not silently executed.

## 7. What remains for physical commissioning

A documented procedure (not reproduced here, it references the excluded project)
covers: power-under-load, mouth servo range, sensor threshold calibration,
output drivers, camera snapshot bytes, audio, watchdog live reconnect, and a
30-minute soak.
