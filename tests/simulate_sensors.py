#!/usr/bin/env python3
"""
simulate_sensors.py — OFFLINE SIMULATION of the Hexe sensor scripts.

Uses ezscript_sim to execute the actual Bewegungs-Sensor and Licht-Sensor
EZScript text (extracted from the daily-use .EZB) against mocked ADC inputs, and
checks threshold, branch and cooldown behaviour.

ALL RESULTS ARE SIMULATED — they exercise script logic only and are NOT a
substitute for physical hardware testing.  The mocked ADC values are chosen
around the configured thresholds (140 / 1); they do not represent measured
voltages.
"""
import os
import sys
import xml.etree.ElementTree as ET

from ezscript_sim import Simulator
from harness import Recorder

DAILY_USE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         'daily-use', 'Hexe - Daily Use.EZB')

r = Recorder('sensors')


def script_text(title):
    root = ET.parse(DAILY_USE).getroot()
    for f in root.iter('ConfigurationFormV2'):
        if f.findtext('Title') == title:
            for ez in f.iter('EZScript'):
                if ez.text:
                    return ez.text
    raise LookupError('script %r not found' % title)


def says(events):
    return [e for e in events if e[1] == 'say']


def controls(events, target, cmd):
    return [e for e in events if e[1] == 'control' and e[2] == target and e[3] == cmd]


def sets(events, port, state):
    return [e for e in events if e[1] == 'set' and e[2] == port and str(e[3]).lower() == state]


print('== SIMULATION (offline, mocked hardware — NOT a hardware test) ==\n')

bs = script_text('Bewegungs-Sensor')
ls = script_text('Licht-Sensor')

# --- Bewegungs-Sensor: constant motion (adc2 = 200) ------------------------
sim = Simulator(adc=lambda ch: 200 if ch == 'adc2' else 0)
events = sim.run(bs, max_ms=120000)
say_times = [e[0] for e in says(events)]
print('Bewegungs-Sensor, constant motion (adc2=200), 120 s:')
r.check('SN-01', 'motion says "Bewegung erkannt"', len(say_times) >= 1,
        '%d announcement(s)' % len(say_times))
if len(say_times) >= 2:
    gap = say_times[1] - say_times[0]
    r.check('SN-02', 'cooldown holds: 2nd trigger at least 45 s later',
            gap >= 45000, '%d ms' % gap)
else:
    r.check('SN-02', 'cooldown holds: only one trigger inside the window', True,
            '1 announcement')
r.check('SN-03', 'cooldown bounds the rate (at most 3 in 120 s)',
        len(say_times) <= 3, '%d announcement(s)' % len(say_times))
r.check('SN-04', 'snapshot command fires on motion',
        len(controls(events, 'Camera', 'CameraSnapshot')) >= 1)
r.check('SN-05', 'animation starts on motion',
        len(controls(events, 'Ani-Kontrolle', 'ScriptStart')) >= 1)
r.check('SN-06', 'camera is stopped after the animation',
        len(controls(events, 'Camera', 'CameraStop')) >= 1)
r.check('SN-20', 'Bewegungs-Sensor contains no statement the simulator cannot parse',
        not [e for e in events if e[1] == 'unparsed'],
        repr([e[2] for e in events if e[1] == 'unparsed']))
print()

# --- Bewegungs-Sensor: no motion (adc2 = 0) --------------------------------
sim = Simulator(adc=lambda ch: 0)
events = sim.run(bs, max_ms=30000)
print('Bewegungs-Sensor, no motion (adc2=0), 30 s:')
r.check('SN-07', 'silent when there is no motion', len(says(events)) == 0)
r.check('SN-08', 'no snapshot when there is no motion',
        len(controls(events, 'Camera', 'CameraSnapshot')) == 0)
print()

# --- Bewegungs-Sensor: sub-threshold (adc2 = 50) ---------------------------
sim = Simulator(adc=lambda ch: 50 if ch == 'adc2' else 0)
events = sim.run(bs, max_ms=10000)
print('Bewegungs-Sensor, mid value (adc2=50), 10 s:')
r.check('SN-09', 'no announcement between the two thresholds', len(says(events)) == 0)
print()

# --- Licht-Sensor: dark (adc0 = 200) ---------------------------------------
sim = Simulator(adc=lambda ch: 200 if ch == 'adc0' else 0)
events = sim.run(ls, max_ms=5000)
dark_says = says(events)
print('Licht-Sensor, dark (adc0=200), 5 s:')
r.check('SN-10', 'dark branch announces "Das Licht ist aus"',
        len(dark_says) == 1 and 'aus' in dark_says[0][2],
        repr([s[2] for s in dark_says]))
r.check('SN-11', 'dark branch switches the eyes on (D8, D9)',
        len(sets(events, 'D8', 'on')) == 1 and len(sets(events, 'D9', 'on')) == 1)
r.check('SN-12', 'dark branch does not also run the bright branch',
        not any('an' in s[2] and 'aus' not in s[2] for s in dark_says))
print()

# --- Licht-Sensor: bright (adc0 = 50) --------------------------------------
sim = Simulator(adc=lambda ch: 50 if ch == 'adc0' else 0)
events = sim.run(ls, max_ms=5000)
bright_says = says(events)
print('Licht-Sensor, bright (adc0=50), 5 s:')
r.check('SN-13', 'bright branch announces "Das Licht ist an"',
        len(bright_says) == 1 and 'an' in bright_says[0][2],
        repr([s[2] for s in bright_says]))
r.check('SN-14', 'bright branch switches the eyes off (D8, D9)',
        len(sets(events, 'D8', 'off')) == 1 and len(sets(events, 'D9', 'off')) == 1)
print()

# --- Licht-Sensor: idle (adc0 = 0) — verifies the busy-loop fix -------------
sim = Simulator(adc=lambda ch: 0)
events = sim.run(ls, max_ms=5000)
reads = [e for e in events if e[1] == 'read_adc']
print('Licht-Sensor, idle (adc0=0), 5 s:')
r.check('SN-15', 'idle: no announcement', len(says(events)) == 0)
r.check('SN-16', 'idle: not a busy loop (ADC reads in 5 s = %d, expected ~5)' % len(reads),
        1 <= len(reads) <= 12)
print()

# --- Interpreter regression: branch isolation ------------------------------
# Regression for framework defect F-01: the interpreter used to execute the
# else/elseif bodies after a taken if-branch.
synthetic = '''if(1=1)
Say("then")
else
Say("else")
endif
Say("after")'''
sim = Simulator()
events = sim.run(synthetic, max_ms=1000)
spoken = [e[2] for e in says(events)]
print('Interpreter: if/else isolation (regression F-01):')
r.check('SN-17', 'taken if-branch does not fall through into else',
        spoken == ['then', 'after'], repr(spoken))

synthetic = '''$x=2
if($x=1)
Say("one")
elseif($x=2)
Say("two")
else
Say("other")
endif'''
sim = Simulator()
spoken = [e[2] for e in says(sim.run(synthetic, max_ms=1000))]
r.check('SN-18', 'elseif chain executes exactly one branch',
        spoken == ['two'], repr(spoken))

synthetic = '''$x=5
if($x>1)
if($x>3)
Say("inner")
endif
Say("outer")
else
Say("no")
endif'''
sim = Simulator()
spoken = [e[2] for e in says(sim.run(synthetic, max_ms=1000))]
r.check('SN-19', 'nested if-blocks keep their own branch state',
        spoken == ['inner', 'outer'], repr(spoken))

r.finish()
