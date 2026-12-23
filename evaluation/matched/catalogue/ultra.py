"""Ultra: the shared trees as one UltraLang file, compiled to native code by `ultrac build --native`.

UltraLang (`.ultra`) is a line-based language in which every `io` function works on `i64` values.
A block opens with `if` or `while` and closes with `end`, and a call is its name followed by its
arguments. The kernels are `io` functions, statement for statement: a plain `vx = 0` at a name's
first binding and at every later store, `+=`, `-=` and `*=` (there is no `/=` or `%=`), and the last
line as the function's value. The table is `array i64 257`, which starts zeroed. A string is a `bytes` buffer: `vs[vi]`
is the byte as an integer and `bytes_len vs` its length. All six comparisons share one level of
precedence; the rest bind as in C, so parentheses appear only where that would regroup the tree.
A minus sign is written on literals only, so negating a variable is `neg vx`.

`/` and `%` truncate as in C, and dividing by zero gives 0. `+`, `-` and `*` wrap. An index out of
range reads 0.
`ultrac build --native` is the project's self-hosted compiler: it writes a static executable with no
libc, assembler or linker. The driver copies each argument into a `bytes` buffer, because `arg_ptr` is a bare
address, parses numbers with the builtin `parse_i64`, and prints with `println`.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "Ultra"
KEY = "ultra"
NOTE = (
    "UltraLang compiled to a static executable by its self-hosted compiler, ultrac --native. "
    "Signed overflow wraps and an index out of range reads 0."
)
VERSION = "0.83.0"
SOURCE = "https://github.com/leostera/ultralang/releases/tag/v0.83.0"
REVISION = "53fae9faa2dcff69c7b78df326841ebe537624a0"
LICENSE = "NOASSERTION"
TOOL = "bin/ultrac"
DIGEST = "9ca8a02eb040202811ccba2cbb112cee3261f823265a2fc129e5600a5120b87b"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDENT = "  "


class Kernel(goose.Kernel):
    def put(self, depth, line):
        self.lines.append(INDENT * depth + line.removesuffix(";"))

    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "bytes_len vs"
        if isinstance(node, ast.Subscript):
            name = "vs" if node.value.id == "s" else "vtable"
            return f"{name}[{self.expr(node.slice)}]"
        if isinstance(node, ast.UnaryOp) and not isinstance(node.operand, ast.Constant):
            return f"neg {self.operand(node.operand, goose.ATOM, False)}"
        if isinstance(node, ast.Compare):
            parts = [node.left, *node.comparators]
            if any(isinstance(part, ast.Compare) for part in parts):
                raise ValueError(ast.dump(node))
        return super().expr(node)

    def assign(self, depth, target, value):
        self.put(depth, f"{self.expr(target)} = {value}")

    def tail(self, depth, rest):
        while len(rest) == 1 and isinstance(rest[0], ast.If):
            self.put(depth, f"elif {self.expr(rest[0].test)}")
            self.block(depth + 1, rest[0].body)
            rest = rest[0].orelse
        if rest:
            self.put(depth, "else")
            self.block(depth + 1, rest)
        self.put(depth, "end")

    def block(self, depth, nodes):
        for node in nodes:
            if isinstance(node, ast.While):
                self.put(depth, f"while {self.expr(node.test)}")
                self.block(depth + 1, node.body)
                self.put(depth, "end")
            elif isinstance(node, ast.If):
                self.put(depth, f"if {self.expr(node.test)}")
                self.block(depth + 1, node.body)
                self.tail(depth, node.orelse)
            elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.FloorDiv | ast.Mod):
                value = ast.BinOp(node.target, node.op, node.value)
                self.assign(depth, node.target, self.expr(value))
            elif ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "vtable = array i64 257")
            else:
                super().block(depth, [node])

    def render(self, index):
        self.put(0, f"io q{index} ({'vn' if self.numeric else 'vs:bytes'})")
        *nodes, last = self.nodes
        if not isinstance(last, ast.Return):
            raise ValueError(ast.dump(last))
        self.block(1, nodes)
        self.put(1, self.expr(last.value))
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arg = "(parse_i64 (bytes_ptr a) (bytes_len a))" if task in NUMERIC else "a"
        arms.append(f"    {i} => return q{i} {arg}")
    lines = "\n".join(arms)
    return f"""io run (k, a:bytes)
  match k
{lines}
    _ => return 0
  end
  0

io main ()
  k = parse_i64 (arg_ptr 0) (arg_len 0)
  n = arg_count
  a = bytes_new 64
  for i 1 n
    bytes_clear a
    bytes_push a (arg_ptr i) (arg_len i)
    println (run k a)
  end
  0
"""


def files():
    return {"suite.ultra": "\n\n".join([*kernels().values(), driver()])}


def build(folder, tools):
    """`ultrac build --native`, which has no optimization switch."""
    args = ["build", "--native", "suite.ultra", "--lib-dir", tools / "lib", "-o", ARTIFACT]
    step([tools / TOOL, *args], cwd=folder, timeout=600)
    return [ARTIFACT]
