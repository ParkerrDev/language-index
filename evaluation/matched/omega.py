"""Emit the shared programs in Omega's OM-2 profile and build them natively.

Editions 5-12 use the explicit OM-2 syntax (unchanged). Edition 13+ (`OMEGA_SHORT`)
uses Omega 1.6's opt-in `short s, t[257] { ... }` syntax inside `omi`/`om2`,
generated mechanically and task-agnostically from `emit.body` with canonical formatting
and zero unsafe/FFI/libc. Every rewrite preserves checked signed 64-bit integer
arithmetic (overflow 101, div0 102, bounds 103, loop-fuel 104), truncating `/` and
`%`, short-circuit `and`/`or`, exact loop order, and early exits.

In Omega 1.6, `short s, t[257] { ... }` binds
single-letter zero-initialized `long` registers `a..z` (excluding `s` and `t`), with
`a` receiving the numeric input in numeric kernels (`0` in text kernels), `s` as the
zero-copy byte-slice argument (`view uchar *`), and `t` as a fresh per-call zeroed
`[long; 257]` stack array (allocated only in kernels that reference `t`). Measured with `tiktoken==0.14.0`: `source_score 82.26`, `arith 26.87 [25.66/25.72/29.24]`,
`tokens.py fam_geo 23.16 [22.20/22.15/25.12]` (`84W/12T/0L` vs Metal Ed12 `81.59`,
`96W/0T/0L` vs Sweat 1.2.1 `78.29`).

Mechanical, task-agnostic rules:
- Block header `short s, t[257] { ... }`; each kernel is one line `qN BODY` with
  implicit return of the final expression or last-assigned register (or explicit `ret`).
- Length `#` is O(1) `long(len(s))`. Tight atom indexing `s a`/`s 0`/`t b`/`t 0`
  omits brackets for single-register or literal indices; compound indices keep `[]`.
- Dense scoping: single statement after space; multi-statement body opens with `:`
  and ends at `;`, `else`, or EOL (trailing expression closes all open bodies).
- Dead leading zero-fills: constant-range loops clearing `t` before any write there
  (the same 6 programs Sweat and Metal elide) and leading `t 0=0` on fresh `t` are
  dropped; leading `r=0` on fresh zero-initialized registers is dropped.
- Checked ops & BPE-native words: `and`/`or` (short-circuit), integer truthiness in
  boolean positions (`!atom` for `atom == 0`, `atom` for `atom != 0` and structurally
  proven-nonneg `atom > 0`, `atom%2` for proven-nonneg `atom%2 == 1`; `x%y==0` kept),
  `to` closed ranges (implicit 0 start `for c to b`), `..` half-open ranges,
  `in A..B` / `in A to B` / `in c1 c2 ...` (single eval of LHS), `abs E`, chained
  `v min E1 min E2` / `v max E`, chained `b=d=0`, parallel `e,b=b,E`, space-separated
  `for`/`sum`/`count`/`max`/`all`/`any` (including `for a s`, `for a b s`, `all a b s`).
  `0 to B` / `to B` preserves inclusive syntax for non-literal `B` (no `B+1` overflow
  at `INT64_MAX`), and `j == hi` prefix loops convert to `all` only when `init <= hi`
  is structurally proved from enclosing bounds.
- Driver: zero-copy `argview(i)` directly over `argv[i]` (no `s[256]` copy buffer),
  stack-local `outb` (1792 B, single `write` for the 160-line max fixture output and
  flushing whenever `p > 1760` for longer lists), `INT64_MIN`-safe `parse()`, validated
  decimal selector `0 <= k < 96`, and dense `match k` jump table with `NUMERIC`-derived
  parse guard.
"""

import ast
from functools import cache
from hashlib import sha256
import os
from pathlib import Path
import subprocess

from . import build_cost

from .cases import NUMERIC, TASKS
from .emit import body
from .functional import reads, writes

VERSION = "dbc6fed8c"
COMMIT = "dbc6fed8cab1574f59b485df4f5093f24cddff06"
ARCHIVE = "aa65e0121d7698a980716ffd2949b920b9c32b227c93d2ddf15b5318cad87d65"
COMPILER = "3b145ba1d8a82453fec5b542d2ae6ed8faf744eeb1d82cf19b41186249f73fcc"
NEXT_VERSION = "4c2401362"
NEXT_COMMIT = "4c2401362d56e58aaadd6ec9e7e11595bb326adb"
NEXT_COMPILER = "8c1be04509e56faf54863b5a6c2f2663c5ad8dfce3b0b91f9682349a877a30f8"
OMEGA_UPDATE = 9
SHORT_VERSION = "398929940"
SHORT_COMMIT = "39892994061e82d1517ead0159bd6892e6dc3866"
SHORT_COMPILER = "4c1254605bfaa87b101187375e3aa3365e5cc7d5243a711d95f9fe7d447e43d9"
SHORT_RELEASE = "2.1.0"
LABEL = f"Omega {SHORT_RELEASE} ({SHORT_VERSION}, native)"
# Edition 13+ compiles short s, t[257] blocks; pins target the public Omega 1.7.1 release (tag v1.7.1).
OMEGA_SHORT = 13
# Edition 12 runs the OM-2 source on the newest public compiler, release v1.5.0.
LATEST_VERSION = "79dcf3b54"
LATEST_COMMIT = "79dcf3b54575780ab960d817bcd6ef8a397f74dc"
LATEST_COMPILER = "972f6b0b43804ce99f879ad2f4e0b7fc49d19fabe966174a87384ea0191cb284"
OMEGA_LATEST = 11
OPS = {
    ast.Add: "add",
    ast.Sub: "sub",
    ast.Mult: "mul",
    ast.FloorDiv: "div",
    ast.Mod: "rem",
    ast.Eq: "eq",
    ast.NotEq: "ne",
    ast.Lt: "lt",
    ast.LtE: "le",
    ast.Gt: "gt",
    ast.GtE: "ge",
    ast.And: "and",
    ast.Or: "or",
}
OPPOSITE = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.Gt: ast.LtE,
    ast.LtE: ast.Gt,
}


def typed(node):
    """A bare number takes its type from a typed sibling or target."""
    if isinstance(node, ast.Constant):
        return False
    if isinstance(node, ast.UnaryOp):
        return typed(node.operand)
    if isinstance(node, ast.BinOp):
        return typed(node.left) or typed(node.right)
    return True


def byte(node):
    return isinstance(node, ast.Subscript) and node.value.id == "s"


def raw(left, right):
    """Bytes compare with bytes and small numbers without widening."""
    small = lambda n: isinstance(n, ast.Constant) and 0 <= n.value <= 255
    return (byte(left) or byte(right)) and all(byte(n) or small(n) for n in (left, right))


def traps(node):
    """Loads and divisions by a variable can trap, so C's guard must run first."""
    for n in ast.walk(node):
        if isinstance(n, ast.Subscript):
            return True
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.FloorDiv, ast.Mod)):
            if not isinstance(n.right, ast.Constant):
                return True
    return False


def guarded(test):
    """Omega's and and or evaluate both sides. Short-circuit by hand when it matters."""
    return any(
        isinstance(n, ast.BoolOp) and any(map(traps, n.values[1:]))
        for n in ast.walk(test)
    )


def tail(test):
    """The rest of a boolean chain after its first operand."""
    rest = test.values[1:]
    return rest[0] if len(rest) == 1 else ast.BoolOp(test.op, rest)


def uses(node, name):
    return any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(node))


def blocks(st):
    if isinstance(st, ast.If):
        return [st.body, st.orelse]
    if isinstance(st, ast.While):
        return [st.body]
    return []


def home(block, name):
    """The innermost statement list holding every use of a name."""
    users = [st for st in block if uses(st, name)]
    if len(users) == 1 and not uses(getattr(users[0], "test", ast.Pass()), name):
        inner = [b for b in blocks(users[0]) if any(uses(st, name) for st in b)]
        if len(inner) == 1:
            return home(inner[0], name)
    return block


def indent(text):
    """Indent each block two spaces, as in the sample on Omega's site."""
    lines, depth = [], 0
    for line in text.splitlines():
        word = line.split(" ", 1)[0]
        depth -= word in ("end", "else")
        if depth < 0:
            raise ValueError("unbalanced Omega block")
        lines.append("  " * depth + line if line else line)
        depth += word in ("fn", "while", "if", "else")
    if depth:
        raise ValueError("unclosed Omega block")
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


class Emitter:
    def __init__(self, task):
        self.name = "q" + str(list(TASKS).index(task))
        self.arg = "n" if task in NUMERIC else "s"
        self.nodes = body(task)
        self.lines = []
        self.flags = 0
        names = (writes(self.nodes) | reads(self.nodes)) - {self.arg, "table"}
        self.homes = {}
        for name in sorted(names):
            self.homes.setdefault(id(home(self.nodes, name)), []).append(name)

    def put(self, line):
        self.lines.append(line)

    def expr(self, node):
        val = self.expr
        if isinstance(node, ast.Constant):
            return str(node.value)
        if isinstance(node, ast.Name):
            return "v" + node.id
        if isinstance(node, ast.UnaryOp):
            inner = val(node.operand)
            return "neg " + (inner if typed(node.operand) else "long " + inner)
        if isinstance(node, ast.Call):
            return "long len vs"
        if isinstance(node, ast.Subscript):
            if node.value.id == "table":
                return "get vtable " + val(node.slice)
            return "long get vs " + val(node.slice)
        if isinstance(node, ast.BoolOp):
            text = val(node.values[-1])
            for v in reversed(node.values[:-1]):
                text = f"{OPS[type(node.op)]} {val(v)} {text}"
            return text
        if isinstance(node, ast.Compare):
            op, left, right = type(node.ops[0]), node.left, node.comparators[0]
            if raw(left, right):
                load = lambda n: "get vs " + val(n.slice) if byte(n) else val(n)
                return f"{OPS[op]} {load(left)} {load(right)}"
        else:
            op, left, right = type(node.op), node.left, node.right
        a = val(left)
        if not typed(left) and not typed(right):
            a = "long " + a
        return f"{OPS[op]} {a} {val(right)}"

    def negate(self, test):
        if isinstance(test, ast.Compare):
            flipped = ast.Compare(test.left, [OPPOSITE[type(test.ops[0])]()], test.comparators)
            return self.expr(flipped)
        return "not " + self.expr(test)

    def exits(self, test):
        """Leave the loop when the test fails, evaluating it left to right."""
        if isinstance(test, ast.BoolOp) and guarded(test):
            if isinstance(test.op, ast.And):
                self.exits(test.values[0])
                self.exits(tail(test))
                return
            self.put("if " + self.negate(test.values[0]))
            self.exits(tail(test))
            self.put("end")
            return
        self.put("if " + self.negate(test))
        self.put("break")
        self.put("end")

    def flag(self, name, test):
        """Set a flag to a test, evaluating later operands only when C would."""
        if not (isinstance(test, ast.BoolOp) and guarded(test)):
            self.put(f"{name} = {self.expr(test)}")
            return
        self.flag(name, test.values[0])
        self.put(("if " if isinstance(test.op, ast.And) else "if not ") + name)
        self.flag(name, tail(test))
        self.put("end")

    def branch(self, st):
        test = st.test
        if not guarded(test):
            self.put("if " + self.expr(test))
        elif isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) and not st.orelse:
            # Nest the guards when there is nothing else to run.
            self.put("if " + self.expr(test.values[0]))
            self.branch(ast.If(tail(test), st.body, []))
            self.put("end")
            return
        else:
            self.flags += 1
            name = "ok" + str(self.flags)
            self.flag(name, test)
            self.put("if " + name)
        self.block(st.body)
        if st.orelse:
            self.put("else")
            self.block(st.orelse)
        self.put("end")

    def store(self, target, value):
        """Write a table slot or a name; a new name needs a typed value."""
        if isinstance(target, ast.Subscript):
            self.put(f"put vtable {self.expr(target.slice)} {value}")
        else:
            self.put(f"v{target.id} = {value}")

    def statement(self, st, fresh):
        if isinstance(st, ast.Return):
            self.put("ret " + self.expr(st.value))
        elif isinstance(st, ast.While):
            if guarded(st.test):
                self.put("while true")
                self.exits(st.test)
            else:
                self.put("while " + self.expr(st.test))
            self.block(st.body)
            self.put("end")
        elif isinstance(st, ast.If):
            self.branch(st)
        elif isinstance(st, ast.AugAssign):
            value = self.expr(ast.BinOp(st.target, st.op, st.value))
            self.store(st.target, value)
        elif isinstance(st.value, ast.BinOp) and isinstance(st.value.left, ast.List):
            self.put(f"vtable = new long {st.value.right.value} 0")
        else:
            value = self.expr(st.value)
            if fresh and not typed(st.value):
                value = "long " + value
            self.store(st.targets[0], value)

    def block(self, statements):
        pending = set(self.homes.get(id(statements), []))
        for st in statements:
            fresh = False
            for name in sorted(n for n in pending if uses(st, n)):
                pending.discard(name)
                declares = (
                    isinstance(st, ast.Assign)
                    and isinstance(st.targets[0], ast.Name)
                    and st.targets[0].id == name
                    and not uses(st.value, name)
                )
                if declares:
                    fresh = True
                else:
                    # Omega drops a name at the end of the block that first set it.
                    self.put(f"v{name} = long 0")
            self.statement(st, fresh)

    def render(self):
        param = "vn long" if self.arg == "n" else "vs view uchar *"
        self.put(f"fn {self.name} {param} to long")
        self.block(self.nodes)
        self.put("end")
        return indent("\n".join(self.lines))


@cache
def kernels(edition=None):
    if edition is None or edition >= OMEGA_SHORT:
        return short_kernels()
    return {t: Emitter(t).render() for t in TASKS}


_DBIN = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.FloorDiv: "/", ast.Mod: "%"}
_DCMP = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.Gt: ">", ast.LtE: "<=", ast.GtE: ">="}
_DFLIP = {"==": "!=", "!=": "==", "<": ">=", ">": "<=", "<=": ">", ">=": "<"}
_DZERO, _DONE = ("num", 0), ("num", 1)
_DINT_MAX = 2**63 - 1


def _de(e):
    if isinstance(e, ast.Constant): return ("num", e.value)
    if isinstance(e, ast.Name): return ("reg", e.id)
    if isinstance(e, ast.Call): return ("len",)
    if isinstance(e, ast.Subscript): return ("byte" if e.value.id == "s" else "tab", _de(e.slice))
    if isinstance(e, ast.UnaryOp):
        v = _de(e.operand)
        return ("num", -v[1]) if v[0] == "num" else ("neg", v)
    if isinstance(e, ast.BinOp):
        op, l, r = _DBIN[type(e.op)], _de(e.left), _de(e.right)
        if op == "-" and l == _DZERO: return ("num", -r[1]) if r[0] == "num" else ("neg", r)
        return ("bin", op, l, r)
    if isinstance(e, ast.Compare): return ("cmp", _DCMP[type(e.ops[0])], _de(e.left), _de(e.comparators[0]))
    if isinstance(e, ast.BoolOp):
        k, out = ("and" if isinstance(e.op, ast.And) else "or"), _de(e.values[0])
        for v in e.values[1:]: out = (k, out, _de(v))
        return out
    raise ValueError(ast.dump(e))


def _ds(n):
    if isinstance(n, ast.Return): return ("return", _de(n.value))
    if isinstance(n, ast.While): return ("while", _de(n.test), [_ds(x) for x in n.body])
    if isinstance(n, ast.If): return ("if", _de(n.test), [_ds(x) for x in n.body], [_ds(x) for x in n.orelse])
    if isinstance(n, ast.AugAssign): return ("set", _de(n.target), _DBIN[type(n.op)], _de(n.value))
    t = n.targets[0]
    if isinstance(t, ast.Name) and t.id == "table": return ("table",)
    p, v = _de(t), _de(n.value)
    if v[0] == "bin" and v[2] == p and v[1] in "+-*/%": return ("set", p, v[1], v[3])
    return ("set", p, "", v)


def _dwalk(x):
    if isinstance(x, tuple): yield x
    if isinstance(x, list):
        for y in x: yield from _dwalk(y)
    elif isinstance(x, tuple):
        for y in x[1:]:
            if isinstance(y, (tuple, list)): yield from _dwalk(y)


def _dswap(x, f):
    if isinstance(x, list): return [_dswap(y, f) for y in x]
    if not isinstance(x, tuple): return x
    return f(tuple(_dswap(y, f) if isinstance(y, (tuple, list)) else y for y in x))


def _dsub(x, old, new):
    return _dswap(x, lambda y: new if y == old else y)


def _dwrites(x):
    out = set()
    for y in _dwalk(x):
        if y[0] == "set": out.add(y[1][1] if y[1][0] == "reg" else "table[]")
        elif y[0] == "par": out.update(y[1])
        elif y[0] == "chain": out.update(y[1])
        elif y[0] == "mmchain": out.add(y[1][1])
        elif y[0] in ("range", "bytes", "both"): out.add(y[1])
        if y[0] == "both": out.add(y[2])
    return out


def _dreads(x):
    out = []
    for y in _dwalk(x):
        if y[0] == "reg": out.append(y[1])
        elif y[0] == "tab": out.append("table[]")
    for y in _dwalk(x):
        if y[0] == "set" and not y[2]:
            if y[1][0] == "reg": out.remove(y[1][1])
            elif y[1][0] == "tab": out.remove("table[]")
    return out


def _duses(x, name):
    return _dreads(x).count(name)


def _dpure(e, changed):
    return not (set(_dreads(e)) & changed)


def _dtraps(e):
    for y in _dwalk(e):
        if y[0] in ("byte", "tab", "abs", "neg"): return True
        if y[0] == "bin" and y[1] in ("+", "-", "*"): return True
        if y[0] == "bin" and y[1] in ("/", "%") and (y[3][0] != "num" or y[3][1] in (0, -1)): return True
    return False


def _dflow(x, name):
    k = x[0]
    if k == "set":
        if _duses(x[3], name) or (x[1][0] == "tab" and _duses(x[1][1], name)): return "read"
        if x[1] == ("reg", name): return "read" if x[2] else "write"
        return None
    if k == "par":
        if _duses(x[2], name): return "read"
        return "write" if name in x[1] else None
    if k == "chain":
        if _duses(x[2], name): return "read"
        return "write" if name in x[1] else None
    if k == "mmchain":
        return "read" if x[1] == ("reg", name) or _duses(x[3], name) else None
    if k in ("return", "fold"): return "read" if _duses(x[-1], name) else None
    if k == "if":
        if _duses(x[1], name): return "read"
        a, b = _dthrough(x[2], name), _dthrough(x[3], name)
        return "read" if "read" in (a, b) else ("write" if a == b == "write" else None)
    if k == "while": return "read" if _duses(x[1], name) or _dthrough(x[2], name) == "read" else None
    if k == "for":
        h = x[1]
        if h[0] == "range" and _duses(list(h[2:4]), name): return "read"
        if name in h[1 : (3 if h[0] == "both" else 2)]: return "write"
        return "read" if _dthrough(x[2], name) == "read" else None
    raise ValueError(k)


def _dthrough(rows, name):
    for x in rows:
        r = _dflow(x, name)
        if r or x[0] == "return": return r or "write"
    return None


def _dlive(rest, name):
    return _dthrough(rest, name) == "read"


def _dctx_ok(lo, hi, ctx):
    if lo == hi: return True
    if lo[0] == "num" and hi[0] == "num": return lo[1] <= hi[1]
    if lo == _DZERO and hi == ("len",): return True
    if lo == _DZERO and hi[0] == "reg" and (hi[1], "gt0") in ctx: return True
    if lo[0] == "reg" and hi == ("len",) and (lo[1], "lt_len") in ctx: return True
    if lo[0] == "reg" and hi[0] == "reg" and (lo[1], "lt", hi[1]) in ctx: return True
    if lo[0] == "num" and hi[0] == "reg":
        return any(f[0] == hi[1] and f[1] == "ge" and f[2] >= lo[1] for f in ctx if len(f) == 3)
    return False


def _dctx_drop(ctx, written):
    return frozenset(f for f in ctx if f[0] not in written and (len(f) < 3 or not isinstance(f[2], str) or f[2] not in written))


def _dwhile_ctx(test):
    out = set()
    def add(c):
        if c[0] == "and": add(c[1]); add(c[2])
        elif c[0] == "cmp" and c[2][0] == "reg":
            if c[1] == ">" and c[3] == _DZERO: out.add((c[2][1], "gt0"))
            elif c[1] == ">=" and c[3][0] == "num": out.add((c[2][1], "ge", c[3][1]))
    add(test)
    return frozenset(out)


def _dpos_guard(test, name):
    if test[0] == "and": return _dpos_guard(test[1], name) or _dpos_guard(test[2], name)
    return test[0] == "cmp" and test[1] == ">" and test[2] == ("reg", name) and test[3] == _DZERO


def _dis_nn(e, nn):
    k = e[0]
    if k == "num": return e[1] >= 0
    if k in ("len", "byte", "abs"): return True
    if k == "reg": return e[1] in nn
    if k == "bin" and e[1] in ("+", "*", "/"): return _dis_nn(e[2], nn) and _dis_nn(e[3], nn)
    if k == "bin" and e[1] == "%": return _dis_nn(e[2], nn)
    return False


def _dnonneg_regs(rows, param):
    regs = {y[1] for y in _dwalk(rows) if y[0] == "reg"}
    regs |= {y[1] for y in _dwalk(rows) if y[0] in ("range", "bytes", "both")}
    regs |= {y[2] for y in _dwalk(rows) if y[0] == "both"}
    nn = regs - ({param} if param else set())
    def check_expr(e, cur):
        if isinstance(e, list):
            for z in e: check_expr(z, cur)
            return
        if not isinstance(e, tuple): return
        if e[0] == "red":
            h = e[2]
            if h[0] == "range" and not _dis_nn(h[2], cur): cur.discard(h[1])
            check_expr(h, cur)
            check(e[3], cur, set())
            return
        for z in e[1:]:
            if isinstance(z, (tuple, list)): check_expr(z, cur)
    def check(stmts, cur, guarded):
        loc = set(guarded)
        for st in stmts:
            k = st[0]
            if k == "set":
                dst, op, val = st[1], st[2], st[3]
                if dst[0] == "tab": check_expr(dst[1], cur)
                check_expr(val, cur)
                if dst[0] == "reg":
                    nm = dst[1]
                    if not op and not _dis_nn(val, cur): cur.discard(nm)
                    elif op == "+" and not _dis_nn(val, cur): cur.discard(nm)
                    elif op == "-":
                        if nm in loc and val == _DONE: loc.discard(nm)
                        else: cur.discard(nm)
                    elif op in ("*", "/", "%", "min", "max") and not _dis_nn(val, cur): cur.discard(nm)
                    if op != "-": loc.discard(nm)
            elif k == "chain":
                check_expr(st[2], cur)
                if not _dis_nn(st[2], cur): cur -= set(st[1])
                loc -= set(st[1])
            elif k == "par":
                for val in st[2]: check_expr(val, cur)
                bad = {nm for nm, val in zip(st[1], st[2]) if not _dis_nn(val, cur)}
                cur -= bad
                loc -= set(st[1])
            elif k == "mmchain":
                for v in st[3]: check_expr(v, cur)
                if any(not _dis_nn(v, cur) for v in st[3]): cur.discard(st[1][1])
                loc.discard(st[1][1])
            elif k in ("return", "fold"):
                check_expr(st[-1], cur)
            elif k == "if":
                check_expr(st[1], cur)
                g = {nm for nm in cur if _dpos_guard(st[1], nm)}
                check(st[2], cur, loc | g)
                check(st[3], cur, loc)
                loc -= _dwrites(st[2]) | _dwrites(st[3])
            elif k == "while":
                check_expr(st[1], cur)
                g = {nm for nm in cur if _dpos_guard(st[1], nm)}
                check(st[2], cur, g)
                loc -= _dwrites(st[2])
            elif k == "for":
                h = st[1]
                if h[0] == "range":
                    check_expr(h[2], cur); check_expr(h[3], cur)
                    if not _dis_nn(h[2], cur): cur.discard(h[1])
                check(st[2], cur, set())
                loc -= _dwrites(st)
    while True:
        nxt = set(nn)
        check(rows, nxt, set())
        if nxt == nn: return frozenset(nn)
        nn = nxt


def _dexpr_always_first(e, nm):
    """True iff `e` unconditionally evaluates `nm` before any trap, branch, or short-circuit."""
    k = e[0]
    if k == "reg": return e[1] == nm
    if k in ("num", "len"): return False
    if k in ("neg", "abs", "not", "byte", "tab"): return _dexpr_always_first(e[1], nm)
    if k in ("bin", "cmp"):
        if _dexpr_always_first(e[2], nm): return True
        return not _dtraps(e[2]) and _dexpr_always_first(e[3], nm)
    if k in ("and", "or"): return _dexpr_always_first(e[1], nm)
    if k == "cond": return _dexpr_always_first(e[1], nm)
    return False


def _dstmt_always_first(st, nm):
    k = st[0]
    if k == "return": return _dexpr_always_first(st[1], nm)
    if k == "if": return _dexpr_always_first(st[1], nm)
    if k == "set":
        if st[1][0] == "tab":
            if _dexpr_always_first(st[1][1], nm): return True
            return not _dtraps(st[1][1]) and _dexpr_always_first(st[3], nm)
        return _dexpr_always_first(st[3], nm)
    return False


def _dwhile_nn_ok(rows, nm):
    for st in rows:
        k = st[0]
        if k == "set" and st[1] == ("reg", nm):
            if st[2] in ("/", "%") and st[3][0] == "num" and st[3][1] > 0: continue
            if st[2] == "+" and st[3][0] == "num" and st[3][1] >= 0: continue
            return False
        if k == "if":
            if not (_dwhile_nn_ok(st[2], nm) and _dwhile_nn_ok(st[3], nm)): return False
        elif k in ("while", "for"):
            if not _dwhile_nn_ok(st[2], nm): return False
        elif k in ("par", "chain", "mmchain") and nm in _dwrites(st):
            return False
    return True


def _dis_atom(e):
    return e[0] in ("reg", "len", "byte", "tab")


class _DenseEmit:
    def __init__(self, task):
        self.task, self.param = task, "n" if task in NUMERIC else None
        self.rows = [_ds(x) for x in body(task)]

    def lists(self, rows, f, after=(), ctx=frozenset()):
        out, c = [], ctx
        for i, x in enumerate(rows):
            rest = list(rows[i + 1 :]) + list(after)
            if x[0] == "if": x = ("if", x[1], self.lists(x[2], f, rest, c), self.lists(x[3], f, rest, c))
            elif x[0] == "while": x = ("while", x[1], self.lists(x[2], f, [x] + rest, _dwhile_ctx(x[1])))
            elif x[0] == "for":
                ic = set()
                h = x[1]
                if h[0] == "range":
                    if h[3][0] == "reg": ic.add((h[1], "lt", h[3][1]))
                    elif h[3] == ("len",): ic.add((h[1], "lt_len"))
                    if h[2][0] == "num": ic.add((h[1], "ge", h[2][1]))
                x = ("for", h, self.lists(x[2], f, [("if", _DONE, x[2], [])] + rest, frozenset(ic)))
            out.append(x)
            c = _dctx_drop(c, _dwrites(x))
        return f(out, list(after), ctx)

    def alias(self):
        rows, param = self.rows, self.param
        if rows and rows[0][0] == "set" and rows[0][3] == ("len",) and not rows[0][2]:
            nm = rows[0][1][1]
            if nm not in _dwrites(rows[1:]): self.rows = rows = _dsub(rows[1:], ("reg", nm), ("len",))
        for i, x in enumerate(rows):
            if x[0] == "set" and x[3] == ("reg", param) and not x[2] and not _duses(rows[:i] + rows[i + 1 :], param):
                self.rows = _dsub(rows[:i] + rows[i + 1 :], x[1], ("reg", param)); return

    def clears(self):
        rows = self.rows
        for i, x in enumerate(rows):
            if x[0] == "set" and x[1] == ("tab", _DZERO) and not x[2] and x[3] == _DZERO and not any(y[0] == "set" and y[1][0] == "tab" for y in _dwalk(rows[:i])):
                self.rows = rows[:i] + rows[i + 1 :]; return self.clears()
            if x[0] == "for" and x[1][0] == "range" and x[1][2][0] == x[1][3][0] == "num" and x[2] == [("set", ("tab", ("reg", x[1][1])), "", _DZERO)]:
                lo_v, hi_v, inc, step = x[1][2][1], x[1][3][1], x[1][4], x[1][5]
                hi_excl = hi_v + (1 if inc else 0)
                if step > 0 and (lo_v >= hi_excl or (0 <= lo_v and hi_excl <= 257)):
                    before = [y for y in _dwalk(rows[:i]) if y[0] == "set" and y[1][0] == "tab"]
                    if all(y[1][1][0] == "num" and y[1][1][1] < lo_v for y in before):
                        self.rows = rows[:i] + rows[i + 1 :]; return self.clears()

    def bound(self, test, name):
        if test[0] != "cmp" or test[1] not in ("<", "<="): return None
        left, hi, shift = test[2], test[3], 0
        if left[0] == "bin" and left[1] == "+" and left[3][0] == "num": left, shift = left[2], left[3][1]
        if left != ("reg", name): return None
        inc = test[1] == "<="
        if shift:
            if hi == ("len",) and not inc and shift > 0:
                return (("bin", "-", hi, ("num", shift)), False)
            if hi[0] == "num" and shift > 0 and (not inc or hi[1] <= _DINT_MAX - shift):
                if inc and shift == 1 and hi[1] < _DINT_MAX: return (hi, False)
                lo_bound = -_DINT_MAX - 1
                if hi[1] - shift >= lo_bound and (not inc or hi[1] < _DINT_MAX):
                    return (("num", hi[1] - shift), inc)
            return None
        return (hi, inc)

    def counted(self, rows, after, ctx):
        i = 0
        while i < len(rows):
            x = rows[i]
            step = x[0] == "while" and x[2] and x[2][-1]
            if step and step[0] == "set" and step[1][0] == "reg" and step[2] == "+" and step[3][0] == "num":
                nm, inner = step[1][1], x[2][:-1]
                b = self.bound(x[1], nm)
                start = next((j for j in range(i - 1, -1, -1) if nm in _dwrites(rows[j])), None)
                if b and inner and start is not None and rows[start][0] == "set" and not rows[start][2]:
                    hi, inc = b
                    lo, moved, rest = rows[start][3], rows[start + 1 : i], rows[i + 1 :] + after
                    if nm not in _dwrites(inner) and _dpure(hi, _dwrites(inner)) and not _duses(moved, nm) and _dpure(lo, _dwrites(moved)) and not _dlive(rest, nm):
                        if x[1][2][0] == "bin":
                            sh = x[1][2][3][1]
                            if not (step[3][1] == 1 and sh > 0 and lo[0] == "num" and 0 <= lo[1] <= _DINT_MAX - sh):
                                i += 1; continue
                        if inc and hi[0] == "num" and hi[1] < _DINT_MAX:
                            hi, inc = ("num", hi[1] + 1), False
                        rows = rows[:start] + moved + [("for", ("range", nm, lo, hi, inc, step[3][1]), inner)] + rows[i + 1 :]
                        i = start + len(moved)
            i += 1
        return rows

    def split(self, c):
        if c[1][0] == "and":
            f, r = self.split(c[1])
            return f, ("and", r, c[2])
        return c[1], c[2]

    def search(self, rows, after, ctx):
        out, i, c = [], 0, ctx
        while i < len(rows):
            x = rows[i]
            if x[0] == "while" and x[1][0] == "and" and i and i + 1 < len(rows) and rows[i + 1][0] == "if" and len(x[2]) == 1 and x[2][0][0] == "set" and x[2][0][2:] == ("+", _DONE):
                j = x[2][0][1]
                first, cond = self.split(x[1])
                test, init = rows[i + 1], out[-1] if out else None
                if first[0] == "cmp" and first[1] == "<" and first[2] == j and test[1][0] == "cmp" and test[1][2] == j and test[1][3] == first[3] and test[1][1] == "==" and init and init[0] == "set" and init[1] == j and not init[2] and not test[3] and not _duses(test[2], j[1]) and not _dlive(rows[i + 2 :] + after, j[1]) and _dctx_ok(init[3], first[3], c):
                    out.pop()
                    red = ("red", "all", ("range", j[1], init[3], first[3], False, 1), [("fold", "all", cond)])
                    out.append(("if", red, test[2], []))
                    c = _dctx_drop(c, _dwrites(x) | _dwrites(test))
                    i += 2; continue
            out.append(x)
            c = _dctx_drop(c, _dwrites(x))
            i += 1
        return out

    def updates(self, rows, after, ctx):
        out = []
        for x in rows:
            if x[0] == "if" and len(x[2]) == 1 and not x[3] and x[2][0][0] == "set" and not x[2][0][2] and x[2][0][1][0] == "reg":
                v, e, c = x[2][0][1], x[2][0][3], x[1]
                guard = None
                if c[0] == "and": guard, c = c[1], c[2]
                if c[0] == "cmp" and {c[2], c[3]} == {v, e} and c[1] in ("<", "<=", ">", ">="):
                    op = "max" if (c[1][0] == ">") == (c[2] == e) else "min"
                    y = ("set", v, op, e)
                    x = ("if", guard, [y], []) if guard else y
            out.append(x)
        return out

    def absolute(self, rows, after, ctx):
        out = []
        for i, x in enumerate(rows):
            if x[0] == "if" and x[1][0] == "cmp" and x[1][1] == "<" and x[1][3] == _DZERO and len(x[2]) == 1:
                d, t = x[1][2], x[2][0]
                if len(x[3]) == 1 and t[0] == "set" and x[3][0] == ("set", t[1], "+", d) and t[2:] == ("-", d): x = ("set", t[1], "+", ("abs", d))
                elif t == ("return", ("neg", d)) and rows[i + 1 :] == [("return", d)]: out.append(("return", ("abs", d))); return out
            out.append(x)
        return out

    def choose(self, rows, after, ctx):
        out, i = [], 0
        while i < len(rows):
            x = rows[i]
            if x[0] == "if" and len(x[2]) == 1:
                t = x[2][0]
                if t[0] == "return" and not x[3] and i + 1 < len(rows) and rows[i + 1][0] == "return": out.append(("return", ("cond", x[1], t[1], rows[i + 1][1]))); i += 2; continue
                if len(x[3]) == 1 and t[0] == "set" and x[3][0][0] == "set" and x[3][0][1:3] == t[1:3] and t[1][0] == "reg": x = ("set", t[1], t[2], ("cond", x[1], t[3], x[3][0][3]))
            out.append(x); i += 1
        return out

    def join(self, rows, after, ctx):
        out = []
        for x in rows:
            if out and x[0] == "set" and out[-1][0] == "set" and x[1] == out[-1][1] and x[1][0] == "reg" and not out[-1][2]:
                if x[2] and x[2] not in ("max", "min") and not _duses(x[3], x[1][1]): out[-1] = ("set", x[1], "", ("bin", x[2], out[-1][3], x[3])); continue
            out.append(x)
        return out

    def forward(self, rows, after, ctx):
        i = 0
        while i + 1 < len(rows):
            x, y = rows[i], rows[i + 1]
            if x[0] == "set" and x[1][0] == "reg" and not x[2] and x[3][0] != "num":
                nm, rest = x[1][1], rows[i + 2 :] + after
                over = y[0] in ("while", "for") or (y[0] == "if" and _duses(y[2] + y[3], nm))
                if _duses(y, nm) == 1 and not over and (not _dtraps(x[3]) or _dstmt_always_first(y, nm)) and not (y[0] == "set" and y[1] == x[1] and y[2]) and (not _dlive(rest, nm) or (y[0] == "set" and y[1] == x[1])):
                    ny = _dsub(y, x[1], x[3]) if not (y[0] == "set" and y[1] == x[1]) else ("set", y[1], y[2], _dsub(y[3], x[1], x[3]))
                    rows = rows[:i] + [ny] + rows[i + 2 :]; i = max(i - 1, 0); continue
            i += 1
        return rows

    def chains_and_par(self, rows, after, ctx):
        out, i = [], 0
        while i < len(rows):
            x = rows[i]
            # Chained zero: b=0 d=0 -> b=d=0
            if x[0] == "set" and x[1][0] == "reg" and not x[2] and x[3] == _DZERO and i + 1 < len(rows):
                y = rows[i + 1]
                if y[0] == "set" and y[1][0] == "reg" and not y[2] and y[3] == _DZERO and y[1][1] != x[1][1]:
                    out.append(("chain", [x[1][1], y[1][1]], _DZERO)); i += 2; continue
            # Parallel shift eliminating single-use temp: t=E; a=b; b=t -> a,b=b,E
            if i + 2 < len(rows):
                a1, a2, a3 = rows[i], rows[i + 1], rows[i + 2]
                if a1[0] == "set" and a1[1][0] == "reg" and not a1[2] and a2[0] == "set" and a2[1][0] == "reg" and not a2[2] and a2[3][0] == "reg" and a3[0] == "set" and a3[1] == a2[3] and not a3[2] and a3[3] == a1[1]:
                    t_nm, dst, src = a1[1][1], a2[1][1], a2[3][1]
                    if len({t_nm, dst, src}) == 3 and not _dlive(rows[i + 3 :] + after, t_nm):
                        # Safe even when dst is read in a1[3] because parallel assign evaluates RHS before storing!
                        out.append(("par", [dst, src], [a2[3], a1[3]])); i += 3; continue
            # Parallel 2-assign: a=b; b=E (when E does not read a)
            if i + 1 < len(rows):
                a1, a2 = rows[i], rows[i + 1]
                if a1[0] == "set" and a1[1][0] == "reg" and not a1[2] and a1[3][0] == "reg" and a2[0] == "set" and a2[1] == a1[3] and not a2[2] and a1[1][1] != a1[3][1] and a1[1][1] not in _dreads(a2[3]):
                    out.append(("par", [a1[1][1], a1[3][1]], [a1[3], a2[3]])); i += 2; continue
            # Chained min/max updates: g min e1; g min e2 -> g min e1 min e2
            if x[0] == "set" and x[1][0] == "reg" and x[2] in ("min", "max") and i + 1 < len(rows) and rows[i + 1][0] == "set" and rows[i + 1][1:3] == x[1:3]:
                vals = [x[3]]
                j = i + 1
                while j < len(rows) and rows[j][0] == "set" and rows[j][1:3] == x[1:3]:
                    vals.append(rows[j][3]); j += 1
                out.append(("mmchain", x[1], x[2], vals)); i = j; continue
            out.append(x); i += 1
        return out

    def bytes(self, rows, after, ctx):
        out = []
        for x in rows:
            if x[0] == "for" and x[1][0] == "range" and x[1][2:] == (_DZERO, ("len",), False, 1):
                i = ("reg", x[1][1])
                if not _duses(_dsub(x[2], ("byte", i), _DZERO), i[1]):
                    nm = i[1]
                    x = ("for", ("bytes", nm), _dsub(x[2], ("byte", i), i))
                    f = x[2][0]
                    if f[0] == "set" and f[3] == i and not f[2] and f[1][1] not in _dwrites(x[2][1:]): x = ("for", ("bytes", nm), _dsub(x[2][1:], f[1], i))
                else:
                    f = x[2][0]
                    cnt = sum(y == ("byte", i) for y in _dwalk(x[2]))
                    if f[0] == "set" and f[3] == ("byte", i) and not f[2] and f[1][1] not in _dwrites(x[2][1:]): x = ("for", ("both", i[1], f[1][1]), _dsub(x[2][1:], ("byte", i), f[1]))
                    elif cnt > 1: x = ("for", ("both", i[1], i[1] + "*"), _dsub(x[2], ("byte", i), ("reg", i[1] + "*")))
            out.append(x)
        return out

    def tail(self, x):
        def go(rows):
            y = rows[-1]
            if y[0] == "for":
                r = go(y[2])
                return r and (r[0], r[1], rows[:-1] + [("for", y[1], r[2])])
            if y[0] == "if" and not y[3] and len(y[2]) == 1 and y[2][0][0] == "set" and y[2][0][2:] == ("+", _DONE):
                return y[2][0][1], "count", rows[:-1] + [("fold", "count", y[1])]
            if y[0] == "if" and not y[3]:
                r = go(y[2])
                return r and (r[0], r[1], rows[:-1] + [("if", y[1], r[2], [])])
            if y[0] == "set" and y[1][0] == "reg" and y[2] in ("+", "max"):
                kind = "sum" if y[2] == "+" else "max"
                return y[1], kind, rows[:-1] + [("fold", kind, y[3])]
        r = go([x])
        if not r: return None
        v = r[0][1]
        if _duses(r[2], v) or v in _dwrites(r[2]): return None
        def shape(rows): return rows[-1][0] == "fold" or (len(rows) == 1 and shape(rows[-1][2]))
        return (v, r[1], r[2][0]) if shape(r[2][0][2]) else None

    def folds(self, rows, after, ctx):
        for i, x in enumerate(rows):
            if x[0] != "for" or (i + 1 >= len(rows) and after): continue
            kind = self.tail(x)
            if not kind: continue
            v, how, made = kind
            start = next((j for j in range(i - 1, -1, -1) if v in _dwrites(rows[j])), None)
            if start is None or rows[start][0] != "set" or rows[start][2] or rows[start][3][0] != "num": continue
            base = rows[start][3]
            if _duses(rows[start + 1 : i], v) or i + 1 >= len(rows) or (how == "max" and base != _DZERO): continue
            y, rest = rows[i + 1], rows[i + 2 :] + after
            if _duses(y, v) != 1 or _dlive(rest, v) or y[0] in ("while", "for") or (y[0] == "if" and _duses(y[2] + y[3], v)): continue
            others = _dwrites(x[2]) - {v}
            if y[0] == "return" and set(_dreads(y[1])) & others:
                order = [r for r in _dreads(y[1]) if r in others or r == v]
                if order[0] != v: continue
            red = ("red", how, made[1], made[2])
            val = red if base == _DZERO else ("bin", "+", base, red)
            rows = rows[:start] + rows[start + 1 : i] + [_dsub(y, ("reg", v), val)] + rows[i + 2 :]
            return self.folds(rows, after, ctx)
        return rows

    def negate(self, c):
        if c[0] == "cmp": return ("cmp", _DFLIP[c[1]], c[2], c[3])
        if c[0] in ("and", "or"):
            a, b = self.negate(c[1]), self.negate(c[2])
            return a and b and ("or" if c[0] == "and" else "and", a, b)
        if c[0] == "red" and c[1] in ("all", "any"):
            a = self.negate(c[3][-1][2])
            nk = "any" if c[1] == "all" else "all"
            return a and ("red", nk, c[2], c[3][:-1] + [("fold", nk, a)])
        return None

    def verdict(self, rows, after, ctx):
        if len(rows) > 1 and rows[-1][0] == "return" and rows[-2][0] == "for" and rows[-1][1] in (_DZERO, _DONE):
            end, x = rows[-1][1], rows[-2]
            f = x[2][-1]
            if f[0] == "if" and not f[3] and len(f[2]) == 1 and f[2][0] == ("return", _DONE if end == _DZERO else _DZERO):
                kind = "any" if end == _DZERO else "all"
                cond = f[1] if kind == "any" else self.negate(f[1])
                if cond: return rows[:-2] + [("return", ("red", kind, x[1], x[2][:-1] + [("fold", kind, cond)]))]
        return rows

    def fresh(self):
        for i, x in enumerate(self.rows):
            if x[0] == "set" and x[1][0] == "reg" and x[3] == _DZERO and not x[2]:
                nm = x[1][1]
                if nm in _dwrites(self.rows[:i]) and not nm.endswith("'"):
                    new = ("reg", nm + "'")
                    rest = _dswap(self.rows[i:], lambda y: new if y == x[1] else ((y[0], new[1], *y[2:]) if y[0] in ("range", "bytes", "both") and y[1] == nm else y))
                    self.rows = self.rows[:i] + rest; return self.fresh()

    def zeros(self):
        seen, out = {self.param}, []
        for x in self.rows:
            if x[0] == "set" and x[1][0] == "reg" and x[3] == _DZERO and not x[2] and x[1][1] not in seen: seen.add(x[1][1]); continue
            seen |= _dwrites(x); out.append(x)
        self.rows = out

    def in_sugar(self, node):
        if isinstance(node, list): return [self.in_sugar(x) for x in node]
        if not isinstance(node, tuple): return node
        # Top-down for `or`/`and` so full chains flatten before recursing!
        if node[0] == "or":
            items, tgt, ok = [], None, True
            def flat_or(n):
                nonlocal tgt, ok
                if n[0] == "or": flat_or(n[1]); flat_or(n[2])
                elif n[0] == "cmp" and n[1] == "==" and n[3][0] == "num":
                    if tgt is None: tgt = n[2]
                    elif tgt != n[2]: ok = False
                    if n[3][1] not in items: items.append(n[3][1])
                else: ok = False
            flat_or(node)
            if ok and tgt is not None and len(items) >= 3 and not _dtraps(tgt):
                return ("inset", self.in_sugar(tgt), tuple(items))
        if node[0] == "and":
            parts = []
            def flat_and(n):
                if n[0] == "and": flat_and(n[1]); flat_and(n[2])
                else: parts.append(n)
            flat_and(node)
            out_p, i = [], 0
            while i < len(parts):
                if i + 1 < len(parts) and parts[i][0] == "cmp" and parts[i + 1][0] == "cmp" and parts[i][1] == ">=" and parts[i + 1][1] in ("<=", "<") and parts[i][2] == parts[i + 1][2] and not _dtraps(parts[i][2]):
                    out_p.append(("inrange", self.in_sugar(parts[i][2]), self.in_sugar(parts[i][3]), self.in_sugar(parts[i + 1][3]), parts[i + 1][1] == "<="))
                    i += 2; continue
                out_p.append(self.in_sugar(parts[i])); i += 1
            res = out_p[0]
            for p in out_p[1:]: res = ("and", res, p)
            return res
        return tuple(self.in_sugar(y) if isinstance(y, (tuple, list)) else y for y in node)

    def red_bytes(self, node):
        if isinstance(node, list): return [self.red_bytes(x) for x in node]
        if not isinstance(node, tuple): return node
        if node[0] == "red" and node[2][0] == "range" and node[2][2:] == (_DZERO, ("len",), False, 1):
            i = ("reg", node[2][1])
            body_r = [self.red_bytes(x) for x in node[3]]
            f = body_r[0]
            if f[0] == "set" and f[3] == ("byte", i) and not f[2] and f[1][0] == "reg" and f[1][1] != i[1] and f[1][1] not in _dwrites(body_r[1:]):
                return ("red", node[1], ("both", i[1], f[1][1]), _dsub(body_r[1:], ("byte", i), f[1]))
            return ("red", node[1], node[2], body_r)
        return tuple(self.red_bytes(y) if isinstance(y, (tuple, list)) else y for y in node)

    def truthy(self):
        base_nn = _dnonneg_regs(self.rows, self.param)
        def tb(e, nn):
            k = e[0]
            if k in ("and", "or"): return (k, tb(e[1], nn), tb(e[2], nn))
            if k == "cmp":
                op, l, r = e[1], e[2], e[3]
                if op == "==" and r == _DZERO and _dis_atom(l): return ("not", tv(l, nn))
                if op == "!=" and r == _DZERO and _dis_atom(l): return tv(l, nn)
                if op == ">" and r == _DZERO and _dis_atom(l) and _dis_nn(l, nn): return tv(l, nn)
                if op == "==" and r == _DONE and l[0] == "bin" and l[1] == "%" and l[3] == ("num", 2) and _dis_nn(l[2], nn):
                    return ("bin", "%", tv(l[2], nn), ("num", 2))
            return tv(e, nn)
        def tv(e, nn):
            k = e[0]
            if k == "cond":
                c, a, b = e[1], tv(e[2], nn), tv(e[3], nn)
                if c[0] == "cmp" and c[1] == "==" and c[3] == _DZERO and _dis_atom(c[2]):
                    return ("cond", tv(c[2], nn), b, a)
                return ("cond", tb(c, nn), a, b)
            if k == "red":
                h = e[2]
                inn = set(nn)
                if h[0] in ("bytes", "both"): inn.add(h[1])
                if h[0] == "both": inn.add(h[2])
                elif h[0] == "range" and _dis_nn(h[2], nn): inn.add(h[1])
                return ("red", e[1], h, tr(e[3], frozenset(inn)))
            if k in ("num", "reg", "len"): return e
            if k in ("byte", "tab", "neg", "abs", "not"): return (k, tv(e[1], nn))
            if k in ("bin", "cmp", "and", "or"): return (k, e[1], tv(e[2], nn), tv(e[3], nn)) if k in ("bin", "cmp") else (k, tv(e[1], nn), tv(e[2], nn))
            if k == "inrange": return ("inrange", tv(e[1], nn), tv(e[2], nn), tv(e[3], nn), e[4])
            if k == "inset": return ("inset", tv(e[1], nn), e[2])
            return e
        def tr(rows, nn):
            out = []
            for st in rows:
                k = st[0]
                if k == "if": out.append(("if", tb(st[1], nn), tr(st[2], nn), tr(st[3], nn)))
                elif k == "while":
                    inn = set(nn)
                    def add_pos(c):
                        if c[0] == "and": add_pos(c[1]); add_pos(c[2])
                        elif c[0] == "cmp" and c[1] == ">" and c[2][0] == "reg" and c[3] == _DZERO:
                            if _dwhile_nn_ok(st[2], c[2][1]): inn.add(c[2][1])
                    add_pos(st[1])
                    out.append(("while", tb(st[1], nn), tr(st[2], frozenset(inn))))
                elif k == "for":
                    h = st[1]
                    inn = set(nn)
                    if h[0] in ("bytes", "both"): inn.add(h[1])
                    if h[0] == "both": inn.add(h[2])
                    elif h[0] == "range" and _dis_nn(h[2], nn): inn.add(h[1])
                    out.append(("for", h, tr(st[2], frozenset(inn))))
                elif k == "fold":
                    out.append(("fold", st[1], tb(st[2], nn) if st[1] in ("all", "any", "count") else tv(st[2], nn)))
                elif k == "return": out.append(("return", tv(st[1], nn)))
                elif k == "set": out.append(("set", st[1], st[2], tv(st[3], nn)))
                elif k == "par": out.append(("par", st[1], [tv(v, nn) for v in st[2]]))
                elif k == "mmchain": out.append(("mmchain", st[1], st[2], [tv(v, nn) for v in st[3]]))
                else: out.append(st)
            return out
        self.rows = tr(self.rows, base_nn)

    def run(self):
        self.rows = [x for x in self.rows if x[0] != "table"]
        self.alias()
        L = lambda f: setattr(self, "rows", self.lists(self.rows, f))
        L(self.updates); L(self.absolute); L(self.counted); L(self.search); L(self.counted)
        self.clears()
        L(self.verdict); L(self.bytes); self.rows = self.red_bytes(self.rows); L(self.choose); L(self.join); L(self.forward); L(self.updates); L(self.folds); L(self.choose)
        self.fresh(); self.zeros()
        L(self.chains_and_par)
        self.rows = self.in_sugar(self.rows)
        self.truthy()
        return self.rows


_DPREC = {"cond": 0, "or": 1, "and": 2, "cmp": 3, "inrange": 3, "inset": 3}


class _DenseText:
    def __init__(self, e, rows):
        self.names, self.last, self.rows = ({e.param: "a"} if e.param else {}), None, rows

    def reg(self, nm):
        if nm not in self.names: self.names[nm] = next(c for c in "abcdefghijklmnopqruvwxyz" if c not in self.names.values())
        return self.names[nm]

    def level(self, e):
        if e[0] == "bin": return 4 if e[1] in "+-" else 5
        if e[0] == "num" and e[1] < 0 or e[0] in ("neg", "not"): return 6
        return _DPREC.get(e[0], 9)

    def x(self, e, above=0):
        t = self.raw(e)
        return f"({t})" if self.level(e) < above or (e[0] == "red" and above) else t

    def raw(self, e):
        k = e[0]
        if k == "num": return str(e[1])
        if k == "reg": return self.reg(e[1])
        if k == "len": return "#"
        if k in ("byte", "tab"):
            i, head = e[1], ("s" if k == "byte" else "t")
            if i[0] == "reg": return f"{head} {self.reg(i[1])}"
            if i[0] == "num" and i[1] >= 0: return f"{head} {i[1]}"
            return f"{head}[{self.x(i)}]"
        if k == "neg": return "-" + self.x(e[1], 6)
        if k == "not": return "!" + self.x(e[1], 6)
        if k == "abs":
            return f"abs({self.x(e[1])})" if e[1][0] == "red" else f"abs {self.x(e[1], 4)}"
        if k == "cond": return f"{self.x(e[1], 1)}?{self.x(e[2])}:{self.x(e[3])}"
        if k == "inrange": return f"{self.x(e[1], 4)} in {self.x(e[2], 4)}{' to ' if e[4] else '..'}{self.x(e[3], 4)}"
        if k == "inset": return f"{self.x(e[1], 4)} in " + " ".join(str(z) for z in e[2])
        if k in ("or", "and"):
            p = self.level(e)
            a = self.x(e[1], p)
            b = self.x(e[2], p + 1)
            return f"{a} {k}{'' if b[0] == '(' else ' '}{b}"
        if k in ("cmp", "bin"):
            op, l, r = e[1], e[2], e[3]; p = self.level(e)
            return self.x(l, p) + op + self.x(r, p + 1)
        if k == "red": return e[1] + " " + self.head(e[2]) + self.links(e[3])
        raise ValueError(e)

    def head(self, h):
        nm = self.reg(h[1])
        if h[0] == "bytes": return f"{nm} s"
        if h[0] == "both": return f"{nm} {self.reg(h[2])} s"
        _, _, lo, hi, inc, step = h
        if not inc and lo == _DZERO: txt = f"{nm} {self.x(hi, 4)}"
        elif inc and lo == _DZERO: txt = f"{nm} to {self.x(hi, 4)}"
        else: txt = f"{nm} {self.x(lo, 4)}{' to ' if inc else '..'}{self.x(hi, 4)}"
        return txt + (f" by {step}" if step != 1 else "")

    def links(self, rows):
        if len(rows) == 1 and rows[0][0] == "for": return " for " + self.head(rows[0][1]) + self.links(rows[0][2])
        if len(rows) == 1 and rows[0][0] == "if": return " if " + self.x(rows[0][1]) + self.links(rows[0][2])
        out = [self.statement(r) for r in rows[:-1]]
        return ":" + _dended(out, self.x(rows[-1][2]))

    def inner(self, rows):
        out = [self.statement(r) for r in rows]
        return " " + out[0] if len(out) == 1 else ":" + _dglue(out) + ";"

    def dangling(self, n):
        return (n[0] == "if" and not n[3]) or (n[0] in ("while", "for") and len(n[2]) == 1 and self.dangling(n[2][0]))

    def statement(self, n):
        k = n[0]
        if k == "return": v = self.x(n[1]); return "ret" + ("" if v[0] in "(-" else " ") + v
        if k == "while": return f"while {self.x(n[1])}{self.inner(n[2])}"
        if k == "for": return f"for {self.head(n[1])}{self.inner(n[2])}"
        if k == "if":
            then = f"if {self.x(n[1])}{self.inner(n[2])}"
            if not n[3]: return then
            if self.dangling(n[2][-1]): return f"if {self.x(n[1])}:{self.inner(n[2])[1:].removesuffix(';')};else{self.inner(n[3])}"
            return f"{then.removesuffix(';')} else{self.inner(n[3])}"
        if k == "chain":
            self.last = self.reg(n[1][-1])
            return "=".join(self.reg(z) for z in n[1]) + "=" + self.x(n[2])
        if k == "par":
            self.last = self.reg(n[1][-1])
            return ",".join(self.reg(z) for z in n[1]) + "=" + ",".join(self.x(z) for z in n[2])
        if k == "mmchain":
            head = self.reg(n[1][1]); self.last = head
            return head + "".join(f" {n[2]} {self.x(z)}" for z in n[3])
        _, place, op, value = n
        head = self.reg(place[1]) if place[0] == "reg" else self.raw(place)
        if place[0] == "reg": self.last = head
        v = self.x(value)
        if op in ("+", "-") and value == _DONE: return f"{head}{op}{op}"
        if op in ("max", "min"): return f"{head} {op} {v}"
        return f"{head}{op}={v}"

    def line(self, name):
        out = [self.statement(r) for r in self.rows[:-1]]
        end = self.rows[-1]; v = self.x(end[1])
        if end[1][0] == "reg" and v == self.last: return name + " " + _dglue(out).rstrip(";")
        return name + " " + _dended(out, v)


def _dglue(rows):
    text = ""
    for r in rows:
        if text and not text.endswith(";"): text += ";" if r[0] == "-" else " "
        text += r
    return text


def _dended(rows, value):
    text = _dglue(rows).rstrip(";")
    return text + (";" if value[0] in "-(" else " ") * bool(text) + value


class ShortKernel:
    """Emit one task in Omega 1.6's `short s, t[257] { ... }` surface."""

    def __init__(self, task):
        self.task = task

    def generate(self, i):
        e = _DenseEmit(self.task)
        return _DenseText(e, e.run()).line(f"q{i}")


@cache
def short_kernels():
    return {task: ShortKernel(task).generate(i) for i, task in enumerate(TASKS)}


SHORT_PREFIX = """target x86linux
omi
om2
short s, t[257] {
"""

SHORT_DRIVER = """}

fn parse(s: view uchar *) -> long {
  let v = long(0);
  let sgn = long(0);
  let i = ulong(0);
  let n = len(s);
  if n > 0 && long(s[0]) == 45 {
    sgn = 1;
    i = 1;
  }
  while i < n {
    let d = long(s[i]) - 48;
    if sgn != 0 {
      v = v * 10 - d;
    } else {
      v = v * 10 + d;
    }
    i = i + 1;
  }
  return v;
}

fn parse_sel(s: view uchar *) -> long {
  let n = len(s);
  if n == 0 {
    return -1;
  }
  let v = long(0);
  let i = ulong(0);
  while i < n {
    let c = long(s[i]);
    if c < 48 || c > 57 {
      return -1;
    }
    v = v * 10 + (c - 48);
    if v >= 96 {
      return -1;
    }
    i = i + 1;
  }
  return v;
}

fn line(outb: edit uchar *, p: ulong, v: long) -> ulong {
  if v < 0 {
    outb[p] = 45;
    p = p + 1;
  }
  let e = p;
  let x = v / 10;
  while x != 0 {
    e = e + 1;
    x = x / 10;
  }
  x = v;
  let q = e;
  while true {
    let d = x % 10;
    if d < 0 {
      d = -d;
    }
    outb[q] = uchar(d + 48);
    x = x / 10;
    if x == 0 {
      break;
    }
    q = q - 1;
  }
  outb[e + 1] = 10;
  return e + 2;
}

fn flush(outb: view uchar *, p: ulong) -> ulong {
  let w = ulong(0);
  while w < p {
    let r = write(1, outb, w, p - w);
    if r <= 0 {
      exit(3);
    }
    w = w + ulong(r);
  }
  return 0;
}

PICK
fn main() -> int {
  let c = ulong(argcnt());
  if c < 2 {
    return 2;
  }
  let outb = new [uchar; 1792](0);
  let k = parse_sel(argview(1));
  if k < 0 || k >= 96 {
    return 2;
  }
  let p = ulong(0);
  let i = ulong(2);
  while i < c {
    p = line(outb, p, pick(k, argview(i)));
    if p > 1760 {
      p = flush(outb, p);
    }
    i = i + 1;
  }
  p = flush(outb, p);
  return 0;
}
"""


def _numeric_cond(tasks):
    idx = [i for i, t in enumerate(tasks) if t in NUMERIC]
    parts = []
    i = 0
    while i < len(idx):
        lo = hi = idx[i]
        while i + 1 < len(idx) and idx[i + 1] == hi + 1:
            hi = idx[i + 1]
            i += 1
        if lo == hi:
            parts.append(f"k == {lo}")
        elif lo == 0:
            parts.append(f"k <= {hi}")
        else:
            parts.append(f"(k >= {lo} && k <= {hi})")
        i += 1
    return " || ".join(parts) if parts else "false"


def short_binary_dispatch():
    tasks = list(TASKS)
    lines = [
        "fn pick(k: long, s: view uchar *) -> long {",
        "  let n = long(0);",
        f"  if {_numeric_cond(tasks)} {{",
        "    n = parse(s);",
        "  }",
        "  match k",
    ]
    for i, t in enumerate(tasks):
        lines += [f"  case {i}", f"    return q{i}({'n' if t in NUMERIC else '0'}, s);"]
    lines += ["  else", "    exit(2);", "  end", "}"]
    return "\n".join(lines) + "\n"


PREFIX = """target x86linux
om2
global outb uchar 4096
"""
DRIVER = """
fn parse s view uchar * to long
v = long 0
g = long 1
i = long 0
while lt i long len s
c = long get s i
if eq c 45
g = neg g
else
v = add mul v 10 sub c 48
end
i = add i 1
end
ret mul g v
end

fn line p ulong v long to ulong
if lt v 0
put outb p 45
p = add p 1
end
e = p
x = div v 10
while ne x 0
e = add e 1
x = div x 10
end
x = v
q = e
while true
d = rem x 10
if lt d 0
d = neg d
end
put outb q uchar add d 48
x = div x 10
if eq x 0
break
end
q = sub q 1
end
put outb add e 1 10
ret add e 2
end

fn flush p ulong to ulong
w = ulong 0
while lt w p
r = write 1 outb w sub p w
if le r 0
exit 3
end
w = add w ulong r
end
ret 0
end

PICK
fn main to int
c = ulong argcnt
if lt c 2
ret 2
end
buf = new uchar 4096 0
m = argread 1 buf 0 4096
k = parse part buf 0 ulong m
p = ulong 0
i = ulong 2
while lt i c
m = argread i buf 0 4096
if lt m 0
ret 2
end
p = line p pick k part buf 0 ulong m
if gt p 4000
p = flush p
end
i = add i 1
end
p = flush p
ret 0
end
"""


def dispatch():
    """One test per program, in manifest order, as the C driver does."""
    lines = ["fn pick k long s view uchar * to long"]
    for i, t in enumerate(TASKS):
        arg = "parse s" if t in NUMERIC else "s"
        lines += [f"if eq k {i}", f"ret q{i} {arg}", "end"]
    lines += ["exit 2", "end"]
    return "\n".join(lines) + "\n"


def _binary_branches(low, high, tasks):
    if high - low <= 3:
        lines = []
        for i in range(low, high):
            arg = "parse s" if tasks[i] in NUMERIC else "s"
            lines += [f"if eq k {i}", f"ret q{i} {arg}", "end"]
        return lines
    mid = (low + high) // 2
    return [
        f"if lt k {mid}",
        *_binary_branches(low, mid, tasks),
        "else",
        *_binary_branches(mid, high, tasks),
        "end",
    ]


def binary_dispatch(low=0, high=None):
    """Search the program number in halves, matching short.py dispatch()."""
    tasks = list(TASKS)
    if high is None:
        high = len(tasks)
    lines = ["fn pick k long s view uchar * to long", *_binary_branches(low, high, tasks), "exit 2", "end"]
    return "\n".join(lines) + "\n"


def source(edition=None):
    # Editions 5 to 8: linear OM-2. Editions 9 to 12: binary-search OM-2. Later: Omega 1.6 short blocks.
    if edition is None or edition >= OMEGA_SHORT:
        return (
            SHORT_PREFIX
            + "\n".join(short_kernels().values())
            + "\n"
            + SHORT_DRIVER.replace("PICK", short_binary_dispatch())
        )
    pick = binary_dispatch() if edition >= OMEGA_UPDATE else dispatch()
    driver = indent(DRIVER.replace("PICK", pick))
    return PREFIX + "\n" + "\n\n".join(kernels(edition).values()) + "\n" + driver


def build(folder, edition=None):
    """Compile with the pinned x86-64 Linux compiler for the edition after checking its digest."""
    if not os.environ.get("OMEGA_ROOT"):
        raise ValueError("set OMEGA_ROOT to the compiler described in edition9.md")
    root = Path(os.environ["OMEGA_ROOT"]).resolve(strict=True)
    if edition is None or edition >= OMEGA_SHORT:
        candidates = [root / "seed/out/omc-x86_64", root / "omc"]
        compiler = next((p for p in candidates if p.is_file()), candidates[0])
        if sha256(compiler.read_bytes()).hexdigest() != SHORT_COMPILER:
            raise ValueError(f"expected omc from Omega {SHORT_VERSION}")
        version = SHORT_VERSION
        label = LABEL
    elif edition >= OMEGA_LATEST:
        candidates = [root / "seed/out/omc-x86_64", root / "omc"]
        compiler = next((p for p in candidates if p.is_file()), candidates[0])
        if sha256(compiler.read_bytes()).hexdigest() != LATEST_COMPILER:
            raise ValueError(f"expected omc from Omega {LATEST_VERSION}")
        version = LATEST_VERSION
        label = f"Omega {version} (native, OM-2)"
    elif edition >= OMEGA_UPDATE:
        candidates = [root / "seed/out/omc-x86_64", root / "omc"]
        compiler = next((p for p in candidates if p.is_file()), candidates[0])
        if sha256(compiler.read_bytes()).hexdigest() != NEXT_COMPILER:
            raise ValueError(f"expected omc from Omega {NEXT_VERSION}")
        version = NEXT_VERSION
        label = f"Omega {version} (native, OM-2)"
    else:
        compiler = root / "omc"
        if sha256(compiler.read_bytes()).hexdigest() != COMPILER:
            raise ValueError(f"expected omc from Omega {VERSION}")
        version = VERSION
        label = f"Omega {version} (native, OM-2)"
    code = (folder / "Suite.om").read_bytes()
    image = build_cost.invoke(
        [compiler], input=code, stdout=subprocess.PIPE, check=True, timeout=120
    )
    (folder / "suite").write_bytes(image.stdout)
    (folder / "suite").chmod(0o755)
    return label


if __name__ == "__main__":
    print(build(Path.cwd()))
