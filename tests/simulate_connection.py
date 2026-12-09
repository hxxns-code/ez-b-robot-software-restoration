#!/usr/bin/env python3
"""
simulate_connection.py — OFFLINE SIMULATION of the connection scripts.

Verifies the Verbinden fallback chain and the Verbindungs-Wächter (watchdog),
which now uses ARC's native blocking ScriptStartWait.  SIMULATED — not a
hardware test, and NOT proof of ARC concurrency semantics (see README).
"""
import os
import xml.etree.ElementTree as ET

from ezscript_sim import Simulator
from harness import Recorder

DAILY_USE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         'daily-use', 'Hexe - Daily Use.EZB')

r = Recorder('connection')


def script_text(title):
    root = ET.parse(DAILY_USE).getroot()
    for f in root.iter('ConfigurationFormV2'):
        if f.findtext('Title') == title:
            for ez in f.iter('EZScript'):
                if ez.text:
                    return ez.text
    raise LookupError('script %r not found' % title)


def connects(events):
    return [e[3] for e in events
            if e[1] == 'control' and str(e[2]).lower() == 'connection']


def wait_starts(events):
    return [e for e in events if e[1] == 'script_start_wait']


def wait_ends(events):
    return [e for e in events if e[1] == 'script_end_wait']


def dead_sim():
    """A simulator where every ConnectN fails (and burns the ~3 s timeout)."""
    sim = Simulator()
    orig = sim._call

    def patched(name, args):
        if name == 'controlcommand' and args and str(args[0]).lower() == 'connection':
            cmd = str(args[1])
            if cmd.startswith('Connect'):
                sim.events.append((sim.clock, 'control', args[0], args[1]))
                sim.clock += sim.connect_timeout   # dead slot: no connect, timeout
                return None
        return orig(name, args)

    sim._call = patched
    return sim


def watch_sim(connected=False, dead=False):
    """A watchdog simulator with the Verbinden script available inline."""
    sim = dead_sim() if dead else Simulator()
    sim.scripts['Verbinden'] = script_text('Verbinden')
    if connected:
        sim.conn[0] = True
    return sim


print('== SIMULATION: connection scripts (offline, mocked — not hardware) ==\n')

vb = script_text('Verbinden')
wd = script_text('Verbindungs-Wächter')

# --- Verbinden: slot 0 connects on first attempt -> stops ------------------
sim = Simulator()
cs = connects(sim.run(vb, max_ms=60000))
print('Verbinden, all disconnected (slot 0 reachable):')
r.check('CN-01', 'connects slot 0 and stops', cs == ['Connect0'], repr(cs))
print()

# --- Verbinden: slot 0 already connected -> no attempts --------------------
sim = Simulator()
sim.conn[0] = True
cs = connects(sim.run(vb, max_ms=60000))
print('Verbinden, slot 0 already connected:')
r.check('CN-02', 'no connect attempt when already connected', cs == [], repr(cs))
print()

# --- Verbinden: slot 0 dead, slot 1 alive -> stops after Connect1 ----------
sim = Simulator()
orig = sim._call

def stateful(name, args):
    if name == 'controlcommand' and args and str(args[0]).lower() == 'connection':
        if str(args[1]) == 'Connect0':
            sim.events.append((sim.clock, 'control', args[0], args[1]))
            sim.clock += sim.connect_timeout
            return None
    return orig(name, args)

sim._call = stateful
cs = connects(sim.run(vb, max_ms=60000))
print('Verbinden, slot 0 dead, slot 1 alive:')
r.check('CN-03', 'falls back to slot 1 and stops there',
        cs == ['Connect0', 'Connect1'], repr(cs))
print()

# --- Verbinden: all slots dead -> tries all 5 in order ---------------------
cs = connects(dead_sim().run(vb, max_ms=120000))
print('Verbinden, all slots dead:')
r.check('CN-04', 'tries all five slots in order',
        cs == ['Connect0', 'Connect1', 'Connect2', 'Connect3', 'Connect4'],
        repr(cs))
print()

# --- Watchdog: triggers Verbinden (blocking) when every slot is down -------
sim = watch_sim(dead=True)
ev = sim.run(wd, max_ms=20000)
print('Watchdog, all slots dead, 20 s:')
r.check('CN-05', 'triggers Verbinden (ScriptStartWait) on loss',
        len(wait_starts(ev)) == 1, '%d start(s)' % len(wait_starts(ev)))
r.check('CN-06', 'blocks until Verbinden completes (start then end, no gap)',
        len(wait_ends(ev)) == 1, '%d end(s)' % len(wait_ends(ev)))
print()

# --- Watchdog: no second reconnect while the first is still running --------
sim = watch_sim(dead=True)
ev = sim.run(wd, max_ms=120000)
seq = [e[1] for e in ev if e[1] in ('script_start_wait', 'script_end_wait')]
print('Watchdog, all slots dead, 120 s (blocking semantics):')
r.check('CN-07', 'start/end events strictly alternate (no overlap)',
        seq == ['script_start_wait', 'script_end_wait',
                'script_start_wait', 'script_end_wait',
                'script_start_wait', 'script_end_wait',
                'script_start_wait', 'script_end_wait'], repr(seq))
r.check('CN-08', 'one reconnect per ~30 s (15 s Verbinden + 15 s sleep)',
        [e[0] for e in wait_starts(ev)] == [0, 30000, 60000, 90000],
        repr([e[0] for e in wait_starts(ev)]))
print()

# --- Watchdog: retry after a failed reconnect ------------------------------
sim = watch_sim(dead=True)
ev = sim.run(wd, max_ms=200000)
n = len(wait_starts(ev))
print('Watchdog, persistent outage, 200 s:')
r.check('CN-09', 'retries after each failed reconnect (>=4 attempts)',
        n >= 4, '%d start(s)' % n)
print()

# --- Watchdog: quiet when already connected --------------------------------
sim = watch_sim(connected=True)
ev = sim.run(wd, max_ms=45000)
print('Watchdog, slot 0 connected, 45 s:')
r.check('CN-10', 'stays quiet while a slot is connected',
        len(wait_starts(ev)) == 0, '%d start(s)' % len(wait_starts(ev)))
print()

# --- Watchdog: successful reconnect is recognised immediately --------------
# Slot 0 is reachable, so the first Verbinden connects it; the watchdog must
# then go quiet (no further reconnects).
sim = watch_sim(dead=False)
ev = sim.run(wd, max_ms=120000)
print('Watchdog, slot 0 reachable, 120 s:')
r.check('CN-11', 'one reconnect, then quiet once connected',
        len(wait_starts(ev)) == 1 and sim.conn.get(0) is True,
        '%d start(s), conn0=%s' % (len(wait_starts(ev)), sim.conn.get(0)))
print()

# --- Bounded retry rate over a long outage ---------------------------------
sim = watch_sim(dead=True)
ev = sim.run(wd, max_ms=300000)
n = len(wait_starts(ev))
print('Watchdog, 5-minute outage:')
r.check('CN-12', 'retry rate stays bounded (9–11 attempts in 5 min)',
        9 <= n <= 11, '%d start(s)' % n)
print()

# --- Anti-recursion / duplicate-instance static checks ---------------------
r.check('CN-13', 'Verbinden does not start the watchdog (no recursion)',
        'Verbindungs-Wächter' not in vb)
r.check('CN-14', 'watchdog reconnects only through Verbinden (ScriptStartWait)',
        'ControlCommand("Verbinden", "ScriptStartWait")' in wd and
        'Connect0' not in wd and 'Connect1' not in wd and
        'Connect2' not in wd and 'Connect3' not in wd and 'Connect4' not in wd)

sim = Simulator()
sim.scripts['Verbinden'] = vb
ev = sim.run(vb, max_ms=60000)
ev += sim.run(wd, max_ms=45000)
r.check('CN-15', 'connection scripts contain no statement the simulator cannot parse',
        not [e for e in ev if e[1] == 'unparsed'],
        repr([e[2] for e in ev if e[1] == 'unparsed']))

r.finish()
