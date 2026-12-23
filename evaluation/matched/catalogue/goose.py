"""Goose: the shared trees as one Goose file, compiled to C and built by `goose build` at -O2.

Goose (Wouter van Oortmerssen's systems language) compiles a program to one C file and builds it
with the system C compiler. `goose build` is the release route: -O2 unless `--debug` is given,
with signed overflow wrapping as in a release build. The kernels are Goose over `i64`, statement
for statement: `let` with a type at a name's only assignment, `var` when it is stored again,
compound assignment, `i64[257]` filled with `[0; 257]` for the table, and the final `return` as the
function's tail value. A string is `u8[:]`, the bytes of the argument, whose `.len` is an `i64`.
A byte is widened with `as i64`, because arithmetic on a `u8` stays eight bits wide. Goose's `%`
is Euclidean and `/` truncates. Precedence is Rust's except that `as` is postfix and comparison
binds tighter than equality; parentheses appear only where that would regroup the tree. The
driver reads `args()` from `os` and parses numbers with the builtin `parse_int`.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from ..emit import body
from . import step

NAME = "Goose"
KEY = "goose"
NOTE = "Compiled to C by goose build at -O2, the release route. Signed overflow wraps and a bad index aborts."
VERSION = "6a4acbf2"
SOURCE = "https://github.com/aardappel/goose"
REVISION = "6a4acbf24437950c4b6351f7839840149f2415c6"
LICENSE = "Apache-2.0"
TOOL = "bin/goose"
DIGEST = "1698168ffa6c75bd1553b6ee9f94a67ce731e1803161981b9d4792d411ad61d6"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDENT = "    "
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
# Goose's binding strength: equality is looser than comparison, and `as` is postfix.
LEVEL = {
    ast.Or: 1,
    ast.And: 2,
    ast.Eq: 3,
    ast.NotEq: 3,
    ast.Lt: 4,
    ast.LtE: 4,
    ast.Gt: 4,
    ast.GtE: 4,
    ast.Add: 5,
    ast.Sub: 5,
    ast.Mult: 6,
    ast.FloorDiv: 6,
    ast.Mod: 6,
}
UNARY, ATOM = 7, 8


def level(node):
    if isinstance(node, ast.BoolOp | ast.BinOp):
        return LEVEL[type(node.op)]
    if isinstance(node, ast.Compare):
        return LEVEL[type(node.ops[0])]
    if isinstance(node, ast.UnaryOp):
        return UNARY
    return ATOM


class Kernel:
    def __init__(self, task):
        self.nodes = body(task)
        self.numeric = task in NUMERIC
        stores = [
            n.id
            for n in ast.walk(ast.Module(self.nodes, []))
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        ]
        self.mutable = {n for n in stores if stores.count(n) > 1}
        self.declared = set()
        self.lines = []

    def operand(self, node, parent, tight):
        """Parenthesize only where Goose's precedence would regroup the tree."""
        text = self.expr(node)
        weaker = level(node) < parent or tight and level(node) == parent
        return f"({text})" if weaker else text

    def expr(self, node):
        if isinstance(node, ast.Constant):
            return str(node.value)
        if isinstance(node, ast.Name):
            return "v" + node.id
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "vs.len"
        if isinstance(node, ast.Subscript):
            at = self.expr(node.slice)
            if node.value.id == "s":
                return f"vs[{at}] as i64"
            return f"vtable[{at}]"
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
        mine = level(node)
        first = self.operand(left, mine, isinstance(node, ast.Compare))
        return f"{first} {OPS[type(op)]} {self.operand(right, mine, True)}"

    def put(self, depth, line):
        self.lines.append(INDENT * depth + line)

    def assign(self, depth, target, value):
        name = self.expr(target)
        if isinstance(target, ast.Subscript) or target.id in self.declared:
            return self.put(depth, f"{name} = {value};")
        self.declared.add(target.id)
        keyword = "var" if target.id in self.mutable else "let"
        self.put(depth, f"{keyword} {name}: i64 = {value};")

    def tail(self, depth, rest):
        while len(rest) == 1 and isinstance(rest[0], ast.If):
            self.put(depth, f"}} else if {self.expr(rest[0].test)} {{")
            self.block(depth + 1, rest[0].body)
            rest = rest[0].orelse
        if rest:
            self.put(depth, "} else {")
            self.block(depth + 1, rest)
        self.put(depth, "}")

    def block(self, depth, nodes):
        for node in nodes:
            if isinstance(node, ast.Return):
                self.put(depth, f"return {self.expr(node.value)};")
            elif isinstance(node, ast.While):
                self.put(depth, f"while {self.expr(node.test)} {{")
                self.block(depth + 1, node.body)
                self.put(depth, "}")
            elif isinstance(node, ast.If):
                self.put(depth, f"if {self.expr(node.test)} {{")
                self.block(depth + 1, node.body)
                self.tail(depth, node.orelse)
            elif isinstance(node, ast.AugAssign):
                op = OPS[type(node.op)]
                self.put(depth, f"{self.expr(node.target)} {op}= {self.expr(node.value)};")
            elif ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "var vtable: i64[257] = [0; 257];")
            elif isinstance(node, ast.Assign) and len(node.targets) == 1:
                self.assign(depth, node.targets[0], self.expr(node.value))
            else:
                raise ValueError(ast.dump(node))

    def render(self, index):
        arg = "vn: i64" if self.numeric else "vs: u8[:]"
        self.put(0, f"fn q{index}({arg}) -> i64 {{")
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


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arg = "number(a)" if task in NUMERIC else "a"
        arms.append(f"        {i} => q{i}({arg}),")
    lines = "\n".join(arms)
    return f"""fn number(a: u8[:]) -> i64 {{
    let n, ok = parse_int(a);
    n
}}

fn run(k: i64, a: u8[:]) -> i64 {{
    match k {{
{lines}
        _ => 0,
    }}
}}

fn main() {{
    let a = args();
    let k = number(a[1]);
    for i in 2..a.len {{
        print(run(k, a[i]));
    }}
}}
"""


def files():
    return {"suite.goose": "\n\n".join(["import os;", *kernels().values(), driver()])}


def build(folder, tools):
    """The documented release build: `goose build`, which compiles the C it emits at -O2."""
    # GOOSE_HOME holds the runtime object built once per compiler; keep it out of the user's home.
    env = {"GOOSE_HOME": str(tools / "home")}
    step([tools / TOOL, "build", "suite.goose", "-o", ARTIFACT], cwd=folder, env=env, timeout=600)
    (folder / ARTIFACT).chmod(0o755)
    return [ARTIFACT]
