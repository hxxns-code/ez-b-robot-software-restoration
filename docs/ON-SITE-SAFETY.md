# On-Site Safety & Security Protocol - Hexe (Witch)

**Purpose:** protect people, the robot and the PC while the physical robot is
first powered, commissioned and handed over. Read this with
`PRODUCTION-READINESS.md` and `portfolio-evidence\PHYSICAL_COMMISSIONING.md`
before connecting anything.

> **No software can guarantee zero hazards.** Software can reduce risk (bounded
> motion, safe defaults, checksums, one-loop watchdog recovery, the O-07 speech
> guard), but heat, stall, over-current, mechanical pinch and electrical faults
> are physical failure modes. Hardware protection, supervision and the stop
> rules below are mandatory. If anything is uncertain, **cut power first**.

---

## 1. Non-negotiable rules

1. **Never leave the robot unattended while powered or moving.** Two people for
   the first power-up, servo range and emergency-stop tests.
2. **Know the power cut before you energise.** It must be reachable in under
   2 seconds without reaching into the mechanism. Brief the second person.
3. **Fire-resistant, clear bench.** No paper, cloth, flammable liquids or loose
   wiring near the mechanism. Keep hands, hair and loose clothing clear.
4. **Current-limited supply / correct fuse first.** Use a fused battery pack or
   a current-limited bench supply for first power-up and servo tests. Record
   voltage and current. Do not connect mains-operated loads until a competent
   person has verified fuses, relay/SSR rating, earth and enclosure (2.11).
5. **First tests are short.** Start with seconds, not minutes. After every
   test, cut power if needed, inspect and measure servo/driver/wire
   temperature and supply voltage before continuing.
6. **Stop immediately** on: buzzing/straining servo, grinding, smoke, burning
   smell, unusually hot servo/driver/wire/connector, supply sag or board reset,
   unexpected motion, PC/ARC hang, or anything you cannot explain.
7. **Use only the verified daily-use copy** (`fixed\daily-use\Hexe - Daily
   Use.EZB`, SHA-256 `E3EF35CE0D45EAC844024F9E4F4913591752355038AC8C10FCC994F492C15C84`).
   Never run the parent-folder 2024 originals, reference copies, test copies or
   any executable from the project folder. Run the offline suite and checksum
   check before going on site.

---

## 2. Software hazard review (what the software does / does not control)

| Source | Finding | On-site control |
|---|---|---|
| **Mouth servo D6** | `Servo Blocker` sets `SetServoMin(D6,1)` / `SetServoMax(D6,20)`, but Auto Position frames include `Pause = 90` and all actions use it (O-04). It is unverified whether ARC clamps Auto Position commands to the blocker limits; if 90 reaches the servo it could stall or over-travel and heat. | Do the D6 range test first with the linkage clear/current-limited supply and immediate power cut. Stop on buzz/stall/over-travel. Do **not** run `Demo Modus` or animation actions until D6 endpoints and clamping are verified and frames/limits are aligned to the measured safe range. |
| **Outputs D0-D3 / D23** | Auto Position frame scripts drive `PWM(D0..D3,100)`, pulse D0/D1 and end with all outputs Off; `PWM(D23,0)` appears in frame scripts. If a run is interrupted by a disconnect or stopped mid-action, the EZ-B output state is not guaranteed to be reset on reconnect. Wiring/loads are unlabelled (P-03). | Assume outputs may be energised after any interruption. Before/after every test verify D0-D3/D23 are Off (or power-cycle). Use fuses/safe drivers; never drive mains or high-current loads directly from EZ-B pins. Test one output at a time with a meter/appropriate load. |
| **Motion / Animation / Demo Modus** | Bounded sleeps: motion cooldown ~50 s cycle, `Ani-Kontrolle` waits 16 s then stops the loop, `Demo Modus` totals 60 s and ends in STAND. Repeated triggers or a stuck action could still overheat a stalled servo. | First runs: seconds only, no Demo Modus. Confirm one motion trigger, bounded animation stop, and cooldown before any longer run. Measure temperature/current after each step; keep the area clear for unexpectedly triggered actions. |
| **O-07 `Say()` overlap** | Fixed in the daily-use scripts with shared `$SayBusy` speech guard; 3/3 post-fix SIM-006 runs pass. | Keep the guard; verify motion + darkness together on hardware (D8/D9 stay on, both branches finish) before trusting sensor combinations. |
| **Light sensor / eyes D8-D9** | `Licht-Sensor` toggles D8/D9 then sleeps 100 s; low-power LED outputs normally, but wiring/fusing is unverified. | Verify D8/D9 operate only the eye LEDs; inspect wiring; never connect a high-current load to these pins. |
| **Loops / CPU / reconnect** | Offline tests verify idle sleep (no busy-loop) and one loop copy after reconnect; SIL verifies Disconnect -> watchdog reconnect in ~6 s. ARC hard disconnect detection is slow (>2 min), and a watchdog cannot stop a stalled servo by itself. | Keep robot in sight; test a real Wi-Fi drop / power cut with immediate manual power cutoff capability. Do not rely on the watchdog for safety. |
| **Speech recognition** | Currently does not start in ARC on this PC (language/recognizer mismatch). If it is enabled later, spoken phrases trigger Auto Position actions (including `Aufschrei`) and eye changes. | Do not enable/use voice commands until ARC speech is fixed; when testing live German speech, have the mechanism clear and keep the power cut ready. |
| **Camera / snapshot** | Camera is input-only; no actuation. Snapshot JPEG save is unproven in the emulator (O-01). | Verify live video and `.jpg` only after mechanical tests pass; no safety reliance on camera. |

---

## 3. Mandatory on-site sequence

### Before first power-up

- [ ] Verify `fixed\CHECKSUMS.sha256` (`ST-MANIFEST`) and offline suite; confirm
      daily-use hash `E3EF35CE...`; originals unchanged.
- [ ] Inspect all wiring, connectors, servo horn/linkage and mounting; remove
      tools/metal debris from the mechanism.
- [ ] Confirm D0-D3/D23/eye wiring and loads; add/verify fuses or current
      limiting for every external load; no mains connected.
- [ ] Place on fire-resistant surface; brief the second person on the power cut;
      confirm it is reachable in <2 s.
- [ ] Set bench supply current limit conservatively (or use the correct fuse);
      record open-circuit voltage; check polarity.

### First power-up (no motion)

- [ ] Power EZ-B only; do not click **Verbinden** yet. Measure supply voltage
      and quiescent current; check for heat/smell.
- [ ] Start ARC with `Hexe - Daily Use.EZB`; keep the motion sensor clear and
      do not run Demo Modus. Click **Connect** on a known/emulator row if doing
      a static check, or set the verified robot IP in slot 0 first.
- [ ] Confirm no unexpected servo movement; verify D0-D3/D23/D8/D9 are Off
      (D8/D9 may turn on only if dark branch fires); confirm no smoke/heat.
- [ ] Check PC/ARC responsiveness and no leftover/failed scripts.

### D6 servo and mechanical checks (O-04)

- [ ] With the linkage clear or mechanism able to move safely, test `D6=1`,
      `D6=20` and (slowly, ready to cut power) `D6=90`. Stop on any stall, buzz,
      binding or over-travel. Record whether the Servo Blocker actually clamps
      Auto Position frame values.
- [ ] Measure supply voltage and current during each move; touch-free
      temperature check with an IR thermometer after each move; servo/wire/driver
      must not become unusually hot.
- [ ] Play one short action only after D6 endpoints are known safe; verify the
      action returns D0-D3 Off and the mouth does not stall.
- [ ] Only if D6=90 is unsafe, correct Auto Position frames/limits to the
      measured safe range before further animation tests.

### Short-run, thermal and soak progression

- [ ] Initial runs: <=5-10 s per test, then cut/inspect; allow cooling and
      re-measure.
- [ ] Next: single `Demo Modus` (60 s) with the mechanism clear, watching the
      mouth, D0-D3 loads and supply; stop immediately on any anomaly.
- [ ] Next: motion + darkness together (O-07 hardware check): D8/D9 stay on,
      motion branch completes, animation stops; measure temperature/current.
- [ ] Then the 30-minute soak only after all above pass; log voltage/current,
      peak temperatures, resets, stuck actions and snapshot files.

### Stop signs (cut power first, then investigate)

- Servo buzz/grinding/stall, binding, or movement outside the measured range.
- Any component too hot to touch, any burning smell/smoke, discoloured wire or
  connector, or supply voltage sag / EZ-B reset.
- Unexpected motion on connect, after Disconnect or after a script stops.
- ARC/PC hang, repeated reconnect loop, or a script that fails to stop.

---

## 4. Security checklist for the on-site PC

- [ ] Use the verified project tree and checksums; do not copy `.exe`, `.dll`,
      `.scr`, `.com`, `.cmd` or unknown `.EZB` files from the client/USB onto
      the test PC. The four quarantined samples stay quarantined and unexecuted.
- [ ] Run `fixed\tests\run_tests.py` (expect 99/99) and verify
      `CHECKSUMS.sha256` immediately before and after the session.
- [ ] Keep the robot on an isolated, trusted 2.4 GHz WPA2 LAN/AP. Do not expose
      EZ-B TCP ports 23/24 to the internet, do not enable port forwarding, and
      avoid using the robot on public Wi-Fi.
- [ ] Do not install remote-access tools or run unknown downloads during the
      test. Keep the PC screen locked when unattended (robot powered off).
- [ ] Keep private files (account email, Wi-Fi SSID, LAN address, `HANDOFF.md`,
      raw logs/reports) off the public repository; only redacted docs/code go
      public.
- [ ] Back up the final verified daily-use project and logs before leaving site;
      store the backup offline.

---

## 5. Handover sign-off block

| Field | Value |
|---|---|
| Date / site / operator + safety person | |
| Robot IP / network (WPA2 isolated LAN/AP) | |
| Supply / fuse / current limit | |
| D6 measured safe range + blocker/frame alignment | |
| Max observed servo/driver/wire temperature | |
| Min supply voltage under load | |
| D0-D3 / D23 output off verified after tests | |
| O-07 hardware check (motion + darkness) | |
| Speech / camera / audio results | |
| Wi-Fi drop / power-cut watchdog result | |
| 30-minute soak result | |
| Remaining issues / follow-up owner | |

**Do not sign off production use until every physical checklist item in
`portfolio-evidence\PHYSICAL_COMMISSIONING.md` has measured evidence attached.**
