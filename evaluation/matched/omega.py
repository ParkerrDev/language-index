"""Emit the shared programs in Omega's OM-2 profile and build them natively."""

import ast
from functools import cache
from hashlib import sha256
import os
from pathlib import Path
import subprocess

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
SHORT_VERSION = "9c4b9ef47"
SHORT_COMMIT = "9c4b9ef473085e3910bd6743ead9b4ce96b3ef9a"
SHORT_COMPILER = "283e1024fb2a9553c5e2778cef3391e311d5ae1d6a15e1d03a7eae73b2c20216"
# The short {} port waits for a public compiler: no public Omega commit accepts it yet.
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
    if edition is not None and edition >= OMEGA_SHORT:
        return short_kernels()
    return {t: Emitter(t).render() for t in TASKS}


SHORT_REGISTERS = "abcdefghijklmnopqrstuvwxyz"
SHORT_OPS = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.FloorDiv: "/",
    ast.Mod: "%",
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.Gt: ">",
    ast.LtE: "<=",
    ast.GtE: ">=",
}
SHORT_LEVEL = {"||": 1, "&&": 2, "+": 4, "-": 4, "*": 5, "/": 5, "%": 5}


class ShortKernel:
    """Emit one task in Omega's opt-in `short { ... }` surface (matching short.py)."""

    def __init__(self, task):
        self.nodes = body(task)
        self.live = {"n" if task in NUMERIC else "length": "a"}
        self.scopes = [[]]

    def expr(self, e, above=0):
        if isinstance(e, ast.Constant):
            return str(e.value)
        if isinstance(e, ast.Name):
            return self.live[e.id]
        if isinstance(e, ast.Call) and ast.unparse(e) == "len(s)":
            return self.live["length"]
        if isinstance(e, ast.Subscript):
            return ("s" if e.value.id == "s" else "t") + "[" + self.expr(e.slice) + "]"
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
            return self.binary("-", ast.Constant(0), e.operand, above)
        if isinstance(e, ast.BinOp):
            return self.binary(SHORT_OPS[type(e.op)], e.left, e.right, above)
        if isinstance(e, ast.Compare) and len(e.ops) == 1:
            return self.binary(SHORT_OPS[type(e.ops[0])], e.left, e.comparators[0], above)
        if isinstance(e, ast.BoolOp):
            op = "&&" if isinstance(e.op, ast.And) else "||"
            level = SHORT_LEVEL[op]
            text = op.join(self.expr(v, level + 1) for v in e.values)
            return "(" + text + ")" if level < above else text
        raise ValueError(ast.dump(e))

    def binary(self, op, left, right, above):
        level = SHORT_LEVEL.get(op, 3)
        text = self.expr(left, level) + op + self.expr(right, level + 1)
        return "(" + text + ")" if level < above else text

    def block(self, nodes, last=False):
        self.scopes.append([])
        rows = [self.statement(n, last and i == len(nodes) - 1) for i, n in enumerate(nodes)]
        for name in self.scopes.pop():
            del self.live[name]
        return [row for row in rows if row]

    def inner(self, nodes):
        rows = self.block(nodes)
        return rows[0] if len(rows) == 1 else "{" + " ".join(rows) + "}"

    def statement(self, n, last):
        if isinstance(n, ast.Return):
            value = self.expr(n.value)
            return value if last else "return " + value
        if isinstance(n, ast.While):
            return "while " + self.expr(n.test) + " " + self.inner(n.body)
        if isinstance(n, ast.If):
            then = self.inner(n.body)
            if not n.orelse:
                return "if " + self.expr(n.test) + " " + then
            if then[0] != "{" and self.open(n.body[0]):
                then = "{" + then + "}"
            return "if " + self.expr(n.test) + " " + then + " else " + self.inner(n.orelse)
        if isinstance(n, ast.AugAssign):
            name, value = self.live[n.target.id], self.expr(n.value)
            op = SHORT_OPS[type(n.op)]
            return name + op + op if value == "1" and op in "+-" else name + op + "=" + value
        if not isinstance(n, ast.Assign) or len(n.targets) != 1:
            raise ValueError(ast.dump(n))
        target, value = n.targets[0], n.value
        if isinstance(target, ast.Subscript):
            return "t[" + self.expr(target.slice) + "]=" + self.expr(value)
        if target.id == "table":
            return ""
        text = self.expr(value)
        if target.id not in self.live:
            self.live[target.id] = next(r for r in SHORT_REGISTERS if r not in self.live.values())
            self.scopes[-1].append(target.id)
        return self.live[target.id] + "=" + text

    def open(self, n):
        if isinstance(n, ast.If):
            return not n.orelse or (len(n.orelse) == 1 and self.open(n.orelse[0]))
        return isinstance(n, ast.While) and len(n.body) == 1 and self.open(n.body[0])

    def generate(self, i):
        return f"q{i}(a) " + " ".join(self.block(self.nodes, True))


@cache
def short_kernels():
    return {task: ShortKernel(task).generate(i) for i, task in enumerate(TASKS)}


SHORT_PREFIX = """target x86linux
omi
om2
global s: [uchar; 256]
global outb: [uchar; 1024]
global t: [long; 257]
short {
"""

SHORT_DRIVER = """}

fn copy_s(vs: view uchar *) -> void {
  let n = len(vs);
  let i = ulong(0);
  while i < n {
    s[i] = vs[i];
    i = i + 1;
  }
}

fn parse(vs: view uchar *) -> long {
  let v = long(0);
  let g = long(1);
  let i = ulong(0);
  let n = len(vs);
  while i < n {
    let c = long(vs[i]);
    if c == 45 {
      g = -g;
    } else {
      v = v * 10 + (c - 48);
    }
    i = i + 1;
  }
  return g * v;
}

fn is_num(k: long) -> long {
  if k <= 11 { return 1; }
  if k == 44 { return 1; }
  if (k >= 51) && (k <= 53) { return 1; }
  if k == 76 { return 1; }
  if (k >= 78) && (k <= 82) { return 1; }
  return 0;
}

fn line(p: ulong, v: long) -> ulong {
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

fn flush(p: ulong) -> ulong {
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
  let buf = new [uchar; 256](0);
  let m = argread(1, buf, 0, 256);
  let k = parse(part(buf, 0, ulong(m)));
  let p = ulong(0);
  let i = ulong(2);
  while i < c {
    m = argread(i, buf, 0, 256);
    if m < 0 {
      return 2;
    }
    p = line(p, pick(k, part(buf, 0, ulong(m))));
    if p > 960 {
      p = flush(p);
    }
    i = i + 1;
  }
  p = flush(p);
  return 0;
}
"""


def _short_binary_branches(low, high, ind):
    if high - low <= 3:
        lines = []
        for i in range(low, high):
            lines += [f"{ind}if k == {i} {{ return q{i}(a); }}"]
        return lines
    mid = (low + high) // 2
    return [
        f"{ind}if k < {mid} {{",
        *_short_binary_branches(low, mid, ind + "  "),
        f"{ind}}} else {{",
        *_short_binary_branches(mid, high, ind + "  "),
        f"{ind}}}",
    ]


def short_binary_dispatch():
    tasks = list(TASKS)
    lines = [
        "fn pick(k: long, vs: view uchar *) -> long {",
        "  let a = long(0);",
        "  if is_num(k) != 0 {",
        "    a = parse(vs);",
        "  } else {",
        "    copy_s(vs);",
        "    a = long(len(vs));",
        "  }",
        *_short_binary_branches(0, len(tasks), "  "),
        "  exit(2);",
        "}",
    ]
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
    # Editions 5-8: linear OM-2; Edition 9 and later: binary-search OM-2; the short {} port is opt-in.
    if edition is not None and edition >= OMEGA_SHORT:
        return (
            SHORT_PREFIX
            + "\n".join(short_kernels().values())
            + "\n"
            + SHORT_DRIVER.replace("PICK", short_binary_dispatch())
        )
    pick = binary_dispatch() if edition is None or edition >= OMEGA_UPDATE else dispatch()
    driver = indent(DRIVER.replace("PICK", pick))
    return PREFIX + "\n" + "\n\n".join(kernels().values()) + "\n" + driver


def build(folder, edition=None):
    """Compile with the pinned x86-64 Linux compiler for the edition after checking its digest."""
    if not os.environ.get("OMEGA_ROOT"):
        raise ValueError("set OMEGA_ROOT to the compiler described in edition9.md")
    root = Path(os.environ["OMEGA_ROOT"]).resolve(strict=True)
    if edition is not None and edition >= OMEGA_SHORT:
        candidates = [root / "seed/out/omc-x86_64", root / "omc"]
        compiler = next((p for p in candidates if p.is_file()), candidates[0])
        if sha256(compiler.read_bytes()).hexdigest() != SHORT_COMPILER:
            raise ValueError(f"expected omc from Omega {SHORT_VERSION}")
        version = SHORT_VERSION
        label = f"Omega {version} (native, OM-2 short)"
    elif edition is not None and edition >= OMEGA_LATEST:
        candidates = [root / "seed/out/omc-x86_64", root / "omc"]
        compiler = next((p for p in candidates if p.is_file()), candidates[0])
        if sha256(compiler.read_bytes()).hexdigest() != LATEST_COMPILER:
            raise ValueError(f"expected omc from Omega {LATEST_VERSION}")
        version = LATEST_VERSION
        label = f"Omega {version} (native, OM-2)"
    elif edition is None or edition >= OMEGA_UPDATE:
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
    image = subprocess.run(
        [compiler], input=code, stdout=subprocess.PIPE, check=True, timeout=120
    )
    (folder / "suite").write_bytes(image.stdout)
    (folder / "suite").chmod(0o755)
    return label


if __name__ == "__main__":
    print(build(Path.cwd()))
