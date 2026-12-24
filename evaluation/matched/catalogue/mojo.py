"""Mojo: the shared trees as one Mojo file, built to a native executable by `mojo build -O3`.

Mojo (Modular's compiled language with Python's syntax) lowers through MLIR and LLVM. `-O3` is
the default and documented optimisation level, and the compiler tunes for the host CPU unless told
otherwise. The kernels are Mojo over `Int`, the default integer, which is 64 bits wide here and
wraps on overflow. They follow the trees statement for statement: `var` at a name's first
assignment, compound assignment, `and` and `or`, and `Array[Int, 257](fill=0)` for the table.
A string kernel takes the bytes of its argument as a `Span[UInt8, _]`, whose `len` is an `Int` read
in O(1), and a byte is widened with `Int(...)`. Bounds checks belong to the default `ASSERT=safe`
setting and stay on. `/` on `Int` truncates as the trees' division does, where `//` would round
down. `%` takes the sign of the divisor, which is the same for the values in this study.
Parentheses appear only where Mojo's precedence would regroup the tree. The driver reads `argv()`,
parses numbers with the builtin `atol`, and collects the answers in one `String` that it prints
once.

The tools folder holds the `modular` folder of the mojo-compiler and mojo-compiler-mojo-libs
wheels. The wheel's Python launcher only sets the paths that `build` sets here. Telemetry and crash
reports are switched off, and nothing needs the network.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "Mojo"
KEY = "mojo"
NOTE = (
    "Built by mojo build -O3, which tunes for the host CPU by default. "
    "Bounds checks stay on and signed overflow wraps."
)
VERSION = "1.3.0"
SOURCE = "https://pypi.org/project/mojo-compiler/1.3.0/"
REVISION = "10bc34d0f7556a865a901890a862fc7d1e4fe06b"
LICENSE = "LicenseRef-MAX-Platform-Software-License"
TOOL = "bin/mojo"
DIGEST = "04925575ee4a8f7375b4fa11ee053cdf3f063c92e8393e97ea5bc1b18aed51e9"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDENT = "    "
WIDTH = 80
OPS = {**goose.OPS, ast.And: "and", ast.Or: "or"}


def opening(text):
    """Where the bracket that closes a text opens."""
    depth = 0
    for at in range(len(text) - 1, -1, -1):
        depth += (text[at] in ")]") - (text[at] in "([")
        if not depth:
            return at
    raise ValueError(text)


class Kernel(goose.Kernel):
    def put(self, depth, line):
        self.lines.append(INDENT * depth + line.removesuffix(";"))

    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "len(vs)"
        if isinstance(node, ast.Subscript) and node.value.id == "s":
            return f"Int(vs[{self.expr(node.slice)}])"
        if isinstance(node, ast.BoolOp):
            parts = [self.operand(v, goose.level(node), True) for v in node.values]
            return f" {OPS[type(node.op)]} ".join(parts)
        if isinstance(node, ast.Compare):
            parts = [node.left, *node.comparators]
            if any(isinstance(part, ast.Compare) for part in parts):
                raise ValueError(ast.dump(node))
        return super().expr(node)

    def head(self, depth, keyword, test):
        """A condition as `mojo format` lays it out: past 80 columns, two or more top-level
        operators move into parentheses, and otherwise the last bracket opens up."""
        text = self.expr(test)
        if len(INDENT * depth + f"{keyword} {text}:") <= WIDTH:
            return self.put(depth, f"{keyword} {text}:")
        if isinstance(test, ast.BoolOp) and len(test.values) > 2:
            lines, opened, closed = [text], f"{keyword} (", "):"
            if len(INDENT * (depth + 1) + text) > WIDTH:
                op = OPS[type(test.op)]
                first, *rest = [self.operand(v, goose.level(test), True) for v in test.values]
                lines = [first, *(f"{op} {part}" for part in rest)]
        else:
            at = opening(text)
            lines, opened, closed = [text[at + 1 : -1]], f"{keyword} {text[: at + 1]}", f"{text[-1]}:"
        self.put(depth, opened)
        for line in lines:
            self.put(depth + 1, line)
        self.put(depth, closed)

    def assign(self, depth, target, value):
        if isinstance(target, ast.Subscript) or target.id in self.declared:
            return super().assign(depth, target, value)
        self.declared.add(target.id)
        self.put(depth, f"var {self.expr(target)} = {value}")

    def tail(self, depth, rest):
        while len(rest) == 1 and isinstance(rest[0], ast.If):
            self.head(depth, "elif", rest[0].test)
            self.block(depth + 1, rest[0].body)
            rest = rest[0].orelse
        if rest:
            self.put(depth, "else:")
            self.block(depth + 1, rest)

    def block(self, depth, nodes):
        for node in nodes:
            if isinstance(node, ast.While):
                self.head(depth, "while", node.test)
                self.block(depth + 1, node.body)
            elif isinstance(node, ast.If):
                self.head(depth, "if", node.test)
                self.block(depth + 1, node.body)
                self.tail(depth, node.orelse)
            elif ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "var vtable = Array[Int, 257](fill=0)")
            else:
                super().block(depth, [node])

    def render(self, index):
        arg = "vn: Int" if self.numeric else "vs: Span[UInt8, _]"
        self.put(0, f"def q{index}({arg}) -> Int:")
        self.block(1, self.nodes)
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arg = "atol(a)" if task in NUMERIC else "a.as_bytes()"
        arms.append(f"        case {i}:\n            return q{i}({arg})")
    lines = "\n".join(arms)
    return f"""def run(k: Int, a: StringSpan) raises -> Int:
    match k:
{lines}
        case _:
            return 0


def main() raises:
    var args = argv()
    var k = atol(args[1])
    var out = String()
    for a in args[2:]:
        out.write(run(k, a), "\\n")
    print(out, end="")
"""


def files():
    return {"suite.mojo": "\n\n\n".join(["from std.sys import argv", *kernels().values(), driver()])}


def build(folder, tools):
    """`mojo build` at its documented optimisation level, with the paths the wheel's launcher sets."""
    env = {
        "MODULAR_MAX_PACKAGE_ROOT": str(tools),
        "MODULAR_MOJO_MAX_PACKAGE_ROOT": str(tools),
        "MODULAR_MOJO_MAX_DRIVER_PATH": str(tools / TOOL),
        "MODULAR_MOJO_MAX_IMPORT_PATH": str(tools / "lib/mojo"),
        "MODULAR_TELEMETRY_ENABLED": "false",
        "MODULAR_CRASH_REPORTING_ENABLED": "false",
    }
    step([tools / TOOL, "build", "-O3", "suite.mojo", "-o", ARTIFACT], cwd=folder, env=env, timeout=600)
    return [folder / ARTIFACT]
