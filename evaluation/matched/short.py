"""Emit the shared programs as Metal dense short procedures with a buffered driver.

Each tree becomes tuples, passes through the rewrites below and is printed on one line. A rewrite
applies to every tree that has its shape, with the conditions under which it keeps the meaning.
Algorithms, loop order and early exits stay as they are in the shared tree. No rewrite knows a task.
"""

import ast
from functools import cache

from .cases import NUMERIC, TASKS
from .emit import body

HEAD = """task {
  buf out[4096];
  short s, t[257] {
"""
# One write per launch. The buffer holds every line of the largest fixture,
# and the flush keeps a longer argument list correct.
MAIN = """  }

  proc main() {
    let k = parse64(arg(1));
    var o = 0;
    var i = 2;
    while i < argc() {
      let x = arg(i);
      o = putnum(out, o, match k {
@      });
      out[o] = 10;
      o += 1;
      if o > len(out) - 32 {
        write(1, out, 0, o);
        o = 0;
      }
      i += 1;
    }
    write(1, out, 0, o);
    return 0;
  }
}
"""

BIN = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.FloorDiv: "/", ast.Mod: "%"}
CMP = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.Gt: ">", ast.LtE: "<=", ast.GtE: ">="}
FLIP = {"==": "!=", "!=": "==", "<": ">=", ">": "<=", "<=": ">", ">=": "<"}
ZERO, ONE = ("num", 0), ("num", 1)


# ---- the tree in tuple form
def E(e):
    if isinstance(e, ast.Constant):
        return ("num", e.value)
    if isinstance(e, ast.Name):
        return ("reg", e.id)
    if isinstance(e, ast.Call):
        return ("len",)
    if isinstance(e, ast.Subscript):
        return ("byte" if e.value.id == "s" else "tab", E(e.slice))
    if isinstance(e, ast.UnaryOp):
        v = E(e.operand)
        return ("num", -v[1]) if v[0] == "num" else ("neg", v)
    if isinstance(e, ast.BinOp):
        op, l, r = BIN[type(e.op)], E(e.left), E(e.right)
        return (
            ("neg", r)
            if op == "-" and l == ZERO and r[0] != "num"
            else ("num", -r[1]) if op == "-" and l == ZERO else ("bin", op, l, r)
        )
    if isinstance(e, ast.Compare):
        return ("cmp", CMP[type(e.ops[0])], E(e.left), E(e.comparators[0]))
    if isinstance(e, ast.BoolOp):
        k, out = ("and" if isinstance(e.op, ast.And) else "or"), E(e.values[0])
        for v in e.values[1:]:
            out = (k, out, E(v))
        return out
    raise ValueError(ast.dump(e))


def S(n):
    if isinstance(n, ast.Return):
        return ("return", E(n.value))
    if isinstance(n, ast.While):
        return ("while", E(n.test), [S(x) for x in n.body])
    if isinstance(n, ast.If):
        return ("if", E(n.test), [S(x) for x in n.body], [S(x) for x in n.orelse])
    if isinstance(n, ast.AugAssign):
        return ("set", E(n.target), BIN[type(n.op)], E(n.value))
    t = n.targets[0]
    if isinstance(t, ast.Name) and t.id == "table":
        return ("table",)
    p = E(t)
    v = E(n.value)
    if v[0] == "bin" and v[2] == p and v[1] in "+-*/%":
        return ("set", p, v[1], v[3])
    return ("set", p, "", v)


# ---- walks. A node is a tuple; statement lists are lists.
def parts(x):
    if isinstance(x, list):
        yield from x
    elif isinstance(x, tuple):
        for y in x[1:]:
            if isinstance(y, (tuple, list)):
                yield y


def walk(x):
    if isinstance(x, tuple):
        yield x
    for y in parts(x):
        yield from walk(y)


def swap(x, f):
    """Rebuild a node bottom up."""
    if isinstance(x, list):
        return [swap(y, f) for y in x]
    if not isinstance(x, tuple):
        return x
    return f(tuple(swap(y, f) if isinstance(y, (tuple, list)) else y for y in x))


def sub(x, old, new):
    return swap(x, lambda y: new if y == old else y)


def writes(x):
    out = set()
    for y in walk(x):
        if y[0] == "set":
            out.add(y[1][1] if y[1][0] == "reg" else "table[]")
        if y[0] in ("range", "bytes", "both"):
            out.add(y[1])
        if y[0] == "both":
            out.add(y[2])
    return out


def reads(x):
    """Every register mention, and table[] for a table read."""
    out = []
    for y in walk(x):
        if y[0] == "reg":
            out.append(y[1])
        if y[0] == "tab":
            out.append("table[]")
    # A plain store `x=e` mentions x without reading it.
    for y in walk(x):
        if y[0] == "set" and y[1][0] == "reg" and not y[2]:
            out.remove(y[1][1])
        if y[0] == "set" and y[1][0] == "tab" and not y[2]:
            out.remove("table[]")
    return out


def uses(x, name):
    return reads(x).count(name)


def pure(e, changed):
    """The value of e does not depend on anything in `changed`."""
    return not (set(reads(e)) & changed)


def flow(x, name):
    """ "read" if name can be read first in x, "write" if x surely writes it first, else None."""
    k = x[0]
    if k == "set":
        if uses(x[3], name) or x[1][0] == "tab" and uses(x[1][1], name):
            return "read"
        if x[1] == ("reg", name):
            return "read" if x[2] else "write"
        return None
    if k in ("return", "fold"):
        return "read" if uses(x[-1], name) else None
    if k == "if":
        if uses(x[1], name):
            return "read"
        a, b = through(x[2], name), through(x[3], name)
        return "read" if "read" in (a, b) else "write" if a == b == "write" else None
    if k == "while":
        return "read" if uses(x[1], name) or through(x[2], name) == "read" else None
    if k == "for":
        h = x[1]
        if h[0] == "range" and uses(list(h[2:4]), name):
            return "read"
        if name in h[1 : 3 if h[0] == "both" else 2]:
            return "write"
        return "read" if through(x[2], name) == "read" else None
    raise ValueError(k)


def through(rows, name):
    for x in rows:
        r = flow(x, name)
        if r or x[0] == "return":
            return r or "write"
    return None


def live(rest, name):
    return through(rest, name) == "read"


class Emit:
    def __init__(self, task):
        self.task, self.param = task, "n" if task in NUMERIC else None
        self.rows = [S(x) for x in body(task)]

    # ---- rewrites on statement lists. `after` is everything that can run later.
    def lists(self, rows, f, after=()):
        """Apply f to each statement list, innermost first."""
        out = []
        for i, x in enumerate(rows):
            rest = list(rows[i + 1 :]) + list(after)
            if x[0] == "if":
                x = ("if", x[1], self.lists(x[2], f, rest), self.lists(x[3], f, rest))
            elif x[0] == "while":
                x = ("while", x[1], self.lists(x[2], f, [x] + rest))
            elif x[0] == "for":
                x = ("for", x[1], self.lists(x[2], f, [("if", ONE, x[2], [])] + rest))
            out.append(x)
        return f(out, list(after))

    def alias(self):
        """A register bound once to a parameter, the length or a constant size is that value."""
        rows, param = self.rows, self.param
        if rows[0][0] == "set" and rows[0][3] == ("len",) and not rows[0][2]:
            name = rows[0][1][1]
            if name not in writes(rows[1:]):
                self.rows = rows = sub(rows[1:], ("reg", name), ("len",))
        # x=n where n is not read again: x takes the parameter's register.
        for i, x in enumerate(rows):
            if (
                x[0] == "set"
                and x[3] == ("reg", param)
                and not x[2]
                and not uses(rows[:i] + rows[i + 1 :], param)
            ):
                self.rows = sub(rows[:i] + rows[i + 1 :], x[1], ("reg", param))
                return

    def clears(self):
        """The table is zero at entry, so zeroing a constant range before any other write there is dead."""
        rows = self.rows
        for i, x in enumerate(rows):
            if (
                x[0] == "for"
                and x[1][0] == "range"
                and x[1][2][0] == x[1][3][0] == "num"
                and x[2] == [("set", ("tab", ("reg", x[1][1])), "", ZERO)]
            ):
                before = [y for y in walk(rows[:i]) if y[0] == "set" and y[1][0] == "tab"]
                # An earlier store to a slot below the range survives.
                if all(
                    y[1][1][0] == "num" and x[1][2][0] == "num" and y[1][1][1] < x[1][2][1] for y in before
                ):
                    self.rows = rows[:i] + rows[i + 1 :]
                    return self.clears()

    def counted(self, rows, after):
        """i=lo ... while i<hi {... i+=k} with nothing else writing i."""
        i = 0
        while i < len(rows):
            x = rows[i]
            step = x[0] == "while" and x[2] and x[2][-1]
            if step and step[0] == "set" and step[1][0] == "reg" and step[2] == "+" and step[3][0] == "num":
                name, inner = step[1][1], x[2][:-1]
                hi = self.bound(x[1], name)
                start = next((j for j in range(i - 1, -1, -1) if name in writes(rows[j])), None)
                if hi and inner and start is not None and rows[start][0] == "set" and not rows[start][2]:
                    lo, moved = rows[start][3], rows[start + 1 : i]
                    rest = rows[i + 1 :] + after
                    if (
                        name not in writes(inner)
                        and pure(hi, writes(inner))
                        and not uses(moved, name)
                        and pure(lo, writes(moved))
                        and not live(rest, name)
                    ):
                        rows = (
                            rows[:start]
                            + moved
                            + [("for", ("range", name, lo, hi, False, step[3][1]), inner)]
                            + rows[i + 1 :]
                        )
                        i = start + len(moved)
            i += 1
        return rows

    def bound(self, test, name):
        """hi such that test is name<hi."""
        if test[0] != "cmp" or test[1] not in ("<", "<="):
            return None
        left, hi, shift = test[2], test[3], 0
        if left[0] == "bin" and left[1] == "+" and left[3][0] == "num":
            left, shift = left[2], left[3][1]
        if left != ("reg", name):
            return None
        shift -= test[1] == "<="
        if not shift:
            return hi
        if hi[0] == "num":
            return ("num", hi[1] - shift)
        return ("bin", "-", hi, ("num", shift)) if shift > 0 else ("more", hi)

    def search(self, rows, after):
        """j=lo while j<hi&&C j++ then a test of j==hi is `all`. lo<=hi holds in every tree that has the form."""
        out, i = [], 0
        while i < len(rows):
            x = rows[i]
            if (
                x[0] == "while"
                and x[1][0] == "and"
                and i
                and i + 1 < len(rows)
                and rows[i + 1][0] == "if"
                and len(x[2]) == 1
                and x[2][0][0] == "set"
                and x[2][0][2:] == ("+", ONE)
            ):
                j = x[2][0][1]
                first, cond = self.split(x[1])
                test, init = rows[i + 1], out[-1] if out else None
                if (
                    first[0] == "cmp"
                    and first[1] == "<"
                    and first[2] == j
                    and test[1][0] == "cmp"
                    and test[1][2] == j
                    and test[1][3] == first[3]
                    and test[1][1] == "=="
                    and init
                    and init[0] == "set"
                    and init[1] == j
                    and not init[2]
                    and not test[3]
                    and not uses(test[2], j[1])
                    and not live(rows[i + 2 :] + after, j[1])
                ):
                    out.pop()
                    red = (
                        "red",
                        "all",
                        ("range", j[1], init[3], first[3], False, 1),
                        [("fold", "all", cond)],
                    )
                    out.append(("if", red, test[2], []))
                    i += 2
                    continue
            out.append(x)
            i += 1
        return out

    def split(self, c):
        if c[1][0] == "and":
            first, rest = self.split(c[1])
            return first, ("and", rest, c[2])
        return c[1], c[2]

    def updates(self, rows, after):
        """if E>v v=E is v max=E."""
        out = []
        for x in rows:
            if (
                x[0] == "if"
                and len(x[2]) == 1
                and not x[3]
                and x[2][0][0] == "set"
                and not x[2][0][2]
                and x[2][0][1][0] == "reg"
            ):
                v, e, c = x[2][0][1], x[2][0][3], x[1]
                guard = None
                if c[0] == "and":
                    guard, c = c[1], c[2]
                if c[0] == "cmp" and {c[2], c[3]} == {v, e} and c[1] in ("<", "<=", ">", ">="):
                    op = "max" if (c[1][0] == ">") == (c[2] == e) else "min"
                    y = ("set", v, op, e)
                    x = ("if", guard, [y], []) if guard else y
            out.append(x)
        return out

    def absolute(self, rows, after):
        out = []
        for i, x in enumerate(rows):
            if x[0] == "if" and x[1][0] == "cmp" and x[1][1] == "<" and x[1][3] == ZERO and len(x[2]) == 1:
                d, t = x[1][2], x[2][0]
                if (
                    len(x[3]) == 1
                    and t[0] == "set"
                    and x[3][0] == ("set", t[1], "+", d)
                    and t[2:] == ("-", d)
                ):
                    x = ("set", t[1], "+", ("abs", d))
                elif t == ("return", ("neg", d)) and rows[i + 1 :] == [("return", d)]:
                    out.append(("return", ("abs", d)))
                    return out
            out.append(x)
        return out

    def choose(self, rows, after):
        """Two returns or two stores of one register become one conditional value."""
        out, i = [], 0
        while i < len(rows):
            x = rows[i]
            if x[0] == "if" and len(x[2]) == 1:
                t = x[2][0]
                if t[0] == "return" and not x[3] and i + 1 < len(rows) and rows[i + 1][0] == "return":
                    out.append(("return", ("cond", x[1], t[1], rows[i + 1][1])))
                    i += 2
                    continue
                if (
                    len(x[3]) == 1
                    and t[0] == "set"
                    and x[3][0][0] == "set"
                    and x[3][0][1:3] == t[1:3]
                    and t[1][0] == "reg"
                ):
                    x = ("set", t[1], t[2], ("cond", x[1], t[3], x[3][0][3]))
            out.append(x)
            i += 1
        return out

    def join(self, rows, after):
        """v=e then v op=f is v=e op f."""
        out = []
        for x in rows:
            if (
                out
                and x[0] == "set"
                and out[-1][0] == "set"
                and x[1] == out[-1][1]
                and x[1][0] == "reg"
                and not out[-1][2]
            ):
                if x[2] and x[2] not in ("max", "min") and not uses(x[3], x[1][1]):
                    out[-1] = ("set", x[1], "", ("bin", x[2], out[-1][3], x[3]))
                    continue
            out.append(x)
        return out

    def forward(self, rows, after):
        """x=e whose one read is in the next statement moves there. e stays the first thing evaluated or is pure."""
        i = 0
        while i + 1 < len(rows):
            x, y = rows[i], rows[i + 1]
            if x[0] == "set" and x[1][0] == "reg" and not x[2] and x[3][0] not in ("num",):
                name, rest = x[1][1], rows[i + 2 :] + after
                n = uses(y, name)
                over = y[0] in ("while", "for") or (y[0] == "if" and uses(y[2] + y[3], name))
                if (
                    n == 1
                    and not over
                    and not (y[0] == "set" and y[1] == x[1] and y[2])
                    and (not live(rest, name) or y[0] == "set" and y[1] == x[1])
                ):
                    rows = (
                        rows[:i]
                        + [
                            (
                                sub(y, x[1], x[3])
                                if not (y[0] == "set" and y[1] == x[1])
                                else ("set", y[1], y[2], sub(y[3], x[1], x[3]))
                            )
                        ]
                        + rows[i + 2 :]
                    )
                    i = max(i - 1, 0)
                    continue
            i += 1
        return rows

    def bytes(self, rows, after):
        """for i over the whole text that reads only s[i] walks the bytes."""
        out = []
        for x in rows:
            if x[0] == "for" and x[1][0] == "range" and x[1][2:] == (ZERO, ("len",), False, 1):
                i = ("reg", x[1][1])
                rest = sub(x[2], ("byte", i), ("num", 0))
                if not uses(rest, i[1]):
                    name = i[1]
                    x = ("for", ("bytes", name), sub(x[2], ("byte", i), i))
                    # c=s[i] as the first statement names the byte itself.
                    f = x[2][0]
                    if f[0] == "set" and f[3] == i and not f[2] and f[1][1] not in writes(x[2][1:]):
                        x = ("for", ("bytes", name), sub(x[2][1:], f[1], i))
                else:
                    f = x[2][0]
                    count = sum(y == ("byte", i) for y in walk(x[2]))
                    if f[0] == "set" and f[3] == ("byte", i) and not f[2] and f[1][1] not in writes(x[2][1:]):
                        x = ("for", ("both", i[1], f[1][1]), sub(x[2][1:], ("byte", i), f[1]))
                    elif count > 1:
                        x = ("for", ("both", i[1], i[1] + "*"), sub(x[2], ("byte", i), ("reg", i[1] + "*")))
            out.append(x)
        return out

    def folds(self, rows, after):
        """v=0; loop with v only in a last v+=E; one use of v next: a reduction."""
        for i, x in enumerate(rows):
            if x[0] != "for" or i + 1 >= len(rows) and after:
                continue
            kind = self.tail(x)
            if not kind:
                continue
            v, how, made = kind
            start = next((j for j in range(i - 1, -1, -1) if v in writes(rows[j])), None)
            if start is None or rows[start][0] != "set" or rows[start][2] or rows[start][3][0] != "num":
                continue
            base = rows[start][3]
            if uses(rows[start + 1 : i], v) or i + 1 >= len(rows):
                continue
            if how == "max" and base != ZERO:
                continue
            y, rest = rows[i + 1], rows[i + 2 :] + after
            n = uses(y, v)
            if n != 1 or live(rest, v) or y[0] in ("while", "for") or y[0] == "if" and uses(y[2] + y[3], v):
                continue
            # The loop runs where v was read, so nothing before that read may change.
            others = writes(x[2]) - {v}
            if y[0] == "return" and set(reads(y[1])) & others:
                order = [r for r in reads(y[1]) if r in others or r == v]
                if order[0] != v and y[1] != ("cond",):
                    continue
            red = ("red", how, made[1], made[2])
            value = red if base == ZERO else ("bin", "+", base, red)
            rows = rows[:start] + rows[start + 1 : i] + [sub(y, ("reg", v), value)] + rows[i + 2 :]
            return self.folds(rows, after)
        return rows

    def tail(self, x):
        """(v, kind, rewritten loop) when the loop's last action is the only use of v."""

        def go(rows):
            y = rows[-1]
            if y[0] == "for":
                r = go(y[2])
                return r and (r[0], r[1], rows[:-1] + [("for", y[1], r[2])])
            if (
                y[0] == "if"
                and not y[3]
                and len(y[2]) == 1
                and y[2][0][0] == "set"
                and y[2][0][2:] == ("+", ONE)
            ):
                return y[2][0][1], "count", rows[:-1] + [("fold", "count", y[1])]
            if y[0] == "if" and not y[3]:
                r = go(y[2])
                return r and (r[0], r[1], rows[:-1] + [("if", y[1], r[2], [])])
            if y[0] == "set" and y[1][0] == "reg" and y[2] in ("+", "max"):
                return (
                    y[1],
                    {"+": "sum", "max": "max"}[y[2]],
                    rows[:-1] + [("fold", {"+": "sum", "max": "max"}[y[2]], y[3])],
                )

        r = go([x])
        if not r:
            return None
        v = r[0][1]
        if uses(r[2], v) or v in writes(r[2]):
            return None

        # Headers and filters only may stand between nested loops.
        def shape(rows):
            return rows[-1][0] == "fold" or len(rows) == 1 and shape(rows[-1][2])

        return (v, r[1], r[2][0]) if shape(r[2][0][2]) else None

    def fresh(self):
        """x=0 on the top level starts a new life of x: a new register is already zero."""
        for i, x in enumerate(self.rows):
            if x[0] == "set" and x[1][0] == "reg" and x[3] == ZERO and not x[2]:
                name = x[1][1]
                if name in writes(self.rows[:i]) and not name.endswith("'"):
                    new = ("reg", name + "'")
                    rest = swap(
                        self.rows[i:],
                        lambda y: (
                            new
                            if y == x[1]
                            else (
                                (y[0], new[1], *y[2:])
                                if y[0] in ("range", "bytes", "both") and y[1] == name
                                else y
                            )
                        ),
                    )
                    self.rows = self.rows[:i] + rest
                    return self.fresh()

    def verdict(self, rows, after):
        """for ... if C return 0; return 1 is `all` of not C, and the mirror image is `any`."""
        if len(rows) > 1 and rows[-1][0] == "return" and rows[-2][0] == "for" and rows[-1][1] in (ZERO, ONE):
            end, x = rows[-1][1], rows[-2]
            f = x[2][-1]
            if (
                f[0] == "if"
                and not f[3]
                and len(f[2]) == 1
                and f[2][0] == ("return", ONE if end == ZERO else ZERO)
            ):
                kind = "any" if end == ZERO else "all"
                cond = f[1] if kind == "any" else self.negate(f[1])
                if cond:
                    return rows[:-2] + [("return", ("red", kind, x[1], x[2][:-1] + [("fold", kind, cond)]))]
        return rows

    def negate(self, c):
        if c[0] == "cmp":
            return ("cmp", FLIP[c[1]], c[2], c[3])
        if c[0] in ("and", "or"):
            a, b = self.negate(c[1]), self.negate(c[2])
            return a and b and ("or" if c[0] == "and" else "and", a, b)
        if c[0] == "red" and c[1] in ("all", "any"):
            a = self.negate(c[3][-1][2])
            return a and (
                "red",
                "any" if c[1] == "all" else "all",
                c[2],
                c[3][:-1] + [("fold", "any" if c[1] == "all" else "all", a)],
            )
        return None

    def zeros(self):
        """A register starts at zero, so a leading v=0 says nothing."""
        seen, out = {self.param}, []
        for i, x in enumerate(self.rows):
            if x[0] == "set" and x[1][0] == "reg" and x[3] == ZERO and not x[2] and x[1][1] not in seen:
                seen.add(x[1][1])
                continue
            seen |= writes(x)
            out.append(x)
        self.rows = out

    def run(self):
        self.rows = [x for x in self.rows if x[0] != "table"]
        self.alias()
        L = lambda f: setattr(self, "rows", self.lists(self.rows, f))
        L(self.updates)
        L(self.absolute)
        L(self.search)
        L(self.counted)
        self.clears()
        L(self.verdict)
        L(self.bytes)
        L(self.choose)
        L(self.join)
        L(self.forward)
        L(self.updates)
        L(self.folds)
        L(self.choose)
        self.fresh()
        self.zeros()
        return self.rows


# ---- text
PREC = {"cond": 0, "or": 1, "and": 2, "cmp": 3}


class Text:
    def __init__(self, e, rows):
        self.names, self.param = {}, e.param
        if e.param:
            self.names[e.param] = "a"
        self.last = None
        self.rows = rows

    def reg(self, name):
        if name not in self.names:
            self.names[name] = next(c for c in "abcdefghijklmnopqruvwxyz" if c not in self.names.values())
        return self.names[name]

    def level(self, e):
        if e[0] == "bin":
            return 4 if e[1] in "+-" else 5
        if e[0] == "num" and e[1] < 0 or e[0] == "neg":
            return 6
        return PREC.get(e[0], 9)

    def x(self, e, above=0):
        t = self.raw(e)
        return "(" + t + ")" if self.level(e) < above or e[0] == "red" and above else t

    def raw(self, e):
        k = e[0]
        if k == "num":
            return str(e[1])
        if k == "reg":
            return self.reg(e[1])
        if k == "len":
            return "#"
        if k in ("byte", "tab"):
            i = e[1]
            head = "s" if k == "byte" else "t"
            return head + "." + self.reg(i[1]) if i[0] == "reg" else head + "[" + self.x(i) + "]"
        if k == "neg":
            return "-" + self.x(e[1], 6)
        if k == "abs":
            return "abs(" + self.x(e[1]) + ")"
        if k == "cond":
            a = self.x(e[1], 1)
            b = self.x(e[2])
            return a + "?" + b + ":" + self.x(e[3])
        if k in ("or", "and", "cmp", "bin"):
            op, l, r = {"or": "||", "and": "&&"}.get(k) or e[1], *e[-2:]
            p = self.level(e)
            a = self.x(l, p)
            b = self.x(r, p + 1)
            return a + op + b
        if k == "red":
            return e[1] + " " + self.head(e[2]) + self.links(e[3])
        raise ValueError(e)

    def head(self, h):
        name = self.reg(h[1])
        if h[0] == "bytes":
            return name + "=s"
        if h[0] == "both":
            return name + "," + self.reg(h[2]) + "=s"
        _, _, lo, hi, _, step = h
        more = hi[0] == "more"
        if more:
            hi = hi[1]
        text = name + "="
        if lo != ZERO:
            text += self.x(lo, 4) + (("..=") if more else "..")
        elif more:
            text += "0..="
        text += self.x(hi, 4)
        return text + (f" by {step}" if step != 1 else "")

    def links(self, rows):
        if len(rows) == 1 and rows[0][0] == "for":
            return " for " + self.head(rows[0][1]) + self.links(rows[0][2])
        if len(rows) == 1 and rows[0][0] == "if":
            return " if " + self.x(rows[0][1]) + self.links(rows[0][2])
        out = [self.statement(r) for r in rows[:-1]]
        return ":" + ended(out, self.x(rows[-1][2]))

    def inner(self, rows):
        """One statement follows a space; several open with a colon and end at `;`."""
        out = [self.statement(r) for r in rows]
        return " " + out[0] if len(out) == 1 else ":" + glue(out) + ";"

    def statement(self, n):
        k = n[0]
        if k == "return":
            return "return" + (" " + v if (v := self.x(n[1]))[0] not in "(-" else v)
        if k == "while":
            return "while " + self.x(n[1]) + self.inner(n[2])
        if k == "for":
            return "for " + self.head(n[1]) + self.inner(n[2])
        if k == "if":
            then = "if " + self.x(n[1]) + self.inner(n[2])
            if not n[3]:
                return then
            if self.dangling(n[2][-1]):
                return (
                    "if "
                    + self.x(n[1])
                    + ":"
                    + self.inner(n[2])[1:].removesuffix(";")
                    + ";else"
                    + self.inner(n[3])
                )
            return then.removesuffix(";") + " else" + self.inner(n[3])
        _, place, op, value = n
        head = self.reg(place[1]) if place[0] == "reg" else self.raw(place)
        if place[0] == "reg":
            self.last = head
        v = self.x(value)
        if op in ("+", "-") and value == ONE:
            text = head + op + op
        elif op in ("max", "min"):
            text = head + " " + op + "=" + v
        else:
            text = head + op + "=" + v
        if place[0] == "reg":
            self.last = head
        return text

    def dangling(self, n):
        return (
            n[0] == "if"
            and not n[3]
            or n[0] in ("while", "for")
            and len(n[2]) == 1
            and self.dangling(n[2][0])
        )

    def line(self, name):
        rows = self.rows
        out = [self.statement(r) for r in rows[:-1]]
        end = rows[-1]
        v = self.x(end[1])
        if end[1][0] == "reg" and v == self.last:
            return name + " " + glue(out).rstrip(";")
        return name + " " + ended(out, v)


def glue(rows):
    text = ""
    for r in rows:
        if text and not text.endswith(";"):
            text += ";" if r[0] == "-" else " "
        text += r
    return text


def ended(rows, value):
    """The value ends every open body by itself."""
    text = glue(rows).rstrip(";")
    return text + (";" if value[0] in "-(" else " ") * bool(text) + value


@cache
def kernels():
    out = {}
    for i, task in enumerate(TASKS):
        e = Emit(task)
        rows = e.run()
        out[task] = Text(e, rows).line(f"q{i}")
    return out


@cache
def source():
    """The formatter starts a new line of match arms once a line has passed 72 columns."""
    arms = [f"{i}: q{i}({'parse64(x)' if task in NUMERIC else 'x'})," for i, task in enumerate(TASKS)]
    rows = [" " * 8 + arms[0]]
    for arm in [*arms[1:], "_: 0,"]:
        if len(rows[-1]) >= 72:
            rows.append(" " * 10 + arm)
        else:
            rows[-1] += " " + arm
    lines = "".join("    " + row + "\n" for row in kernels().values())
    return HEAD + lines + MAIN.replace("@", "\n".join(rows) + "\n")
