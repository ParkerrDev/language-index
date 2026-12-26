"""H: the shared trees as one H file, compiled to native code by `hlc -O3 --no-gc`.

H (`.hln`) is a statically typed language with Ruby-like `def ... end` blocks that compiles
ahead of time through LLVM. Its author recommends `hlc -O3 --no-gc` for this suite (issue 5 of
the Language Index), so the build uses that mode: no collector is linked and every function is
checked to allocate nothing on a GC heap. H also has a default GC mode and a hybrid `@[nogc]`
mode; they are not measured here. Unannotated integer literals default to `I64`, so a tree
variable is a plain `vx = 0` at its first binding and every later store is the same statement.
The table is a `StaticArray[I64, 257]` from `.zero()`, and an `I64` indexes it directly.

A string kernel takes the argument as a `String`, whose `.len` is a `Usize` read in O(1) and
inlined at each use as `vs.len.to_i64`; a byte is `vs[vi].to_i64`. H's binding levels are C's
(equality looser than comparison), so Goose's parenthesizer applies unchanged, and `and`/`or`
short-circuit. `/` and `%` truncate like C. The final `return` is the function's tail value,
H's implicit return. The layout is `hlfmt`'s: two spaces, no semicolons, `end` closing blocks.

`--no-gc` forbids GC strings, so `std/env.args` and string interpolation are refused. The driver
reads the arguments through `hl_argc` and `hl_argv`, the entry points of H's own no-GC runtime,
declared as `std/process` declares them, and views each one as a `String` without copying.
Numbers are parsed with `std/str.parse_i64`, formatted with `std/arena_util`'s `FixedBuf` into a
stack buffer, and printed with `puts`. The kernels call nothing outside H.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "H"
KEY = "hlang"
NOTE = (
    "Native H from hlc -O3 --no-gc, the build its author recommends (H also has GC modes). "
    "A bad index aborts and signed overflow wraps."
)
VERSION = "0.5.3"
SOURCE = "https://github.com/hlangdev/h-lang/releases/tag/v0.5.3"
REVISION = "93e5376f66bf494cd5ea197ee05cb5b36eaaa9dd"
LICENSE = "Apache-2.0"
TOOL = "bin/hlc"
DIGEST = "76daf9b65dcae398c04a775a2627fc51034254596f01e9661a7c4049250ab8d2"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDENT = "  "
OPS = {**goose.OPS, ast.And: "and", ast.Or: "or"}


class Kernel(goose.Kernel):
    def put(self, depth, line):
        self.lines.append(INDENT * depth + line.removesuffix(";"))

    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "vs.len.to_i64"
        if isinstance(node, ast.Subscript):
            at = self.expr(node.slice)
            if node.value.id == "s":
                return f"vs[{at}].to_i64"
            return f"vtable[{at}]"
        if isinstance(node, ast.BoolOp):
            op = f" {OPS[type(node.op)]} "
            return op.join(self.operand(v, goose.level(node), True) for v in node.values)
        return super().expr(node)

    def assign(self, depth, target, value):
        self.declared.add(getattr(target, "id", None))
        self.put(depth, f"{self.expr(target)} = {value}")

    def tail(self, depth, rest):
        while len(rest) == 1 and isinstance(rest[0], ast.If):
            self.put(depth, f"elsif {self.expr(rest[0].test)}")
            self.block(depth + 1, rest[0].body)
            rest = rest[0].orelse
        if rest:
            self.put(depth, "else")
            self.block(depth + 1, rest)
        self.put(depth, "end")

    def block(self, depth, nodes):
        for node in nodes:
            if isinstance(node, ast.Return):
                self.put(depth, f"return {self.expr(node.value)}")
            elif isinstance(node, ast.While):
                self.put(depth, f"while {self.expr(node.test)}")
                self.block(depth + 1, node.body)
                self.put(depth, "end")
            elif isinstance(node, ast.If):
                self.put(depth, f"if {self.expr(node.test)}")
                self.block(depth + 1, node.body)
                self.tail(depth, node.orelse)
            elif ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "vtable = StaticArray[I64, 257].zero()")
            else:
                super().block(depth, [node])

    def render(self, index):
        arg = "vn: I64" if self.numeric else "vs: String"
        self.put(0, f"def q{index}({arg}) -> I64")
        *nodes, last = self.nodes
        if not isinstance(last, ast.Return):
            raise ValueError(ast.dump(last))
        self.block(1, nodes)
        self.put(1, self.expr(last.value))
        self.put(0, "end")
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


HEAD = """import "std/str" as str
import "std/arena_util" as au

extern "C" def c_argc() -> I32 = "hl_argc"
extern "C" def c_argv(idx: I32) -> Ptr[U8] = "hl_argv"

@[repr(C)]
struct Text
  ptr: Ptr[U8]
  len: Usize
end"""


def dispatch():
    arms = []
    for i, task in enumerate(TASKS):
        arg = "str.parse_i64(a) ?? 0" if task in NUMERIC else "a"
        arms.append(f"  when {i}\n    q{i}({arg})")
    lines = "\n".join(arms)
    return f"""def run(k: I64, a: String) -> I64
  match k
{lines}
  else
    0
  end
end"""


def driver():
    return f"""def arg(i: I32) -> String
  p = c_argv(i)
  n: Usize = 0
  while p[n] != 0
    n += 1
  end
  bitcast[String](Text.new(p, n))
end

{dispatch()}

def main() -> I32
  k = str.parse_i64(arg(1)) ?? 0
  buf = StaticArray[U8, 32].zero()
  i: I32 = 2
  while i < c_argc()
    out = au.fixed_buf_from_slice(buf.as_slice)
    out.append_i64(run(k, arg(i)))
    puts(bitcast[String](out.written()))
    i += 1
  end
  0
end
"""


def files():
    return {"suite.hln": "\n\n".join([HEAD, *kernels().values(), driver()])}


def build(folder, tools):
    """`hlc -O3 --no-gc`, the author's recommended build: LLVM at -O3 with no collector linked."""
    # H_HOME names the std/ and runtime folder of this toolchain; HOME keeps its caches here.
    env = {"H_HOME": str(tools / "share" / "h"), "HOME": str(folder / ".hlang" / "home")}
    args = [tools / TOOL, "-O3", "--no-gc", "suite.hln", "-o", ARTIFACT]
    step(args, cwd=folder, env=env, timeout=600)
    return [ARTIFACT]
