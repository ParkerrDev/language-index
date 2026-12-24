"""Foundation: the shared trees as one Foundation file, built by `foundationc build`.

Foundation (Mirko Brombin's compiled language for services and applications) goes through LLVM by
default and has no optimization switch: the documented `build` command is the release build. The
kernels are Foundation over `i64`, statement for statement: `const` at a name's only assignment, `var` when
it is stored again, compound assignment unless the right side reads the same name,
which Foundation's edit loan forbids, and the last line as the function's value. There is
no `else if`, so that is an `if` inside the `else`. A literal takes its type from its context, so only declarations name `i64`.
Precedence is C's, and parentheses appear only where that would regroup the tree.

A string is a `String`, read through `text.ByteAt` and `text.ByteLen` as Foundation's own compiler
reads its source. Both count in `u64`, an array index is a `usize`, and nothing converts implicitly, so
three small functions convert with the checked `From`: `length`, `byte` and `index`. The table is a
`[257]i64`, whose literal must list every element, so one function returns it zeroed.

Overflow, division by zero and a bad index stop the program. The driver takes `main`'s arguments,
parses with `parse.I64`, collects the answers in one `String` and writes it once.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "Foundation"
KEY = "foundation"
NOTE = "Built by foundationc build through LLVM. Overflow, division by zero and a bad index stop the program."
VERSION = "1.7.0"
SOURCE = "https://github.com/mirkobrombin/foundation-lang/releases/tag/v1.7.0"
REVISION = "ad5136ed413ef9b4bd2da9b3e0205ce4ff9bd38e"
LICENSE = "MIT OR Apache-2.0"
TOOL = "bin/foundationc"
DIGEST = "174eaedeb95637244ebb4301a0b12b4b71984e80567814d0c8c860d7a4a3fe7d"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}


class Kernel(goose.Kernel):
    def put(self, depth, line):
        self.lines.append(goose.INDENT * depth + line.removesuffix(";"))

    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "length(vs)"
        if isinstance(node, ast.Subscript):
            at = self.expr(node.slice)
            if node.value.id == "s":
                return f"byte(vs, {at})"
            return f"vtable[{at}]" if isinstance(node.slice, ast.Constant) else f"vtable[index({at})]"
        return super().expr(node)

    def assign(self, depth, target, value):
        if isinstance(target, ast.Subscript) or target.id in self.declared:
            return super().assign(depth, target, value)
        self.declared.add(target.id)
        keyword = "var" if target.id in self.mutable else "const"
        self.put(depth, f"{keyword} {self.expr(target)} i64 = {value}")

    def tail(self, depth, rest):
        if rest:
            self.put(depth, "} else {")
            self.block(depth + 1, rest)
        self.put(depth, "}")

    def block(self, depth, nodes):
        for node in nodes:
            if ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "var vtable = zeros()")
            elif isinstance(node, ast.AugAssign) and ast.unparse(node.target) in map(ast.unparse, ast.walk(node.value)):
                self.assign(depth, node.target, self.expr(ast.BinOp(node.target, node.op, node.value)))
            else:
                super().block(depth, [node])

    def render(self, index):
        self.put(0, f"fn q{index}({'vn i64' if self.numeric else 'vs String'}) i64 {{")
        *nodes, last = self.nodes
        if not isinstance(last, ast.Return):
            raise ValueError(ast.dump(last))
        self.block(1, nodes)
        value = self.expr(last.value)
        self.put(1, f"return {value}" if value.startswith("-") else value)
        self.put(0, "}")
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


HELPERS = f"""package suite

import std.format
import std.io
import std.parse
import std.text

fn index(i i64) usize {{
    const at = usize.From(i) else {{ panic("index") }}
    at
}}

fn byte(s String, i i64) i64 {{
    const at = u64.From(i) else {{ panic("index") }}
    const found = text.ByteAt(s, at) else {{ panic("index") }}
    const wide = i64.From(found) else {{ panic("byte") }}
    wide
}}

fn length(s String) i64 {{
    const size = i64.From(text.ByteLen(s)) else {{ panic("length") }}
    size
}}

fn zeros() [257]i64 {{
    [{", ".join(["0"] * 257)}]
}}"""


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arms.append(f"    if k == {i} return q{i}({'number(a)' if task in NUMERIC else 'a'})")
    lines = "\n".join(arms)
    return f"""fn number(a String) i64 {{
    const n = parse.I64(a) else {{ panic("number") }}
    n
}}

fn run(k i64, a String) i64 {{
{lines}
    0
}}

fn main(args [String]) i32 {{
    var k i64 = 0
    var out = ""
    for i, a in args {{
        if i == 0 {{
            k = number(a)
        }} else {{
            out += format.I64(run(k, a)) + "\\n"
        }}
    }}
    discard io.WriteStdoutText(out)
    0
}}
"""


def files():
    return {"suite.fn": "\n\n".join([HELPERS, *kernels().values(), driver()])}


def build(folder, tools):
    """The documented build. It has no optimization level to choose."""
    step([tools / TOOL, "build", "suite.fn", "-o", ARTIFACT], cwd=folder, timeout=600)
    return [ARTIFACT]
