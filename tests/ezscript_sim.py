#!/usr/bin/env python3
"""
ezscript_sim.py — a minimal, offline EZScript interpreter for SIMULATION ONLY.

This is NOT ARC and NOT hardware. It executes the EZScript text found inside a
.EZB project against mocked hardware (ADC values, IsConnected, random, servos,
digital outputs, speech) so that control-flow, threshold and timing logic can be
verified without a robot or the emulator.

Supported subset (the constructs actually used by the Hexe scripts):
  labels/goto, if/elseif/else/endif, sleep, $var = expr, comments,
  getADC, IsConnected, GetRandom, Say, controlCommand, Set, SetServoMin/Max,
  SetVolume, Print, and expressions with  + - * /  > < >= <= = <>  and  or.

Results are clearly labeled "SIMULATED". They never substitute for a physical
hardware test.
"""
import re

TOKEN = re.compile(r'''
    \s*(?:
        (?P<num>\d+(?:\.\d+)?)
      | (?P<str>"(?:\\.|[^"])*")
      | (?P<var>\$[A-Za-z_][A-Za-z0-9_]*)
      | (?P<word>[A-Za-z_][A-Za-z0-9_]*)
      | (?P<op>=|>=|<=|<>|!=|>|<|\+|-|\*|/|\(|\)|,)
    )''', re.VERBOSE)


def tokenize(text):
    toks, pos = [], 0
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == '':
                break
            raise ValueError('cannot tokenize near: %r' % text[pos:pos + 20])
        pos = m.end()
        kind = m.lastgroup
        val = m.group(kind)  # the matched token only (excludes leading \s*)
        if kind == 'num':
            toks.append(('num', float(val) if '.' in val else int(val)))
        elif kind == 'str':
            toks.append(('str', val[1:-1]))
        elif kind == 'var':
            toks.append(('var', val))
        elif kind == 'word':
            toks.append(('word', val))
        elif kind == 'op':
            toks.append(('op', val))
    toks.append(('EOF', None))
    return toks


class Expr:
    """Parses an expression, resolving $vars and calls through the Simulator."""

    def __init__(self, toks, sim):
        self.t, self.i, self.sim = toks, 0, sim

    def peek(self):
        return self.t[self.i]

    def take(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def parse(self):
        v = self.or_expr()
        if self.peek()[0] != 'EOF':
            raise ValueError('trailing tokens: %r' % (self.peek(),))
        return v

    def or_expr(self):
        v = self.and_expr()
        while self.peek()[0] == 'word' and self.peek()[1].lower() == 'or':
            self.take()
            rhs = self.and_expr()  # always parse (consume tokens)
            v = bool(v) or bool(rhs)
        return v

    def and_expr(self):
        v = self.cmp_expr()
        while self.peek()[0] == 'word' and self.peek()[1].lower() == 'and':
            self.take()
            rhs = self.cmp_expr()  # always parse (consume tokens)
            v = bool(v) and bool(rhs)
        return v

    def cmp_expr(self):
        v = self.add_expr()
        if self.peek()[0] == 'op' and self.peek()[1] in ('>', '<', '>=', '<=', '=', '<>', '!='):
            op = self.take()[1]
            r = self.add_expr()
            if op == '=':
                v = v == r
            elif op in ('<>', '!='):
                v = v != r
            elif op == '>':
                v = v > r
            elif op == '<':
                v = v < r
            elif op == '>=':
                v = v >= r
            else:
                v = v <= r
        return v

    def add_expr(self):
        v = self.term()
        while self.peek()[0] == 'op' and self.peek()[1] in ('+', '-'):
            op = self.take()[1]
            r = self.term()
            v = v + r if op == '+' else v - r
        return v

    def term(self):
        v = self.factor()
        while self.peek()[0] == 'op' and self.peek()[1] in ('*', '/'):
            op = self.take()[1]
            r = self.factor()
            v = v * r if op == '*' else v / r
        return v

    def factor(self):
        kind, val = self.peek()
        if kind == 'num':
            self.take()
            return val
        if kind == 'str':
            self.take()
            return val
        if kind == 'var':
            self.take()
            return self.sim.vars.get(val[1:], 0)  # strip leading '$'
        if kind == 'word':
            self.take()
            lv = val.lower()
            if lv == 'true':
                return True
            if lv == 'false':
                return False
            if self.peek()[0] == 'op' and self.peek()[1] == '(':
                return self.call(val)
            return val  # bareword -> string
        if kind == 'op' and val == '(':
            self.take()
            v = self.or_expr()
            self.take()  # ')'
            return v
        raise ValueError('unexpected token %r' % (kind, val))

    def call(self, name):
        self.take()  # '('
        args = []
        if not (self.peek()[0] == 'op' and self.peek()[1] == ')'):
            args.append(self.or_expr())
            while self.peek()[0] == 'op' and self.peek()[1] == ',':
                self.take()
                args.append(self.or_expr())
        self.take()  # ')'
        return self.sim._call(name.lower(), args)


class Simulator:
    def __init__(self, adc=None, is_connected=None, random=None):
        self.clock = 0
        self.vars = {}
        self.labels = {}
        self.events = []
        self.adc = adc if adc is not None else (lambda ch: 0)
        self.random = random if random is not None else (lambda a, b: a)
        self.conn = {}  # connection-state mock (ConnectN marks slot N connected)
        self.is_connected = (is_connected if is_connected is not None
                             else self._default_is_connected)
        self.scripts = {}     # title -> EZScript text (for ScriptStartWait)
        self._running = set() # titles currently being run inline (GetStatus mock)
        self.connect_timeout = 3000  # ms per ConnectN attempt (models ~3 s timeout)

    def _default_is_connected(self, n):
        return self.conn.get(n, False)

    # -- hardware mocks -----------------------------------------------------
    def _call(self, name, args):
        if name == 'getadc':
            ch = args[0] if args else 'adc0'
            v = self.adc(ch)
            self.events.append((self.clock, 'read_adc', ch, v))
            return v
        if name == 'isconnected':
            return self.is_connected(args[0] if args else 0)
        if name == 'getrandom':
            return self.random(args[0], args[1])
        if name == 'say':
            self.events.append((self.clock, 'say', args[0]))
            return None
        if name == 'controlcommand':
            target, cmd = args[0], args[1]
            cmd_s = str(cmd)
            # Script skill: ScriptStart (async) vs ScriptStartWait (blocking)
            if cmd_s == 'ScriptStartWait':
                self.events.append((self.clock, 'script_start_wait', target))
                self._run_inline(str(target))       # block until target completes
                self.events.append((self.clock, 'script_end_wait', target))
                return None
            if cmd_s == 'GetStatus':
                return str(target) in self._running  # completion-signal mock
            self.events.append((self.clock, 'control', target, cmd))
            # mock the Connection skill: ConnectN marks slot N connected
            m = re.match(r'^Connect(\d)$', cmd_s)
            if str(target).lower() == 'connection' and m:
                self.conn[int(m.group(1))] = True
                self.clock += self.connect_timeout   # ~3 s per connect attempt
            return None
        if name == 'set':
            self.events.append((self.clock, 'set', args[0], args[1]))
            return None
        if name in ('setservomin', 'setservomax'):
            self.events.append((self.clock, name, args[0], args[1]))
            return None
        if name == 'setvolume':
            self.events.append((self.clock, 'volume', args[0]))
            return None
        if name == 'print':
            self.events.append((self.clock, 'print', str(args[0])))
            return None
        if name == 'sleep':
            self.clock += int(args[0])
            return None
        self.events.append((self.clock, 'unknown', name, args))
        return None

    # -- execution ----------------------------------------------------------
    def run(self, script, max_ms=None):
        stmts = [ln.split('#')[0].strip()
                 for ln in script.replace('\r\n', '\n').split('\n')]
        stmts = [s for s in stmts if s]
        for idx, s in enumerate(stmts):
            if s.startswith(':') and len(s) > 1:
                self.labels[s[1:].strip()] = idx
        self._exec(stmts, max_ms)
        return self.events

    def _run_inline(self, title):
        """Execute another script to completion on the caller's thread
        (models ControlCommand(..., 'ScriptStartWait') blocking semantics)."""
        script = self.scripts.get(title)
        if script is None:
            self.events.append((self.clock, 'missing_script', title))
            return
        stmts = [ln.split('#')[0].strip()
                 for ln in script.replace('\r\n', '\n').split('\n')]
        stmts = [s for s in stmts if s]
        saved_labels = self.labels
        self.labels = {}
        for idx, s in enumerate(stmts):
            if s.startswith(':') and len(s) > 1:
                self.labels[s[1:].strip()] = idx
        self._running.add(title)
        try:
            self._exec(stmts, None)   # run to completion (shares clock/vars/conn)
        finally:
            self._running.discard(title)
            self.labels = saved_labels

    def _exec(self, stmts, max_ms):
        i, n, guard = 0, len(stmts), 0
        branches = []          # one entry per open if-block: has a branch run?
        while i < n:
            guard += 1
            if guard > 500000:
                raise RuntimeError('runaway loop')
            if max_ms is not None and self.clock >= max_ms:
                break
            s = stmts[i]
            low = s.lower()
            if s.startswith(':') and len(s) > 1:   # label -> no-op
                i += 1
                continue
            if low.startswith('goto('):
                label = s[5:].strip().rstrip(')').strip()
                i = self.labels[label]
                branches.clear()                   # goto leaves any open block
                continue
            if low.startswith('sleep('):
                self.clock += int(re.search(r'sleep\(\s*(\d+)', low).group(1))
                i += 1
                continue

            # --- if / elseif / else / endif ---------------------------------
            # Once one branch of an if-block has run, every remaining branch is
            # skipped up to the matching endif.  (The previous implementation
            # fell through and executed else/elseif bodies after a taken branch.)
            if low.startswith('if('):
                taken = bool(self._cond(s, 3))
                branches.append(taken)
                i = i + 1 if taken else self._next_branch(stmts, i)
                continue
            if low.startswith('elseif('):
                if branches and branches[-1]:
                    i = self._next_endif(stmts, i)  # a branch already ran
                else:
                    taken = bool(self._cond(s, 7))
                    if branches:
                        branches[-1] = taken
                    i = i + 1 if taken else self._next_branch(stmts, i)
                continue
            if low == 'else':
                if branches and branches[-1]:
                    i = self._next_endif(stmts, i)
                else:
                    if branches:
                        branches[-1] = True
                    i += 1
                continue
            if low == 'endif':
                if branches:
                    branches.pop()
                i += 1
                continue

            m = re.match(r'^\$([A-Za-z_]\w*)\s*=\s*(.+)$', s)
            if m:
                self.vars[m.group(1)] = Expr(tokenize(m.group(2)), self).parse()
                i += 1
                continue
            self._exec_call(s)
            i += 1

    def _cond(self, s, prefix_len):
        text = s[prefix_len:].strip()
        if text.endswith(')'):
            text = text[:-1]
        return bool(Expr(tokenize(text), self).parse())

    def _exec_call(self, s):
        m = re.match(r'^([A-Za-z_]\w*)\s*\((.*)\)$', s, re.DOTALL)
        if not m:
            self.events.append((self.clock, 'unparsed', s))
            return
        name, argtext = m.group(1), m.group(2)
        args = []
        if argtext.strip():
            depth, cur = 0, ''
            for ch in argtext:
                if ch in '([':
                    depth += 1
                elif ch in ')]':
                    depth -= 1
                if ch == ',' and depth == 0:
                    args.append(Expr(tokenize(cur), self).parse())
                    cur = ''
                else:
                    cur += ch
            if cur.strip():
                args.append(Expr(tokenize(cur), self).parse())
        self._call(name.lower(), args)

    @staticmethod
    def _next_branch(stmts, i):
        """Index of the next elseif/else/endif at the same nesting level as i."""
        depth = 0
        j = i + 1
        while j < len(stmts):
            low = stmts[j].lower()
            if low.startswith('if('):
                depth += 1
            elif low == 'endif':
                if depth == 0:
                    return j
                depth -= 1
            elif depth == 0 and (low.startswith('elseif(') or low == 'else'):
                return j
            j += 1
        return j

    @staticmethod
    def _next_endif(stmts, i):
        """Index of the endif that closes the block containing statement i."""
        depth = 0
        j = i + 1
        while j < len(stmts):
            low = stmts[j].lower()
            if low.startswith('if('):
                depth += 1
            elif low == 'endif':
                if depth == 0:
                    return j
                depth -= 1
            j += 1
        return j
