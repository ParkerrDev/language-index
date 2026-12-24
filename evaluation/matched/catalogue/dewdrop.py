"""Dewdrop: the shared trees as one Dew file, compiled and linked by `dew build --opt release`.

Dew is the language and Dewdrop its self-hosted compiler, which writes a static x86-64 executable
with its own linker and no libc. The kernels are Dew over `I64`, statement for statement: `let` at a
name's only assignment, `var` when it is stored again, and the last line as the function's value.
Dew has no compound assignment, so `x += y` is `x = x + y`. Binary operators bind as in C, and
parentheses appear only where that would regroup the tree. A bare integer literal is an `I32` unless
the text to its left fixes the type, so a literal that opens a binding or an operation is written
`0i64`.

A string is a `StrView`, the borrowed view the handbook prefers for read-only bytes. Its length is a
`U32`, its bytes are `U8`, arrays take only `U32` indices, and nothing converts implicitly. Three
one-line functions make those conversions: `length`, `byte` and `index`. `index` goes through the
checked narrowing, so an index that does not fit in a `U32` traps like any other bad index; it timed
the same as the truncating one. The table is an `Array<I64>` filled by the library's `array_repeat`.

`+`, `-` and `*` wrap by definition. A bad index and a division by zero trap in the release build
too. The driver reads arguments with `Args::get` and `parse_i64_decimal_bytes`, collects every answer
in one byte array and writes it once. The text is what `dew fmt` leaves unchanged.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "Dewdrop"
KEY = "dewdrop"
NOTE = (
    "Dew compiled by its self-hosted compiler, dew build --opt release, to a static executable without libc. "
    "Signed overflow wraps and a bad index traps."
)
VERSION = "0.6.0"
SOURCE = "https://github.com/dewdrop-org/dewdrop/releases/tag/v0.6.0"
REVISION = "16c06df1af6630751ebae176bc8773054f3664ee"
LICENSE = "LicenseRef-MITNC-1.0"
TOOL = "dewdrop"
DIGEST = "d96cf7ea9e4b2cea0be715aa65170fb7ef5b17ca2801e372983e0229e58adbcd"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}


def suffixed(node):
    """A literal, or a negated one, that nothing to its left gives a type."""
    if isinstance(node, ast.UnaryOp):
        node = node.operand
    return isinstance(node, ast.Constant)


class Kernel(goose.Kernel):
    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "length(vs)"
        if isinstance(node, ast.Subscript):
            at = self.expr(node.slice)
            return f"byte(vs, {at})" if node.value.id == "s" else f"vtable[index({at})]"
        return super().expr(node)

    def operand(self, node, parent, tight):
        text = super().operand(node, parent, tight)
        return text + "i64" if node in self.leading else text

    def assign(self, depth, target, value):
        name = self.expr(target)
        if isinstance(target, ast.Subscript) or target.id in self.declared:
            return self.put(depth, f"{name} = {value};")
        self.declared.add(target.id)
        self.put(depth, f"{'var' if target.id in self.mutable else 'let'} {name} = {value};")

    def block(self, depth, nodes):
        for node in nodes:
            if isinstance(node, ast.AugAssign):
                value = ast.BinOp(node.target, node.op, node.value)
                self.assign(depth, node.target, self.expr(value))
            elif ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "let vtable: Array<I64> = [];")
                self.put(depth, "array_repeat(&vtable, 0, 257);")
            elif isinstance(node, ast.Assign) and suffixed(node.value) and self.first(node.targets[0]):
                self.assign(depth, node.targets[0], self.expr(node.value) + "i64")
            else:
                super().block(depth, [node])

    def first(self, target):
        return isinstance(target, ast.Name) and target.id not in self.declared

    def render(self, index):
        self.leading = {
            n.left
            for n in ast.walk(ast.Module(self.nodes, []))
            if isinstance(n, ast.BinOp | ast.Compare) and suffixed(n.left)
        }
        self.put(0, f"fn q{index}({'vn: I64' if self.numeric else 'vs: StrView'}) -> I64 {{")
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


HELPERS = """fn index(i: I64) -> U32 {
    u32_from_usize(usize_from_u64(reinterpret::<U64>(i)))
}

fn byte(s: StrView, i: I64) -> I64 {
    reinterpret::<I64>(u64_from_u8(s[index(i)]))
}

fn length(s: StrView) -> I64 {
    reinterpret::<I64>(u64_from_u32(s.len))
}"""


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arms.append(f"        {i} => q{i}({'number(a)' if task in NUMERIC else 'a'})")
    lines = "\n".join(arms)
    return f"""fn number(a: &Array<U8>) -> I64 {{
    match parse_i64_decimal_bytes(a) {{
        Some(n) => n
        None => 0
    }}
}}

fn run(k: I64, a: &Array<U8>) -> I64 {{
    match k {{
{lines}
        _ => 0
    }}
}}

pub fn main() -> I32 {{
    let task: Array<U8> = [];
    Args::get(1, &task);
    let k = number(&task);
    let out: Array<U8> = [];
    let count = Args::count();
    var i = 2u32;
    while i < count {{
        let a: Array<U8> = [];
        Args::get(i, &a);
        append_i64_decimal(&out, run(k, &a));
        out.push(10);
        i = i + 1;
    }}
    write_bytes(&out);
    0
}}
"""


def files():
    return {"suite.dew": "\n\n".join([HELPERS, *kernels().values(), driver()])}


def build(folder, tools):
    """The documented release build. `dew` finds the compiler, linker and library beside itself."""
    step([tools / "dew", "build", "--opt", "release", "-o", ARTIFACT, "suite.dew"], cwd=folder, timeout=600)
    return [ARTIFACT]
