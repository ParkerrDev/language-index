"""Odin: the shared trees as one Odin package, built to a native executable by `odin build -o:speed`.

Odin (Bill Hall's systems language) compiles through LLVM and links with clang. `-o:speed` is its
optimised release setting. Bounds checks are on unless `-no-bounds-check` is given, so they stay
on, and the language defines signed overflow as wrapping. The kernels are Odin over `int`, the
default integer, which is 64 bits wide here. They follow the trees statement for statement: `:=`
at a name's first assignment, compound assignment, `for` with a condition as the while loop, and
`vtable: [257]int`, which starts zeroed. A string is a `string`, whose `len` is an `int` read in
O(1) and whose index gives a byte, widened with `int(...)`. `/` and `%` truncate as in C, and
parentheses appear only where Odin's precedence would regroup the tree.
The driver reads `os.args`, parses numbers with `strconv.parse_int`, and prints through a
`bufio.Writer` that is flushed once at the end.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "Odin"
KEY = "odin"
NOTE = "Built by odin build -o:speed through LLVM. Bounds checks stay on and signed overflow wraps."
VERSION = "dev-2026-12a"
SOURCE = "https://github.com/odin-lang/Odin/releases/tag/dev-2026-12a"
REVISION = "0cb00f88951f916d16aa08739f4550b7a975e555"
LICENSE = "Zlib"
TOOL = "odin"
DIGEST = "f2ddbeebf2c600a9eee7b316bc81c991676044f484c62241076c48c950d54b81"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}


class Kernel(goose.Kernel):
    def put(self, depth, line):
        self.lines.append("\t" * depth + line.removesuffix(";"))

    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "len(vs)"
        if isinstance(node, ast.Subscript) and node.value.id == "s":
            return f"int(vs[{self.expr(node.slice)}])"
        if isinstance(node, ast.Compare):
            parts = [node.left, *node.comparators]
            if any(isinstance(part, ast.Compare) for part in parts):
                raise ValueError(ast.dump(node))
        return super().expr(node)

    def assign(self, depth, target, value):
        if isinstance(target, ast.Subscript) or target.id in self.declared:
            return super().assign(depth, target, value)
        self.declared.add(target.id)
        self.put(depth, f"{self.expr(target)} := {value}")

    def block(self, depth, nodes):
        for node in nodes:
            if isinstance(node, ast.While):
                self.put(depth, f"for {self.expr(node.test)} {{")
                self.block(depth + 1, node.body)
                self.put(depth, "}")
            elif ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "vtable: [257]int")
            else:
                super().block(depth, [node])

    def render(self, index):
        name, kind = ("n", "int") if self.numeric else ("s", "string")
        self.put(0, f"q{index} :: proc(v{name}: {kind}) -> int {{")
        self.block(1, self.nodes)
        self.put(0, "}")
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


HEAD = """package main

import "core:bufio"
import "core:fmt"
import "core:os"
import "core:strconv\""""


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arg = "number(a)" if task in NUMERIC else "a"
        arms.append(f"\tcase {i}:\n\t\treturn q{i}({arg})")
    lines = "\n".join(arms)
    return f"""number :: proc(a: string) -> int {{
\tn, _ := strconv.parse_int(a)
\treturn n
}}

run :: proc(k: int, a: string) -> int {{
\tswitch k {{
{lines}
\t}}
\treturn 0
}}

main :: proc() {{
\tk := number(os.args[1])
\tb: bufio.Writer
\tbufio.writer_init(&b, os.to_stream(os.stdout))
\tdefer bufio.writer_destroy(&b)
\tw := bufio.writer_to_writer(&b)
\tfor a in os.args[2:] {{
\t\tfmt.wprintln(w, run(k, a), flush = false)
\t}}
\tbufio.writer_flush(&b)
}}
"""


def files():
    return {"suite.odin": "\n\n".join([HEAD, *kernels().values(), driver()])}


def build(folder, tools):
    """`odin build` of the single file at -o:speed, the optimised release setting."""
    args = ["build", "suite.odin", "-file", "-o:speed", f"-out:{ARTIFACT}"]
    step([tools / TOOL, *args], cwd=folder, timeout=600)
    return [folder / ARTIFACT]
