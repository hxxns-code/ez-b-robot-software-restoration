#!/usr/bin/env python3
"""
demo_standalone.py — runs the custom EZScript interpreter WITHOUT any project file.

The full test suite (validate_project.py, security_scan.py, simulate_sensors.py,
simulate_connection.py) reads the client's proprietary .EZB robot configurations,
which are NOT included in this repository for confidentiality. This demo shows the
reusable core of that work — ezscript_sim.py — running synthetic robot-logic
scripts end-to-end against mocked sensors and a mocked connection.

Run:  py demo_standalone.py
"""

from ezscript_sim import Simulator


def trace(title, events):
    print('--- %s ---' % title)
    for ev in events:
        kind = ev[1]
        if kind == 'say':
            print('  [%7d ms] SAY   %r' % (ev[0], ev[2]))
        elif kind == 'read_adc':
            print('  [%7d ms] ADC   %s -> %s' % (ev[0], ev[2], ev[3]))
        elif kind == 'set':
            print('  [%7d ms] SET   %s = %s' % (ev[0], ev[2], ev[3]))
        elif kind == 'control':
            print('  [%7d ms] CTRL  %s.%s' % (ev[0], ev[2], ev[3]))
        elif kind == 'print':
            print('  [%7d ms] PRINT %s' % (ev[0], ev[2]))
        elif kind == 'volume':
            print('  [%7d ms] VOL   %s' % (ev[0], ev[2]))
        elif kind in ('script_start_wait', 'script_end_wait'):
            print('  [%7d ms] %s %s' % (ev[0], kind, ev[2]))
        elif kind == 'unknown':
            print('  [%7d ms] ?     %s(%s)' % (ev[0], ev[2], ev[3]))
    print()


def demo_motion_loop():
    """A simplified version of the project's motion-sensor behaviour: on a
    threshold crossing, speak, snapshot, start an animation, then cool down."""
    script = '''
# Motion loop (synthetic example — mirrors the restored project logic)
:loop
if(getADC(adc2) > 140)
  Say("Bewegung erkannt")
  ControlCommand("Camera", "CameraSnapshot")
  ControlCommand("Ani-Kontrolle", "ScriptStart")
  Sleep(30000)
endif
Sleep(2000)
goto(loop)
'''
    # ADC2 (motion) is constantly above the 140 threshold.
    sim = Simulator(adc=lambda ch: 200 if ch == 'adc2' else 0)
    events = sim.run(script, max_ms=40000)
    trace('Motion loop, motion present (adc2=200), 40 s', events)

    # No motion: the branch never fires.
    sim = Simulator(adc=lambda ch: 0)
    events = sim.run(script, max_ms=10000)
    trace('Motion loop, no motion (adc2=0), 10 s (silent)', events)


def demo_branching_and_vars():
    """Branch isolation + variable assignment + arithmetic, in one script."""
    script = '''
$brightness = getADC(adc0)
if($brightness > 140)
  Say("Das Licht ist aus")
  Set(D8, On)
  Set(D9, On)
elseif($brightness > 1)
  Say("Das Licht ist an")
  Set(D8, Off)
  Set(D9, Off)
else
  Sleep(1000)
endif
'''
    for value, label in ((200, 'dark (adc0=200)'), (50, 'bright (adc0=50)'), (0, 'idle (adc0=0)')):
        sim = Simulator(adc=lambda ch, v=value: v if ch == 'adc0' else 0)
        events = sim.run(script, max_ms=2000)
        trace('Light branch, %s' % label, events)


def demo_blocking_watchdog():
    """The watchdog calls the connector with the blocking ScriptStartWait command,
    so a second reconnect cannot start while the first is still running."""
    connect = '''
Print("Verbinden: Slot 0")
if(IsConnected(0) = false)
  ControlCommand("Connection", "Connect0")
endif
Print("Verbinden: fertig")
'''
    watchdog = '''
:check
if(IsConnected(0) = false and IsConnected(1) = false)
  ControlCommand("Verbinden", "ScriptStartWait")
endif
Sleep(15000)
goto(check)
'''
    # A simulator where Connect0 never succeeds (dead robot), so the watchdog
    # retries. ConnectN burns a ~3 s timeout to model a real connect attempt.
    sim = Simulator()
    sim.scripts['Verbinden'] = connect

    def dead_connect(name, args):
        if name == 'controlcommand' and args and str(args[0]).lower() == 'connection':
            cmd = str(args[1])
            if cmd.startswith('Connect'):
                sim.events.append((sim.clock, 'control', args[0], args[1]))
                sim.clock += sim.connect_timeout
                return None
        return Simulator._call(sim, name, args)

    sim._call = dead_connect
    events = sim.run(watchdog, max_ms=60000)
    trace('Watchdog, robot unreachable, 60 s (blocking reconnect)', events)


if __name__ == '__main__':
    print('=' * 70)
    print(' EZScript interpreter — standalone demo (no project files required)')
    print('=' * 70)
    demo_motion_loop()
    demo_branching_and_vars()
    demo_blocking_watchdog()
    print('All demos completed. This is a logic simulation, NOT a hardware test.')
