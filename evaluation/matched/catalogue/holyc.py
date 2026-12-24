"""HolyC: the shared trees as one HolyC file, compiled by `hcc -O`.

HolyC is Terry A. Davis's language from TempleOS, and hcc is James Barford-Evans's compiler for it
on Linux and macOS. hcc writes the machine code and the object file itself, without an assembler, and
calls the system `cc` only to link that object with its own library (`libtos.a`) and the C library.
`-O` is its one optimization switch, off by default: it adds inlining and store forwarding.

The kernels are HolyC over `I64`, statement for statement: a declaration at a name's first
assignment, plain and compound assignment after it, and `return`. A string is `U8 *`, the argument
itself, and a byte widens to a signed 64-bit value in arithmetic. hcc binds operators as C does (TempleOS
binds some differently), so parentheses appear only where that would regroup the tree. `StrLen`
walks the string and returns a `U64`. Where a kernel does more than store the length, it is
therefore bound once as `I64 vlength`, which also keeps comparisons signed. The table is
`I64 vtable[257]` cleared with `MemSet`, because hcc's array initializer must list every item.

`+`, `-` and `*` wrap, `/` and `%` truncate, and nothing checks an index, as in C. A division by zero
stops the program with a signal. The driver is a `Main` with C's arguments, a `switch` on the task,
the library's `Atoi`, and HolyC's own print statement, a format string followed by its values, which
goes through C's buffered standard output. HolyC has no formatter; the layout is that of the
project's own tests: two spaces, a function's brace on its own line, other braces on the statement's.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "HolyC"
KEY = "holyc"
NOTE = (
    "TempleOS's language, compiled by hcc -O, which writes its own object files and links with the system cc. "
    "Signed overflow wraps and indices are not checked."
)
VERSION = "0.0.17-beta"
SOURCE = "https://github.com/Jamesbarford/holyc-lang/releases/tag/v0.0.17-beta-release"
REVISION = "150c0e4d4059d6433c833c528728f84608ff3d03"
LICENSE = "BSD-2-Clause"
TOOL = "bin/hcc"
DIGEST = "f754623e63e274487f21ec2626c0e7ae94315de57b57a615a51e761ab5bef83d"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDENT = "  "


def is_length(node):
    return isinstance(node, ast.Call) and ast.unparse(node) == "len(s)"


class Kernel(goose.Kernel):
    def __init__(self, task):
        super().__init__(task)
        nodes = list(ast.walk(ast.Module(self.nodes, [])))
        stored = sum(isinstance(n, ast.Assign) and is_length(n.value) for n in nodes)
        self.length = sum(map(is_length, nodes)) > stored

    def put(self, depth, line):
        self.lines.append(INDENT * depth + line)

    def expr(self, node):
        if is_length(node):
            return "vlength" if self.length else "StrLen(vs)"
        if isinstance(node, ast.Subscript):
            return f"v{node.value.id}[{self.expr(node.slice)}]"
        return super().expr(node)

    def assign(self, depth, target, value):
        name = self.expr(target)
        if isinstance(target, ast.Name) and target.id not in self.declared:
            self.declared.add(target.id)
            name = "I64 " + name
        self.put(depth, f"{name} = {value};")

    def tail(self, depth, rest):
        while len(rest) == 1 and isinstance(rest[0], ast.If):
            self.put(depth, f"}} else if ({self.expr(rest[0].test)}) {{")
            self.block(depth + 1, rest[0].body)
            rest = rest[0].orelse
        if rest:
            self.put(depth, "} else {")
            self.block(depth + 1, rest)
        self.put(depth, "}")

    def block(self, depth, nodes):
        for node in nodes:
            if isinstance(node, ast.While):
                self.put(depth, f"while ({self.expr(node.test)}) {{")
                self.block(depth + 1, node.body)
                self.put(depth, "}")
            elif isinstance(node, ast.If):
                self.put(depth, f"if ({self.expr(node.test)}) {{")
                self.block(depth + 1, node.body)
                self.tail(depth, node.orelse)
            elif ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "I64 vtable[257];")
                self.put(depth, "MemSet(vtable, 0, sizeof(vtable));")
            else:
                super().block(depth, [node])

    def render(self, index):
        self.put(0, f"I64 Q{index}({'I64 vn' if self.numeric else 'U8 *vs'})")
        self.put(0, "{")
        if self.length:
            self.put(1, "I64 vlength = StrLen(vs);")
        self.block(1, self.nodes)
        self.put(0, "}")
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arms.append(f"    case {i}: return Q{i}({'Atoi(a)' if task in NUMERIC else 'a'});")
    lines = "\n".join(arms)
    return f"""I64 Run(I64 k, U8 *a)
{{
  switch (k) {{
{lines}
    default: return 0;
  }}
}}

I32 Main(I32 argc, U8 **argv)
{{
  I64 k = Atoi(argv[1]);
  for (I64 i = 2; i < argc; ++i) {{
    "%ld\\n", Run(k, argv[i]);
  }}
  return 0;
}}
"""


def files():
    return {"suite.HC": "\n\n".join([*kernels().values(), driver()])}


def build(folder, tools):
    """`hcc -O`. The prefix is compiled in as /usr/local, so --install-dir names the tools folder."""
    step([tools / TOOL, "-O", f"--install-dir={tools}", "suite.HC", "-o", ARTIFACT], cwd=folder, timeout=600)
    return [ARTIFACT]
