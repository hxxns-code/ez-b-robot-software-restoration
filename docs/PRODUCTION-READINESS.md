# Production Readiness Audit

**Audit date:** 2026-12-29

## Verdict

| Scope | Status |
|---|---|
| Software / handover package and emulator-verified daily-use project | **READY for controlled use** (local emulator, bench setup, handover) |
| Unattended physical production deployment | **NOT YET READY** — blocked by untested hardware, ARC speech recognition, camera snapshot save and hard-disconnect behaviour |

The software is self-consistent, tested and backed up. **No physical robot was
available during this work**, so a production sign-off for the physical prop
cannot be given from emulator evidence alone.

**Mandatory before any physical power-up:** follow `ON-SITE-SAFETY.md` (hazard
review for D6/Auto Position frames, D0-D3/D23 outputs, thermal stop rules,
supervision, current-limited supply/fuses, emergency power cut and PC security).
Software cannot guarantee zero hazards or zero heat; hardware protection and
supervised stop rules are required.

---

## 1. What passes now

| Area | Evidence | Status |
|---|---|---|
| Daily-use project loads/connects | ARC 2026.11.25.00 + EZ-B Emulator, 20 forms, 10 phrases | PASS (emulator) |
| O-07 overlapping `Say()` stall | Shared `$SayBusy` guard in `Bewegungs-Sensor` and `Licht-Sensor`; post-fix SIM-006 3/3 full runs passed with D8/D9 On at +0.9–1.0 s, eyes staying on, animation running (`20261229-020131`, `-021610`, `-021809`) | PASS (emulator; hardware unconfirmed) |
| Full SIL suite | SIM-006, SIM-017, SIM-018, SIM-019, SIM-021, SIM-022, SIM-023 pass; SIM-020 is known-limitation O-01 (camera snapshot) | PASS except O-01 |
| Offline test suite | 99 / 99 checks passed (structural 41, security 23, sensors 20, connection 15) | PASS |
| Original `.EZB` files | 4 of 4 hashes unchanged | PASS |
| Restore points | 8 timestamped backups parse; pre-O-07 copy is byte-identical to the previous daily project | PASS (structural restore; not re-run in ARC) |
| Firmware compatibility probe | 3 `EZB_v4_OS_*` profiles full commands/audio; 2 v3-style connect without v4 audio codec; 3 do not connect | documented |
| Project variant probe | All 5 fixed variants load/connect; only daily-use copies auto-start sensors | documented |
| Public-repo hygiene | Excludes `.EZB`, raw logs/reports, `.lnk`, `.pdf`, `.exe`; PII grep clean | PASS |

## 2. Production blockers (must be closed on / with the real hardware)

### B1. Physical commissioning not started (critical)

No servo moved, no real ADC was measured, no camera photon was captured, no
speaker played. Required: power-under-load, D6 servo 1/20/90 endpoints and
mechanics, D8/D9 and D0–D3/D23 outputs/wiring, ADC0/ADC2 calibration and
hysteresis, camera snapshot bytes, soundboard/speaker audio, 30-minute soak.

### B2. ARC speech recognition does not start on this PC (critical for voice use)

Windows exposes `en-US` and `de-DE` speech recognizers, a microphone
array/speakers are present, microphone privacy is Allow, and a .NET `de-DE`
engine can open the default audio input. However the active Windows UI
culture/system locale is `en-US`, and ARC 2026.11.25.00 logs a grammar /
speech-recognizer language mismatch and shows "Voice recognition was not able
to start". The SIL harness dismisses that box before connecting; the 10 spoken
phrases were never exercised. **Do not rely on voice control in production
until ARC's speech setup is fixed and all phrases are verified with live
speech.** No Windows/ARC setting was changed by this audit.

### B3. Camera snapshot JPEG save unproven (critical for photo evidence)

SIM-020 started the emulator Video-tab camera server on port 24. ARC's Camera
skill opened a TCP connection, motion/animation ran, but **no `.jpg` appeared
in the snapshot folder**. The emulator camera is not byte-accurate; the real
EZB camera and snapshot save must be verified on the robot (O-01 / H-06).

### B4. Hard disconnect / Wi-Fi drop not verified

The watchdog was verified only with the Connection skill's **Disconnect**
button (reconnect at 5.87 s; one loop copy each). ARC 2026.11.25.00 does not
promptly detect a hard disconnect / power loss (observed >2 min), so unattended
recovery after a real Wi-Fi drop is unproven. Test a real power/Wi-Fi loss
before relying on unattended operation.

### B5. One unexplained SIM-018 extra-audio run

In 1 of 9 kept SIM-018 runs (pre-O-07-fix) six extra sound-only Soundboard
clips streamed from +27 s until shutdown; the audio-stop check failed. It did
not recur in 5 later runs and the cause is not determined. Monitor on hardware;
not a confirmed defect, but a production risk to watch.

### B6. Other copies and older ARC versions

The O-07 `$SayBusy` guard is only in the daily-use project. The older
`daily-use\Hexe - Emulator Test.EZB`, the reference copies and the superseded
`emulator-test\` copy retain their old scripts and could still hit the ARC
`Say()` overlap. Only ARC 2026.11.25.00 and the bundled emulator were tested;
the parent-folder 2024 originals were not opened.

## 3. Required steps before physical production sign-off

**Pre-flight status (2026-12-29):** a 20 s UDP-4242 discovery attempt saw no
EZ-B broadcast; no robot address file was created; TCP to the documented AP
fallback `192.168.1.1:23` failed. The robot IP is still unknown, slot 0 remains
the placeholder, and physical commissioning is **0 of 12 areas**.

1. **Network:** find the robot IP (`Find robot IP.cmd` or router), set slot 0
   in the daily-use project to `<robot-IP>:23`, confirm `5 EZBs, 1 connected`.
2. **Power first:** measure supply voltage at the EZ-B while D6 moves; fix any
   sag/brown-out before trusting software behaviour.
3. **Run the full commissioning checklist** in order: D6 1/20/90 servo
   endpoints and mechanics; D8/D9 and D0–D3/D23 outputs with safe drivers;
   ADC0/ADC2 calibration and hysteresis; camera live video + snapshot `.jpg`;
   soundboard/PC audio; German speech recognition with a real microphone;
   Disconnect and real Wi-Fi/power-loss watchdog; 30-minute soak.
4. **O-07 on hardware:** trigger motion and darkness together and confirm
   D8/D9 stay on and both branches complete. Keep the `$SayBusy` guard.
5. **Re-run the offline suite** (expect 99/99) and verify checksums after any
   final edits.
6. Only then mark the physical production checklist as signed off.

## 4. Safe use today

- Use the daily-use project for the real robot only after setting its IP and
  completing commissioning.
- Use the emulator + `simulation/runner.py` for repeatable software checks:
  SIM-020 is expected known-limitation O-01; all other scenarios pass on the
  fixed project.
- Do not use the reference/test copies as the production project; they do not
  have the O-07 guard and do not auto-start the sensor loops.
