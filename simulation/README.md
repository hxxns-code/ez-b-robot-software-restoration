# Software-in-the-loop harness

Runs the **real** WITCH project in the **real** Synthiam ARC against Synthiam's
official **EZ-B Emulator**, feeds the emulator sensor values, and checks what
ARC sends to the "robot". The project's own scripts run unmodified; only the
connection slots of a temporary copy are pointed at the emulator.

These runs show how ARC behaves with the emulator. They do **not** test servos,
sensors, audio or Wi-Fi on the physical witch.

The harness code and scenario definitions are included for review. Running them
needs the private `.EZB` project copies, an installed Synthiam ARC + EZ-B
Emulator and a desktop Windows session; the raw reports from the private
workspace are **not** included here because emulator logs contain local network
addresses and temporary paths. The results are summarised in
`docs\TESTING-AND-VALIDATION.md`.

## Requirements

- Windows with ARC installed in
  `C:\Program Files (x86)\Synthiam Inc\ARC by Synthiam` (ARC and `EZ-B Emulator.exe`).
- Python 3 with `PyYAML` and `psutil` (`py -m pip install pyyaml psutil`).
- No other ARC or emulator session running. The runner refuses to start if one
  is, and it never stops a process it did not launch.

## Run

```bat
py -B simulation\runner.py                 :: all scenarios
py -B simulation\runner.py --scenario SIM-006
py -B simulation\runner.py --list
py -B simulation\runner.py --strict
py -B simulation\firmware_probe.py         :: all emulator firmware profiles
py -B simulation\project_probe.py          :: all fixed project variants
```

- Exit code 0: every scenario passed, or reproduced only a documented known
  limitation (an expectation marked `known_limitation` that failed as expected).
  `--strict` returns 0 only if every check of every scenario passed.
- A full run of all 8 scenarios takes about 15 minutes (each run loads ARC for
  20-25 s plus its scripted waits; SIM-022 and SIM-023 wait ~2 minutes each).
- `firmware_probe.py` is a separate compatibility probe, not a pass/fail
  scenario: it tries every firmware profile in the emulator's list and writes one
  report with per-profile logs (about 3 minutes).
- `project_probe.py` is the same kind of probe for every `.EZB` under `fixed\`
  (the reference copies, both Emulator Test copies and the daily-use baseline):
  it opens a temp copy in ARC, answers the ARC Free >10-phrases prompt if one
  appears, connects, injects 4095 for 8 s and writes one report with per-project
  logs (about 2 minutes). The 4 original `.EZB` files in the parent folder are
  not touched or opened.

## What one run does

1. Refuses to start if ARC or the emulator is already running.
2. Copies the daily-use project to a fresh `%TEMP%\witch-sil\<stamp>-<id>\`,
   rewrites the five connection slots to `127.0.0.1:23`, and verifies that
   nothing outside `<ConnectionPorts>` changed.
3. Starts the emulator and applies the scenario's optional `emulator` block:
   the firmware profile (default `EZB_v4_OS_With_Comm_2`), the response delay
   in ms (default 0), and whether to start the Video-tab camera server on TCP
   port 24 (default off, clicking the emulator's own Video tab, Listening and
   Start controls). Then switches EZ-B listening on and sets the fake ADC to 0.
4. Starts ARC on the temporary copy, skips the update prompt and waits for the
   project to load.
5. For up to 8 s after loading, clicks OK on ARC's **"Voice recognition was not
   able to start"** box if it appears, and records its text. This is done
   **before connecting** (see "Speech recognition and `Say()`" below).
6. Waits until ARC's main window is enabled, answering messages and not flagged
   as hung; clicks **Connect** on row 0 (up to 3 attempts, `connect_timeout_s`
   each, default 15 s). The speech box is never dismissed after connecting.
7. Lets ARC initialise the board for 1.5 s, records the handshake commands,
   clears the emulator log and starts sampling the connection every 0.5 s.
8. Executes the scenario steps (`wait`, `adc`, `disconnect`, `arc_button`),
   recording the time of each.
9. Reads the emulator log (and the Video-tab log when the camera server was
   started), evaluates the expectations, and finally closes ARC and the
   emulator, deletes the temporary copy and checks for leftover processes.
   Reports are written even when the run fails.

Nothing is injected into ARC or the emulator. They are driven only through
ordinary window messages (button clicks, text fields, and mouse-down/up
messages on the emulator's owner-drawn tab headers), and the evidence is the
command log the emulator writes itself.

## Scenarios

| ID | Name | What it shows | Last results (2026-12-28/29) |
|---|---|---|---|
| SIM-006 | Motion and darkness at the same time | both sensor scripts get ADC 4095; checks motion branch, dark branch (eyes D8/D9), eyes staying on and animation end | **pre-fix (2026-12-28/29):** intermittent, 1 of 5 passed (`20261228-023917-SIM-006`); **O-07** reproduced in `20261228-024405-SIM-006`, `20261228-024619-SIM-006`, `20261229-012751-SIM-006` and the earlier run `20261228-022302` (report not kept). **post-fix (shared `$SayBusy` guard, 2026-12-29):** **pass** in 3 of 3 full runs (`20261229-020131-SIM-006`, `20261229-021610-SIM-006`, `20261229-021809-SIM-006`), D8/D9 on, eyes stay on, animation runs |
| SIM-017 | Watchdog reconnects after a disconnect | sensor loops stop while disconnected, the watchdog reconnects, one copy of each loop runs afterwards | **pass** in `20261228-024048-SIM-017` and post-fix `20261229-020247-SIM-017` |
| SIM-018 | Witch voice (motion-triggered speech audio) | ADC 4095 triggers the motion branch; checks an animation action, the Soundboard v4 voice clips streamed to the emulator, that audio stops 30-45 s after release, and connection at the end | **pass** in 8 of 9 kept runs (`20261228-225946`, `20261228-230204`, `20261228-230349`, `20261229-004043`, `20261229-004211`, `20261229-004340`, `20261229-013029`, `20261229-020417`); **fail** in `20261228-225118`: extra Soundboard clips were still streaming +27 to +60 s after the inject (see "SIM-018: witch voice and extra clips" below). D8/D9 switched on in every post-fix dark-inject run (SIM-006 x3, SIM-018, SIM-019, SIM-020, SIM-022, SIM-023); post-fix SIM-018 is `20261229-020417-SIM-018` |
| SIM-019 | Emulator response latency (200 ms) | emulator "Delay between responses (ms)" set to 200; ADC 4095 for 20 s then 0; checks motion branch starts an animation action, animation stops, connection up | **pass** in `20261229-001823-SIM-019` and the live rerun `20261229-013200-SIM-019`; connect took 1.1-1.2 s vs 0.2-0.3 s without delay; two auto-position actions played ~15 s apart |
| SIM-020 | Camera server running (camera binding and snapshot) | emulator Video-tab camera server on TCP port 24; ADC 4095 for 20 s then 0; checks animation action, Camera skill TCP connection (Video log), snapshot JPEG in `fixed\CameraSnapshots`, connection up | **known-limitation O-01** in `20261229-002006-SIM-020` and live rerun `20261229-013325-SIM-020`: ARC camera connected to port 24 (`camera-log.txt`), motion/animation ran, **no snapshot JPEG appeared** in `fixed\CameraSnapshots` (30 s window) |
| SIM-021 | Demo Modus runs for 60 s and ends in STAND | clicks the **Start** button of the `Demo Modus` form in ARC; checks an animation action, >= 3 actions, STAND (D6 = 20) ~60 s later, quiet afterwards, connection up | **pass** in `20261229-002338-SIM-021` and live rerun `20261229-013457-SIM-021`: actions at demo +2.1 / +17.1 / +32.1 / +47.2 s, STAND at +60.1 s. The earlier run `20261229-002148-SIM-021` **failed** only on a check for `Set Volume` that the emulator never logs; that unobservable check was removed and both reports are kept |
| SIM-022 | Motion cooldown and repeated trigger during animation | trigger (3 s), repeated 4095 for 4 s during the animation, then a second trigger after the cooldown; checks no extra action in between, second animation starts and stops, connection up | **pass** in `20261229-002617-SIM-022` and live rerun `20261229-013730-SIM-022`: actions at inject1 +4.8 / +19.8 s, repeated trigger ignored, second trigger at +57 s -> actions at +61.5 / +76.6 s, stopped and connected |
| SIM-023 | Light script Sleep(100000) and light-to-dark transition | shared ADC 150 (light branch: eyes off, Sleep 100000) for 85 s, then 4095 (dark branch: eyes on); checks eyes off, no eye commands for 76 s, eyes on around +100 s, connection up | **pass** in `20261229-003129-SIM-023` and live rerun `20261229-014001-SIM-023`: D8/D9 Off at +1.8 s after the 150 inject and On at +102.8 s, i.e. after the 100 s sleep. The earlier run `20261229-002851-SIM-023` **failed** only because the new `requires_anywhere` rule had a runner `NameError` (fixed); both reports are kept |

**Live rerun before the O-07 fix (2026-12-29 01:27-01:46):** the complete
runner (`py -B simulation\runner.py`, all 8 scenarios) exited 0 and
produced the same outcomes: SIM-017, SIM-018, SIM-019, SIM-021, SIM-022,
SIM-023 passed; SIM-006 was known-limitation O-07 (`20261229-012751-SIM-006`);
SIM-020 was known-limitation O-01 (`20261229-013325-SIM-020`). Both
compatibility probes were then rerun and reproduced the earlier outcomes
(`20261229-014001-FIRMWARE-profiles`, `20261229-014352-PROJECT-variants`).

**Post-fix verification (2026-12-29 02:01-02:18):** after adding the shared
`$SayBusy` guard to `Bewegungs-Sensor` and `Licht-Sensor` in the daily-use
project, the complete runner exited 0: SIM-006, SIM-017, SIM-018, SIM-019,
SIM-021, SIM-022 and SIM-023 **passed**; SIM-020 remained known-limitation
O-01. Two extra SIM-006 runs (`20261229-021610-SIM-006`,
`20261229-021809-SIM-006`) also passed, so SIM-006 is 3 of 3 post-fix with
D8/D9 on, eyes staying on and the animation running. Reports from the post-fix
full suite are `20261229-020131-SIM-006`, `20261229-020247-SIM-017`,
`20261229-020417-SIM-018`, `20261229-020552-SIM-019`,
`20261229-020722-SIM-020`, `20261229-020856-SIM-021`,
`20261229-021131-SIM-022`, `20261229-021404-SIM-023`, plus the two extra
SIM-006 runs; both probes were rerun on the fixed project afterwards.

A scenario is a YAML file in `scenarios\`:

```yaml
steps:
  - {wait: 5}
  - {adc: dark_and_motion, label: inject}   # set the emulator's fake ADC value
  - {wait: 20}
  - {adc: idle, label: release}
  - {wait: 70}
expect:
  - name: dark branch switches the eyes on
    after: inject          # counted from the step with this label
    within: 12             # ... inside this many seconds
    all_of: ["Set Digital Port D8 On", "Set Digital Port D9 On"]
    known_limitation: O-01 # optional: a failure here is reported as that open issue
  - name: eyes stay on while it is dark
    after: inject
    within: 90
    requires: ["Set Digital Port D8 On", "Set Digital Port D9 On"]
    none_of: ["Set Digital Port D8 Off", "Set Digital Port D9 Off"]
```

Scenario-level keys:

```yaml
emulator:
  firmware: EZB_v4_OS_With_Comm_2   # default; any profile from the emulator list
  response_delay_ms: 200            # default 0
  camera_server: true               # default false; starts TCP port 24 on Video tab
connect_timeout_s: 20               # default 15 (per connect attempt)
```

Steps: `{wait: N}`, `{adc: <name>, label: ...}`, `{do: disconnect, label: ...}`,
and `{do: arc_button, script: "Demo Modus", button: "Start", label: ...}` (clicks
a button inside an ARC skill pane by title, the same way a user would).

Expectation rules, each matched against the start of a command in the log
(`emulator-log.txt` by default, or the emulator's Video-tab log when
`source: video` is set):

| Rule | Passes when |
|---|---|
| `all_of` | every listed command appears in the window |
| `any_of` | at least one listed command appears |
| `none_of` | none of the listed commands appears |
| `max_rate: {of, per_second}` | the command occurs no more often than the limit |
| `min_count: {of, count}` | the command occurs at least `count` times |
| `at_end: connection_established` | ARC is connected when the run ends |
| `at_end_of_window: connection_closed` | ARC is not connected at the end of the window |
| `files_appeared: {dir, pattern, min_count}` | at least `min_count` matching files in `dir` have a modification time inside the window |

Optional keys:

- `source: video` reads the emulator's Video-tab log (used by SIM-020) instead
  of the EZ-B log.
- `from: N` moves the window start N seconds after the label.
- `until_event: "TCP Connection from"` ends the window at that command if it
  comes first.
- `requires: [...]`: the check is only evaluated when all listed commands
  appear in the window; otherwise its status is `inconclusive`
  ("not exercised"). It prevents a `none_of` check from passing just because
  the event it guards never happened.
- `requires_anywhere: [...]`: like `requires`, but looks at the whole run. Used
  for follow-up checks (e.g. SIM-023's "eyes on after the 100 s sleep") that
  only mean something if an earlier event happened.
- `files_appeared.dir` is relative to `scenarios\`.
- `known_limitation: O-01` (used on the snapshot check; O-07 was removed from
  SIM-006 after the 2026-12-29 `$SayBusy` fix): if the check fails, its status is
  `known-limitation` instead of `fail` and the scenario status is
  `known-limitation`; the report records the issue ID and
  `limitation_reproduced: true`. If the check passes, the limitation was not
  reproduced. Any other failing check still fails the scenario, and
  `--strict` treats a reproduced limitation as a failure.

## Reading a report

Each run writes `reports\<date-time>-<id>\` (the timestamp is when the report was
written):

- `report.json`: scenario, ARC and emulator versions and SHA-256, source and
  temporary project details/hashes, load time, any message boxes ARC showed
  (`arc_message_boxes_at_load`, `_after_connect`, `_at_end`), the texts of the
  boxes dismissed before connecting (`arc_dialogs_dismissed`) and
  `speech_recognition_available` (`false` when the speech error box had to be
  dismissed; `true` only means no such box appeared), `arc_ready_before_connect`,
  `connect_attempts`, `connect_s` (time from the first Connect click to the
  connection), `arc_ready_at_end`, the emulator options actually applied
  (`emulator_settings`: firmware, available firmware list, response delay,
  camera server), the handshake commands (`connect`), the steps with times,
  `connection_always_up` (every 0.5 s sample during the steps),
  `arc_message_boxes_at_end`, every check with its status (`pass`, `fail`,
  `inconclusive`, `known-limitation` or `error`), `known_limitations`, and
  `shutdown` (how ARC and the emulator were closed and which dialogs were
  answered), `temporary_project_removed` and `leftover_processes`.
- `emulator-log.txt`: the unedited EZ-B log of the scenario.
- `camera-log.txt` (only when `camera_server: true`): the unedited Video-tab
  log, including camera server startup and camera TCP connections.

Scenario status is `fail` if any check failed (or errored), otherwise
`known-limitation` if a documented limitation was reproduced, otherwise
`inconclusive` if a check was not exercised, otherwise `pass`.

## Fake ADC values

The emulator's **Fake Data → ADC** field is in raw units and applies to every
channel. ARC scales it down for `getADC()`:

| Field value | Branch taken by the project's sensor scripts |
|---|---|
| 0 | idle |
| 150 or 1023 | the `>1` branch only |
| 4095 | the `>140` branch (motion / dark) |

## Speech recognition and `Say()` (state on 2026-12-29)

- The project's `Speech Recognition` skill asks for `de-DE`. On this machine
  ARC logs "Speech Recognition Culture: de-DE", "Loaded speech recognition
  successfully", then "Set Dictionary Error loading phrases (Custom): The
  language for the grammar does not match the language of the speech
  recognizer", and shows a modal box: "Voice recognition was not able to start.
  System.Exception: There is either no listening device or the your operating
  system is not supported". The harness records `speech_recognition_available:
  false` when it had to dismiss it.
- A read-only probe on 2026-12-29 found two installed recognizers (`en-US`
  `MS-1033-80-DESK` and `de-DE` `MS-1031-80-DESK`), a present Microphone Array
  and Speakers, and a .NET `SpeechRecognitionEngine` for `de-DE` that could
  call `SetInputToDefaultAudioDevice()` successfully. ARC 2026.11.25.00 still
  logs the mismatch and shows the error box, so the blocker is inside ARC's
  speech setup/OS configuration rather than a missing German recognizer. No
  Windows audio or speech setting was changed.
- With that box **open**, ARC's main window is disabled; the motion branch
  stalls (no servo/PWM/audio commands).
- Clicking the box's OK **after** ARC is connected left the window
  unresponsive about 6 s later (`IsHungAppWindow`), with no scripts, no
  Disconnect and only a forced termination on close.
- Clicking OK **before** connecting and waiting for the window to answer
  messages left ARC responsive: scripts run, Disconnect works and ARC closes
  with the normal "Exit ARC?" / "Save current project?" dialogs. The runner
  therefore always dismisses this box before Connect and records it.
- `Say()` speaks on the PC; it sends no audio to the emulator (only the Auto
  Position actions stream audio). When two scripts call `Say()` at almost the
  same moment, the earlier call can stall and its script never continues; the
  later call finishes. In SIM-006 this leaves the light script stopped at
  `Say("Das Licht ist aus")`: D8/D9 are never switched on, while the motion
  branch runs. In diagnostic copies with marker commands the same happened the
  other way round when the motion script's `Say("Bewegung erkannt")` started
  first, and removing one `Say()` let both branches finish. Whether it happens
  depends on timing: before the fix, of 5 SIM-006 harness runs on the original
  project, 1 passed and 4 failed the dark-branch check (D8/D9 never switched on;
  three kept `known-limitation` reports are marked O-07, and the earliest
  failure's report was not kept). In the first 8 kept SIM-018 runs (same 4095
  inject, pre-fix) D8/D9 stayed off in 6 and came on in 2; after the fix they
  switched on in `20261229-020417-SIM-018` and in every post-fix dark run.
  This is recorded as **O-07** in `docs\TESTING-AND-VALIDATION.md`.
  **Fix (2026-12-29):** both sensor scripts in `Hexe - Daily Use.EZB` now share
  `$SayBusy` and wait in a short loop before `Say()` (`$SayBusy = 1` before,
  `$SayBusy = 0` after), so their `Say()` calls cannot overlap; 3 of 3 full
  post-fix SIM-006 runs passed with D8/D9 on. The ARC-side bug itself is not
  fixed, other project copies keep their old scripts, and hardware is still
  unconfirmed.

## SIM-018: witch voice and extra clips (open observation)

What the SIL run can and cannot show about the witch's voice:

- `Say("Bewegung erkannt")` runs in ARC on the PC and, like every `Say()`, sends
  nothing to the emulator log. The harness does not capture the PC's speaker
  output, so it cannot confirm that this line was audible or even spoken.
- The Animation loop's Auto Position actions call
  `ControlCommand("Soundboard v4", "Track_N")`. Each voice clip shows up in the
  emulator log as `Audio Init/Stop`, `Reading 20.000 bytes`, `Audio Play`,
  about 50-60 per second of `Audio Load` / `Reading 256 bytes` /
  `Audio Stream Cmd` (256-byte chunks), then another `Audio Init/Stop`. The
  streamed size matches the project's Soundboard v4 files (for example
  Esmeralda 61,440 bytes, Nein 18,346, Ja 14,592, Hallo 15,744, Lachen_2
  13,056, Lachen_1 100,608) plus a 1,024-byte lead-in. This is command traffic
  to the emulator; the EZ-B Emulator does not play or record the audio.
- In all 9 kept runs the motion branch started an animation action, the
  Soundboard voice clips were streamed, and the connection was up at the end.
  Each of the eight clean runs streamed two clips about 15 s apart; which clips
  they were differed per run because the action is random (first clip:
  Esmeralda, Nein, Eine Hexe, Lachen in the first four runs).

**Open observation (run `20261228-225118-SIM-018`, fail):** the first action
was Esmeralda at +5.6 s after the inject. A second stream started at +20.2 s,
was cut after 27 chunks (6,912 bytes) at +20.66 s, and Esmeralda streamed in
full at +21.4 s. After that six more clips streamed with no servo or eye
commands at all: Nein (+27.2 s), Ja (+29.2 s), Hallo (+34.0 s), Lachen_2 twice
(+47.6 s, +50.2 s) and a last clip at +53.2 s that was still streaming (414
chunks, about 106 kB) when the run ended at +60.4 s. The fake ADC had been 0
since +20.0 s, and D8/D9 never switched on (the O-07 pattern). The three later
runs of that day streamed exactly two clips each and had stopped by +21.2 s.
The emulator log shows only the audio commands, not what requested them, so the
cause of the extra clips is not determined. ARC's log for the failed run also
shows `Speaking watchdog: forced drain after 60000ms (missing OnSpeakingCompleted)`
at +60 s; the passing run `20261228-225946` had no D8/D9 either, and the five
additional SIM-018 runs on 2026-12-29 (`20261229-004043`, `-004211`, `-004340`,
`-013029`, `-020417`) all passed with two clips each while ARC's `Usage.txt`
showed the same Speaking-watchdog line at +60 s in the first three. So that
line alone does not explain the extra clips either. The anomaly has now
appeared in 1 of 9 kept SIM-018 runs (0 of 5 additional runs on 2026-12-29);
the "audio playback has stopped afterwards" check stays in the scenario. All 9
reports are kept.

## New emulator coverage (2026-12-29)

### SIM-019: emulator response latency (200 ms)

`20261229-001823-SIM-019` **passed**. The scenario set the emulator's
"Delay between responses (ms)" option to 200 ms (verified by reading the box
back; recorded as `emulator_settings.response_delay_ms: 200`). Connection took
1.1 s (0.2-0.3 s in the no-delay runs); after the 4095 inject the motion branch
started two Auto Position actions (audio plays at +7.9 s and +23.0 s after log
start), animation stopped after release and the connection stayed up. This is
a fixed per-response delay only: it does not model real Wi-Fi latency, packet
loss or bandwidth, and it does not test the robot's Wi-Fi.

### SIM-020: camera server running (camera binding and snapshot)

`20261229-002006-SIM-020` is **known-limitation O-01**. The emulator's Video
tab was switched on its own (selected the `Video` tab, ticked its `Listening`
box, clicked `Start`), and TCP port 24 was listening before ARC connected.
After the 4095 inject the motion branch ran, the Camera skill's `CameraStart`
produced a connection in the Video-tab log:

```
00:19:04.696 - TCP Connection from: <PC LAN IP>
```

(the redacted address is this PC's LAN address as the emulator sees the client.)
The camera server also logs `Object reference not set to an instance of an
object.` right after starting, before ARC connects. The motion script called
`CameraSnapshot`, but **no JPEG appeared in `fixed\CameraSnapshots`** during
the 30 s window; the folder was still empty after the run. So the emulator
camera server proves the camera TCP binding path, not a snapshot file or image
content (O-01, H-06). The report keeps `camera-log.txt`.

### SIM-021: Demo Modus

The runner clicked the real `Start` button inside ARC's `Demo Modus` script
pane (`arc_button` step; no fake sensor input, ADC stayed 0). In the passing
run `20261229-002338-SIM-021`, Audio Play events (one per Auto Position
action) occurred at demo +2.1, +17.1, +32.1 and +47.2 s, `Set Servo Position D6
= 20` (STAND) at +60.1 s, no animation commands after that, and the connection
stayed up. The first run `20261229-002148-SIM-021` recorded **fail** only for
the expectation `demo sets the volume` (`Set Volume` never appears in the
emulator log; `SetVolume(100)` is an ARC-side/PC audio command the emulator
does not log). That check was removed from the scenario with the reason
recorded in its description; the other five checks passed in that run as well.
Both reports are kept.

### SIM-022: motion cooldown and repeated trigger during animation

`20261229-002617-SIM-022` **passed**. Timeline relative to the first 4095
inject (inject1): first animation actions at +4.8 s and +19.8 s; the second
4095 pulse (inject_during) at +7 to +11 s fell entirely inside the motion
script's busy animation/cooldown and started nothing; no action started
between +32 and +56 s; the second 4095 trigger at +57 s (after the 30 s
cooldown) started a new animation at +61.5 s and +76.6 s; those stopped, and
the connection stayed up. The shared ADC also reaches the light script but its
reaction is not checked in this scenario.

### SIM-023: light script Sleep(100000) and light-to-dark transition

`20261229-003129-SIM-023` **passed**. ADC 150 was set at `light`: the light
script switched D8/D9 Off at +1.8 s, then issued no eye commands for the 76 s
checked window. ADC 4095 was set 85 s after `light`; the light script woke
from its 100 s sleep and switched D8/D9 On at +102.8 s (the motion branch also
started at the 4095 inject, but its `Say()` was already finished). The first
run `20261229-002851-SIM-023` recorded **fail** only because the new
`requires_anywhere` check raised `NameError: name 't' is not defined` in the
runner (the two checks it affected errored; the eyes-off check passed and the
same D8/D9 timing is visible in its log). The runner bug was fixed and the
scenario rerun; both reports are kept.

### Firmware profiles (`firmware_probe.py`)

`20261229-003516-FIRMWARE-profiles` is a compatibility probe, not a scenario
with pass/fail checks. All eight profiles offered by the emulator were tried
with a fresh ARC on a temporary daily-use copy; when ARC connected, the log was
cleared and the shared ADC was held at 0 for 1 s, 4095 for 8 s, then 0 for 1 s.

| Firmware profile | Connected | Observed behaviour |
|---|---|---|
| `EZB_v3_BootLoader` | no (3.0 s) | only `Ping` on the wire; ARC showed the "EZB v3 has the default bootloader ... upgrade" dialog |
| `EZB_v4_OS_With_Comm_1` | yes (0.2 s) | full v4 handshake; motion/light responses, servo/PWM commands and Soundboard audio stream (971 events in 10 s), no ARC message boxes |
| `EZB_v4_OS_With_Comm_2` (default) | yes (0.2 s) | full v4 handshake; motion/light responses, servo/PWM and audio stream (547 events in 10 s), no message boxes |
| `Client_Already_Connected` | no (3.0 s) | only `Ping`; ARC showed "A client is already connected to this EZB ..." dialog |
| `EZB_v4_OS_IoTiny` | yes (0.2 s) | full v4 handshake; motion/light responses, servo/PWM and audio stream (967 events in 10 s; reads `Reading 5.000 bytes`), no message boxes |
| `EZB_v3_OS` | yes (0.1 s) | ARC connected as a non-v4 device: D8/D9 On and servo D6 commands appeared, but **no Soundboard v4 audio commands**; ARC showed "Error playing audio. Capability 'Can stream Audio v4 codec' is not supported on this EZB device." (35 events) |
| `CapabilityController` | yes (0.1 s) | same v3-style limit: D8/D9 On and servo commands, no v4 audio stream, same "Can stream Audio v4 codec" error box (33 events) |
| `Unknown` | no (3.0 s) | only `Ping`; ARC showed "This device is not an EZB ..." dialog |

So only the three v4 firmware profiles (`..._Comm_1`, `..._Comm_2`,
`..._IoTiny`) accepted the project's full v4 command set including Soundboard
audio in this probe. The v3-style profiles connect but cannot stream the v4
Soundboard clips; the probe reports are in the folder above (`report.json` and
one `emulator-<profile>.txt` each; the post-fix rerun
`20261229-021830-FIRMWARE-profiles` reproduced the same outcomes). Only
`EZB_v4_OS_With_Comm_2` was used for all SIL scenarios; the other profiles
were not tested with the scenarios.

### Project variants (`project_probe.py`)

`20261229-010524-PROJECT-variants` probed every `.EZB` under `fixed\` except
backups and the untouched parent-folder originals, each on a temp copy with
only the connection slots rewritten. The 12-phrase reference copies trigger
ARC Free's >10-phrases prompt during load; the harness now answers its two
windows ("ARC Subscription" → "Do not upgrade, continue using ARC with limited
functionality", then "Only the first 10 phrases will be recognized" → OK) and
records them as `arc_load_prompts`. The first probe run
`20261229-004657-PROJECT-variants` failed to load the three 12-phrase projects
before that handler existed (two 10-phrase projects loaded and connected); its
report is kept. The rerun:

| Project | Connected | Probe (ADC 0 → 4095 for 8 s → 0) |
|---|---|---|
| `fixed\Hexe mit Bewegungsmelder ohne Kamera.EZB` (15 forms, 12 phrases, speech paused) | yes (0.2 s) | only ADC meter reads (32 events); its `ConnectionEstablished` starts only Servo Blocker, not the sensor scripts, so 4095 triggered no branch |
| `fixed\Hexe mit Bewegungsmelder und Kamera.EZB` (18 forms, 12 phrases, speech paused) | yes (0.2 s) | same: 32 meter-only events, no motion/light reaction (sensors not auto-started) |
| `daily-use\Hexe - Emulator Test.EZB` (18 forms, 10 phrases, speech listening) | yes (0.1 s) | speech error box dismissed; 23 events: the motion branch entered and paused the Bewegung ADC2 meter after 4095 (no `Ani-Kontrolle`/animation call exists in this older variant's motion script), no D8/D9 On within the 8 s probe |
| `emulator-test\Hexe - Emulator Test.EZB` (18 forms, 12 phrases, speech paused, superseded copy) | yes (0.2 s) | same as the reference copies: 33 meter-only events, no reaction (sensors not auto-started) |
| `daily-use\Hexe - Daily Use.EZB` baseline (20 forms, 10 phrases, speech listening) | yes (0.3 s) | speech error box dismissed; 227 events: D8/D9 On, servo D6 steps and one Soundboard v4 clip streamed, matching the SIL scenarios |

So all five fixed variants load and connect in ARC 2026.11.25.00 against the
emulator (with the >10-phrases prompt answered on the 12-phrase copies), but
only `daily-use\Hexe - Daily Use.EZB` and the older `daily-use\Hexe - Emulator
Test.EZB` auto-start the sensor loops; the two reference copies and the
superseded `emulator-test\` copy do not, so injecting 4095 does nothing there.
The report folder has `report.json` and one `emulator-<label>.txt` per project;
the post-fix rerun `20261229-022248-PROJECT-variants` connected all 5 again and
the fixed daily-use baseline showed D8/D9 On plus Soundboard audio (815
events; the older unguarded daily-use Emulator Test copy switched D8/D9 on in
this run but still lacks the `$SayBusy` guard). Older ARC versions were not
tested (only 2026.11.25.00 is installed).

## Limits

- Emulator-tier results only; no servos, sensors, or Wi-Fi are tested. The
  emulator log shows the Soundboard audio commands (SIM-018), but the emulator
  does not play sound and the harness records no PC audio, so nothing here
  says what the witch's voice sounds like or whether `Say()` was audible.
- One fake ADC value applies to **all** channels, so ADC0 and ADC2 cannot be
  triggered separately: any value above 140 always reaches both `>140`
  branches.
- With `camera_server: false` no emulator camera server runs, so camera
  commands get no response. With `camera_server: true` (SIM-020) ARC connects
  to TCP port 24, but the emulator's camera still produced no snapshot JPEG in
  `fixed\CameraSnapshots` in that run; image content cannot be judged.
- A disconnect means the Connection skill's **Disconnect** button. A Wi-Fi drop
  or a power loss is not covered. SIM-019's 200 ms delay is a fixed per-response
  emulator delay, not a Wi-Fi or network emulation.
- The Auto Position action is chosen at random by the project's animation
  script, so the exact servo commands differ from run to run.
- ARC 2026.11.25.00 and the emulator shipped in the same installation only;
  older ARC versions were not tested. Firmware profiles other than
  `EZB_v4_OS_With_Comm_2` were only probed with `firmware_probe.py`, not used
  for the longer scenarios. The other project variants were probed for
  load/connect/one ADC inject only (`project_probe.py`), not run through the
  scenarios; the parent-folder original 2024 `.EZB` files were not opened.
- Speech recognition could not start on this machine even though the `de-DE`
  recognizer and a microphone array are present; its dialog workaround is
  described above. Nothing in the harness tests voice commands, and no Windows
  audio/speech setting was changed.
- `Say()` output on the PC is never captured, and the emulator plays no sound;
  "voice" evidence is the Soundboard command stream only.
