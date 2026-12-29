# Testing & Validation

How the restoration was proven correct - and the honest limits of each evidence
class.

---

## 1. Test strategy

No physical robot was available, so correctness was established at four
increasingly-weak-but-cheap tiers:

| Tier | Tool | What it proves |
|---|---|---|
| **SIL / Emulator** | official EZ-B Emulator + real ARC, driven by `simulation/` | real ARC runtime behaviour against fake hardware, with injected sensor values and checks on the emulator's own command log |
| **Emulator** | manual ARC + EZ-B Emulator runs | load/connect/handshake/camera binding and basic runtime behaviour |
| **Simulator** | `tests/ezscript_sim.py` (custom) | script *logic* - control flow, thresholds, timing |
| **Static** | `tests/validate_project.py`, `tests/security_scan.py` | structure, integrity, wiring, content safety |

Every result is tagged with its tier so "verified" is never overstated. SIL and
emulator results are ARC-tier evidence only: they do **not** test the physical
robot's servos, sensors, power, optics, speaker or Wi-Fi.

## 2. The offline test suite - 99 checks, 4 suites

| Suite | Checks | Scope |
|---|---|---|
| `validate_project.py` | 41 | original hashes, XML validity, GUID uniqueness, control-command target resolution, phrase limit, no invalid camera command, backup restorability |
| `security_scan.py` | 23 | content scan (20 project files), filesystem, quarantine integrity, autorun persistence |
| `simulate_sensors.py` | 20 | motion/light thresholds, cooldown, busy-loop, branch isolation |
| `simulate_connection.py` | 15 | fallback chain, watchdog blocking, no-overlap, bounded retry |

**Result: 99 / 99 passed.** The full suite reads the private `.EZB` files (not
in this repository). The 99 count includes the 2026-12-29 pre-O-07-fix backup,
which the dynamic security content scan covers.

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

- **Tokenizer** - numbers, strings, `$variables`, words, operators.
- **Recursive-descent expression parser** - precedence (`or` < `and` < comparison
  < `+/-` < `*//`), function calls, grouping.
- **Interpreter/simulator** - labels/goto, `if/elseif/else/endif`, assignment,
  `sleep`, and mocked hardware: `getADC`, `IsConnected`, `GetRandom`, `Say`,
  `Set`, servos, `ControlCommand`.
- **Blocking-script model** - `ScriptStartWait` runs the target inline and
  `ConnectN` burns a ~3 s timeout, modelling the *no-overlap* property.

Run it standalone (no client files) with `py demo_standalone.py`.

## 4. What the simulation proved

- **Sensors:** the motion branch announces + snapshots + starts animation on a
  threshold crossing, enforces a >=45 s cooldown, and is silent when idle; the
  light branch selects exactly one branch and toggles the eyes.
- **Connection:** `Verbinden` stops at the first live slot; the watchdog blocks
  on `ScriptStartWait` (start/end strictly alternate -> no overlapping
  reconnects) and retries at a bounded rate (10 attempts in 5 min).

## 5. Emulator-level evidence (real ARC, fake hardware)

### 5.1 Earlier manual emulator checks

- Project loads with **20 skills**, no errors.
- Connection -> `5 EZBs, 1 connected`; firmware handshake `2026.5.11.0`.
- Camera at bare `EZB://` **auto-bound** to the connected EZ-B and streamed the
  test pattern in the earlier manual run.
- `ConnectionEstablished` auto-started the servo/motion/light scripts.
- Dead-slot fallback cost **3.24 s** before the next slot connected.
- `ScriptStartWait` blocks until the target script finishes (the line after the
  call ran 3.10 s after connect, i.e. after the trailing sleep).
- `ScriptStart` on an already-running sensor script neither duplicates nor
  restarts it.
- Disconnect button -> sensor loops exit -> watchdog reconnects in ~12 s ->
  exactly one copy of each loop runs.

### 5.2 Software-in-the-loop harness (`simulation/`)

`simulation/runner.py` loads a temporary copy of the private daily-use project
in real ARC against Synthiam's EZ-B Emulator, rewrites only the five connection
slots to loopback, injects fake ADC values (and optionally clicks real ARC
buttons), checks the emulator's own log, writes a report and cleans up. It
never modifies the project files or stops a session it did not start. The
harness code and scenario YAML files are in this repository; the raw private
reports are not included because emulator logs contain local network addresses,
temporary paths and project hashes.

The SIL suite has **8 scenarios / 36 checks** (separate from the 99 offline
checks), plus compatibility probes that are not pass/fail scenarios:

| Scenario | Result | Evidence |
|---|---|---|
| SIM-006 - motion + darkness together | **passed after the O-07 fix; pre-fix intermittent** | pre-fix: 1 of 5 runs passed; 4 runs never switched D8/D9 on (the light script stalled at `Say()`), while the motion branch and animation ran. Post-fix (shared `$SayBusy` guard in the daily-use sensor scripts): **3 of 3** full runs passed with D8/D9 On at +0.9-1.0 s, eyes staying on and animation running |
| SIM-017 - Disconnect button -> watchdog | **pass** | no ADC reads for 5.9 s while disconnected; reconnect at 5.87 s; one loop copy each (2.45 / 1.20 reads/s); connected at end |
| SIM-018 - motion-triggered witch voice | **8 of 9 kept runs passed** | Soundboard v4 voice clips streamed to the emulator in all 9 runs (sizes match embedded files); 1 run failed the audio-stop check with six extra sound-only clips from +27 s to shutdown (cause undetermined, not reproduced in 5 later runs). `Say()` is PC-side and not in the log; emulator plays no sound. D8/D9 stayed off in 6 of 9 pre-fix runs and came on in 3 (the 2 clean pre-fix runs and post-fix `20261229-020417-SIM-018`) |
| SIM-019 - 200 ms emulator response delay | **pass** | delay box set/read back 200 ms; connect 1.1 s vs 0.2-0.3 s; motion branch, two animation actions, stop and connection all OK |
| SIM-020 - emulator camera server on port 24 | **known limitation O-01** | Camera skill opened a TCP connection to the emulator camera server (Video-tab log), motion/animation ran, but **no snapshot JPEG** appeared in the snapshot folder within 30 s |
| SIM-021 - Demo Modus Start button | **pass** | 4 Audio Play actions at demo +2.1 / +17.1 / +32.1 / +47.2 s; STAND (`D6 = 20`) at +60.1 s; quiet afterwards. First run failed only on a removed `Set Volume` check the emulator never logs |
| SIM-022 - cooldown / repeated trigger / second cycle | **pass** | repeated 4095 during animation ignored; no action for 24 s before the second trigger; second trigger at +57 s started a new animation (+61.5 / +76.6 s) that stopped |
| SIM-023 - light `Sleep(100000)` light-to-dark transition | **pass** | eyes off at +1.8 s, no eye commands for 76 s, eyes on at +102.8 s after the 100 s sleep. First run failed only on a runner `NameError` in the new check rule (fixed) |

The first-run failures (SIM-021 and SIM-023) were harness/check errors, not
project failures: both reports were kept in the private workspace and the
reruns passed.

**Pre-fix live re-run (2026-12-29 01:27-01:46):** the complete runner (all 8
scenarios) exited 0 with the same outcomes — SIM-017/018/019/021/022/023
passed; SIM-006 was known-limitation O-07 (`20261229-012751-SIM-006`);
SIM-020 was known-limitation O-01 (`20261229-013325-SIM-020`). Both probes
were rerun immediately afterwards and matched the earlier outcomes
(`20261229-014001-FIRMWARE-profiles`, `20261229-014352-PROJECT-variants`).

**O-07 fix and post-fix verification (2026-12-29 02:01-02:18):**
`Bewegungs-Sensor` and `Licht-Sensor` in `daily-use\Hexe - Daily Use.EZB` now
serialize every `Say()` through a shared `$SayBusy` guard (`:wait_say_*` loop
with `sleep(100)`, set before `Say()`, clear after; pre-fix file backed up under
`fixed\backups\20261229-015914`). No original `.EZB` and no other copy was
changed; `known_limitation: O-07` was removed from SIM-006. The full runner
after the fix exited 0: SIM-006 (`20261229-020131-SIM-006` plus repeat runs
`20261229-021610-SIM-006`, `20261229-021809-SIM-006`), SIM-017
(`20261229-020247-SIM-017`), SIM-018 (`20261229-020417-SIM-018`), SIM-019
(`20261229-020552-SIM-019`), SIM-021 (`20261229-020856-SIM-021`), SIM-022
(`20261229-021131-SIM-022`) and SIM-023 (`20261229-021404-SIM-023`) passed;
SIM-020 (`20261229-020722-SIM-020`) remained known-limitation O-01. All
post-fix dark inject runs switched D8/D9 on. Both probes were rerun after the
fix and reproduced the earlier outcomes.

### 5.3 Compatibility probes

**Firmware profiles** (`simulation/firmware_probe.py`, all 8 emulator profiles;
not pass/fail scenarios):

| Profile | Connected | Observed |
|---|---|---|
| `EZB_v4_OS_With_Comm_1`, `EZB_v4_OS_With_Comm_2` (default), `EZB_v4_OS_IoTiny` | yes | full v4 handshake; motion/light responses, servo/PWM commands and Soundboard audio stream; no ARC message boxes |
| `EZB_v3_OS`, `CapabilityController` | yes | D8/D9 On and servo commands, but **no Soundboard audio**; ARC shows "Capability 'Can stream Audio v4 codec' is not supported on this EZB device" |
| `EZB_v3_BootLoader` | no | ARC shows the EZB v3 bootloader upgrade dialog |
| `Client_Already_Connected` | no | ARC shows "A client is already connected to this EZB..." |
| `Unknown` | no | ARC shows "This device is not an EZB..." |

Only the three v4 firmware profiles carried the full v4 command set including
Soundboard audio in this probe. The SIL scenarios still use
`EZB_v4_OS_With_Comm_2` only.

**Project variants** (`simulation/project_probe.py`): all 5 fixed `.EZB`
variants (on temporary copies) load and connect in ARC 2026.11.25.00 against
the emulator. The 12-phrase reference copies show ARC Free's >10-phrases prompt
during load; the harness answers it ("Do not upgrade, continue using ARC with
limited functionality", then OK). Only `daily-use\Hexe - Daily Use.EZB` and the
older `daily-use\Hexe - Emulator Test.EZB` auto-start the sensor loops and
react to a 4095 inject; the two top-level reference copies and the superseded
`emulator-test\` copy do not (only ADC meter reads). The first probe run failed
to load the 12-phrase copies before the prompt handler existed and was kept;
the rerun succeeded. The parent-folder 2024 originals were not opened and older
ARC versions were not tested (only 2026.11.25.00 is installed).

**Speech recognition (read-only diagnosis, 2026-12-29):** Windows exposes
`en-US` (`MS-1033-80-DESK`) and `de-DE` (`MS-1031-80-DESK`) recognizers plus a
present microphone array and speakers; a .NET `de-DE` `SpeechRecognitionEngine`
could open the default audio input. ARC 2026.11.25.00 still logged
`Speech Recognition Culture: de-DE`, `Loaded speech recognition successfully`,
then a grammar/recognizer language-mismatch error, and showed "Voice
recognition was not able to start ... no listening device or your operating
system is not supported". The harness dismisses that box before connecting and
records `speech_recognition_available: false`. The cause is ARC/OS
configuration, not a missing language pack. No Windows setting was changed;
voice commands remain untested.

### 5.4 Findings and open issues

- **O-07 (ARC-side, intermittent; fixed in the daily-use scripts):** when two
  scripts call `Say()` at almost the same moment, the later call finishes and
  the earlier one can stall indefinitely, so the rest of that script never
  runs. The emulator log shows this only as missing servo/eye commands.
  Diagnostic copies with marker commands confirmed either script can be the
  stalled one and removing one `Say()` lets both finish. On 2026-12-29 the
  daily-use `Bewegungs-Sensor` and `Licht-Sensor` were changed to serialize
  `Say()` through a shared `$SayBusy` guard; 3 of 3 post-fix SIM-006 runs
  passed with D8/D9 on, eyes staying on and animation running. The underlying
  ARC bug is not fixed, other project copies keep the old scripts, and
  physical hardware is untested.
- **O-01 / H-06:** snapshot JPEG save is still unproven. The emulator camera
  server accepts ARC's TCP connection (SIM-020) but no `.jpg` is saved; the
  physical camera and snapshot bytes remain untested.
- **One unexplained SIM-018 run:** six extra sound-only Soundboard clips streamed
  after the trigger ended with no servo or eye commands, although the fake ADC
  had been idle since +20 s; it did not recur in 5 later runs and ARC's
  `Speaking watchdog: forced drain after 60000ms` line also appeared in the
  first three of those passing runs, so that line alone does not explain it.
  Cause undetermined; all 9 reports are kept in the private workspace.
- **Physical commissioning is still pending:** no servo moved, no ADC was
  measured on hardware, no camera photon was captured, no speaker played.

## 6. Honest limitations

- **No physical actuation.** Servo angles, torque, end stops, supply sag, optics
  and acoustics are outside every tier above.
- **Mocked sensors.** ADC values are chosen *around* the configured thresholds;
  they do not validate the thresholds themselves. The emulator has one fake ADC
  value for all channels, so motion and light cannot be triggered separately.
- **Mocked connection.** `ConnectN` is a boolean; real TCP/DHCP/Wi-Fi are not
  modelled. SIM-019's 200 ms delay is a fixed per-response emulator delay, not
  network emulation. A disconnect means the Connection skill's Disconnect
  button, not a Wi-Fi drop or power loss.
- **No audible audio.** The emulator only logs Soundboard command traffic and
  plays nothing; PC speaker output and ARC's `Say()` are not captured. Soundboard
  clip sizes were matched to the project's embedded files, but audibility,
  volume, pronunciation and speaker hardware are untested.
- **Camera server evidence is partial.** ARC's camera TCP connection is seen in
  the Video-tab log, but no snapshot JPEG was written and no image bytes were
  judged.
- **ARC version.** Tested with ARC Free 2026.11.25.00 and the EZ-B Emulator from
  the same installation only; older ARC versions were not tested.
- **Speech recognition** could not start inside ARC on the test PC (see 5.3);
  spoken phrases and the project's voice-command handlers remain untested at
  runtime.
- **Raw emulator logs/reports are excluded** from this repository (local network
  addresses, temporary paths, project hashes). The harness code and scenarios
  are included; the private reports are summarised here.
- **No ML/VLA/PyTorch.** The project consumes ARC's pre-trained speech/object
  models; nothing was trained.

## 7. Production readiness

See `PRODUCTION-READINESS.md` for the go/no-go audit and `ON-SITE-SAFETY.md`
for the mandatory hazard/heat-stop/security protocol: the software package is
**ready for controlled use** (emulator-verified, 99/99 offline checks, 8 SIL
scenarios, fixed O-07 guard, clean manifest), while **unattended physical
deployment is not yet ready** because hardware commissioning, ARC speech
recognition, camera snapshot bytes, hard-disconnect recovery and the
SIM-018 anomaly remain open. Software cannot guarantee zero physical hazards or
zero heat; hardware protection and supervised stop rules are required.

## 8. What remains for physical commissioning

A documented procedure (not reproduced here, it references the excluded project)
covers: power-under-load, mouth servo range, sensor threshold calibration,
output drivers, camera snapshot bytes, audio, watchdog live reconnect, German
speech recognition with a real microphone, and a 30-minute soak.
