"""Sweat: the shared trees as one standalone safe Sweat file, compiled with `sweat build --release --strip`.

Sweat uses checked signed 64-bit `Int` arithmetic by default (`+`, `-`, `*`, `/`, `%`, with `/` and
`%` matching C truncation toward zero). Each kernel declares `let` on first assignment (`var` when
reassigned) with explicit `: Int` types, keeps the shared variable names prefixed with `v`, uses
`var vtable: [Int; 257] = [0; 257]` for the table, and reads text length via `str_len(vs)` and
bytes via safe `vs.byte_at(to_usize(i))`. Zero `unsafe`, zero libc: the release binary is a small
static PIE executable compiled with the documented `sweat build --release --strip` command.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from ..emit import body
from . import step

NAME = "Sweat"
KEY = "sweat"
NOTE = "Self-hosted zero-libc native compiler (`--release --strip`, static PIE). Checked 64-bit Int, zero unsafe."
VERSION = "1.1.2"
SOURCE = "https://github.com/taserob/sweat-lang"
REVISION = "a79c12cce281c71164e876bb30d88592324feb8b"
LICENSE = "MIT"
TOOL = "bin/sweat"
DIGEST = "852f8451baaab78d8946c57790ecd712d55dc6156543706b24b2fbc047ce41ce"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDENT = "  "
OPS = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.FloorDiv: "/",
    ast.Mod: "%",
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.And: "&&",
    ast.Or: "||",
}
LEVEL = {
    ast.Or: 1,
    ast.And: 2,
    ast.Eq: 3,
    ast.NotEq: 3,
    ast.Lt: 3,
    ast.LtE: 3,
    ast.Gt: 3,
    ast.GtE: 3,
    ast.Add: 4,
    ast.Sub: 4,
    ast.Mult: 5,
    ast.FloorDiv: 5,
    ast.Mod: 5,
}
UNARY, ATOM = 6, 7


def level(node):
    if isinstance(node, ast.BoolOp | ast.BinOp):
        return LEVEL[type(node.op)]
    if isinstance(node, ast.Compare):
        return LEVEL[type(node.ops[0])]
    if isinstance(node, ast.UnaryOp):
        return UNARY
    return ATOM


def collect_assigned(statements, out):
    """Collect variable names assigned anywhere in statements (for pre-declaration across blocks)."""
    for st in statements:
        if isinstance(st, ast.Assign):
            for t in st.targets:
                if isinstance(t, ast.Name) and t.id != "table":
                    out.append(t.id)
        elif isinstance(st, ast.AugAssign):
            if isinstance(st.target, ast.Name) and st.target.id != "table":
                out.append(st.target.id)
        elif isinstance(st, ast.While):
            collect_assigned(st.body, out)
        elif isinstance(st, ast.If):
            collect_assigned(st.body, out)
            collect_assigned(st.orelse, out)


class Kernel:
    def __init__(self, task):
        self.task = task
        self.nodes = body(task)
        self.numeric = task in NUMERIC
        assigned = []
        collect_assigned(self.nodes, assigned)
        self.assigned = assigned
        self.mutable = {n for n in assigned if assigned.count(n) > 1}
        # Pre-declare names that are first assigned inside nested blocks and read/written outside.
        self.scopes = [set()]
        self.lines = []
        self.has_table = any(
            isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "table"
            for n in ast.walk(ast.Module(self.nodes, []))
        )

    def operand(self, node, parent, tight):
        text = self.expr(node)
        weaker = level(node) < parent or tight and level(node) == parent
        return f"({text})" if weaker else text

    def expr(self, node):
        if isinstance(node, ast.Constant):
            return str(node.value)
        if isinstance(node, ast.Name):
            return "v" + node.id
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "vlength"
        if isinstance(node, ast.Subscript):
            idx = self.expr(node.slice)
            if node.value.id == "s":
                return f"to_int(vs.byte_at(to_usize({idx})))"
            return f"vtable[to_usize({idx})]"
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return "-" + self.operand(node.operand, UNARY, False)
        if isinstance(node, ast.BoolOp):
            op = f" {OPS[type(node.op)]} "
            return op.join(self.operand(v, level(node), True) for v in node.values)
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, op, right = node.left, node.ops[0], node.comparators[0]
        elif isinstance(node, ast.BinOp):
            left, op, right = node.left, node.op, node.right
        else:
            raise ValueError(ast.dump(node))
        compare = isinstance(node, ast.Compare)
        mine = level(node)
        return f"{self.operand(left, mine, compare)} {OPS[type(op)]} {self.operand(right, mine, True)}"

    def put(self, depth, line):
        self.lines.append(INDENT * depth + line)

    def is_declared(self, name):
        return any(name in s for s in self.scopes)

    def assign(self, depth, target, value):
        if isinstance(target, ast.Subscript):
            self.put(depth, f"vtable[to_usize({self.expr(target.slice)})] = {value}")
            return
        name = "v" + target.id
        if self.is_declared(name):
            self.put(depth, f"{name} = {value}")
        else:
            self.scopes[-1].add(name)
            kw = "var" if target.id in self.mutable else "let"
            self.put(depth, f"{kw} {name}: Int = {value}")

    def nested(self, depth, statements):
        self.scopes.append(set())
        self.block(depth + 1, statements)
        self.scopes.pop()

    def tail(self, depth, rest):
        while len(rest) == 1 and isinstance(rest[0], ast.If):
            self.put(depth, f"}} else if {self.expr(rest[0].test)} {{")
            self.nested(depth, rest[0].body)
            rest = rest[0].orelse
        if rest:
            self.put(depth, "} else {")
            self.nested(depth, rest)
        self.put(depth, "}")

    def block(self, depth, statements):
        for st in statements:
            if isinstance(st, ast.Return):
                self.put(depth, f"return {self.expr(st.value)}")
            elif isinstance(st, ast.Assign) and ast.unparse(st.targets[0]) == "table":
                self.put(depth, "var vtable: [Int; 257] = [0; 257]")
            elif isinstance(st, ast.Assign) and len(st.targets) == 1:
                self.assign(depth, st.targets[0], self.expr(st.value))
            elif isinstance(st, ast.AugAssign):
                op = OPS[type(st.op)]
                if isinstance(st.target, ast.Subscript):
                    idx = self.expr(st.target.slice)
                    rhs = self.operand(st.value, LEVEL[type(st.op)], True)
                    self.put(depth, f"vtable[to_usize({idx})] = vtable[to_usize({idx})] {op} {rhs}")
                else:
                    self.put(depth, f"{self.expr(st.target)} {op}= {self.expr(st.value)}")
            elif isinstance(st, ast.While):
                self.put(depth, f"while {self.expr(st.test)} {{")
                self.nested(depth, st.body)
                self.put(depth, "}")
            elif isinstance(st, ast.If):
                self.put(depth, f"if {self.expr(st.test)} {{")
                self.nested(depth, st.body)
                self.tail(depth, st.orelse)
            else:
                raise ValueError(ast.dump(st))

    def render(self, index):
        param = "vn: Int" if self.numeric else "ref vs: String"
        self.put(0, f"fn q{index}({param}) -> Int {{")
        if not self.numeric:
            self.put(1, "let vlength: Int = to_int(str_len(vs))")
            self.scopes[0].add("vlength")
        # Hoist any variable assigned inside a nested block that is referenced in outer scope.
        top_names = set()
        for st in self.nodes:
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                top_names.add(st.targets[0].id)
        for name in sorted(set(self.assigned) - top_names):
            vname = "v" + name
            if vname not in self.scopes[0]:
                self.scopes[0].add(vname)
                self.put(1, f"var {vname}: Int = 0")
        *nodes, last = self.nodes
        if not isinstance(last, ast.Return):
            raise ValueError(ast.dump(last))
        self.block(1, nodes)
        self.put(1, self.expr(last.value))
        self.put(0, "}")
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


def dispatch():
    lines = ["  match k {"]
    for i, task in enumerate(TASKS):
        if task in NUMERIC:
            call = f"q{i}(a.parse_int().unwrap_or(0))"
        else:
            call = f"q{i}(a)"
        lines.append(f"    {i} {{ let ans = {call}; println(\"{{ans}}\") }}")
    lines.append("    _ {}")
    lines.append("  }")
    return "\n".join(lines)


HEAD = """module suite

use std.env (args)
use std.io (println)
use std.rt (str_len, to_int, to_usize)"""

MAIN = """fn run(k: Int, ref a: String) io -> Unit {
%s
}

fn main() io -> Unit {
  let argv = args()
  if argv.len() < 2usize {
    return
  }
  let k = argv[1].parse_int().unwrap_or(-1)
  var i: USize = 2usize
  while i < argv.len() {
    run(k, argv[i])
    i += 1usize
  }
}"""


def files():
    parts = [HEAD, *kernels().values(), MAIN % dispatch()]
    return {"suite.swt": "\n\n".join(parts) + "\n"}


def build(folder, tools):
    sweat = tools / TOOL
    step([str(sweat), "build", "suite.swt", "--release", "--strip", "-o", ARTIFACT], cwd=folder, timeout=180)
    return [ARTIFACT]
