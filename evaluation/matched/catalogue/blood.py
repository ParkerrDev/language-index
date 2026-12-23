"""Blood: the shared trees as one Blood package, compiled to native code by `blood build`.

Blood is a systems language with ownership checking and no garbage collector. `blood build`
makes a release build unless `--dev` is given, so the build passes `--release` only to say so.
Release builds keep Blood's default overflow checks: `+ - *` on an `i64` trap rather than wrap.
Blood has no default type for a bare integer literal (an unconstrained one is refused as
`untyped_literal`), so every tree variable is an `i64`, the signed 64-bit type of Blood's own
examples, written at its first binding (`let` is mutable in Blood, so there is no `var`).

Blood has no `as` and indexes with a `u64`, so an index is `i.to_u64()` and a byte read from the
argument is widened with `.to_i64()`, as V's port writes `i64(...)`. A string kernel takes the
argument as `[u8]`, whose `.len()` is O(1) and inlined at each use. The table is `[i64; 257]`.
The final `return` is the function's tail value, Blood's style. Blood's binding levels are C's
(equality looser than comparison), so Goose's parenthesizer applies unchanged, and `&&`/`||`
short-circuit. `/` and `%` truncate like C. Blood has no formatter yet (`blood fmt` reports that
formatting is not implemented), so the layout follows the guide and the repository: four spaces,
no semicolons. The driver reads `std.os.args()` under `provide { std.sys.Host }`, parses numbers
with `std.num.parse_i64` and writes the answers through one `std.bytes.Bytes` buffer.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "Blood"
KEY = "blood"
NOTE = (
    "Native Blood from blood build, a release build. Integer overflow and a bad index trap, "
    "the defaults that release builds keep."
)
VERSION = "0.0.19"
SOURCE = "https://github.com/anomalyco/blood/releases/tag/v0.0.19"
REVISION = "2d107f137191b2c89b36998034017627a48fbf34"
LICENSE = "MIT"
TOOL = "blood"
DIGEST = "64eca06fd298496edcc7b99600f6f7dbee20939b64cfa46b2c255155e76c573d"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDEX = "{}.to_u64()"


class Kernel(goose.Kernel):
    def put(self, depth, line):
        self.lines.append(goose.INDENT * depth + line.removesuffix(";"))

    def index(self, node):
        text = self.expr(node)
        if isinstance(node, ast.Constant):
            return f"{text}u64"
        if goose.level(node) < goose.ATOM:
            text = f"({text})"
        return INDEX.format(text)

    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "vs.len().to_i64()"
        if isinstance(node, ast.Subscript):
            at = self.index(node.slice)
            if node.value.id == "s":
                return f"vs[{at}].to_i64()"
            return f"vtable[{at}]"
        return super().expr(node)

    def assign(self, depth, target, value):
        if isinstance(target, ast.Subscript) or target.id in self.declared:
            return self.put(depth, f"{self.expr(target)} = {value}")
        self.declared.add(target.id)
        self.put(depth, f"let {self.expr(target)}: i64 = {value}")

    def block(self, depth, nodes):
        for node in nodes:
            if ast.unparse(node) == "table = [0] * 257":
                self.put(depth, "let vtable: [i64; 257] = [0; 257]")
            else:
                super().block(depth, [node])

    def render(self, index):
        arg = "vn: i64" if self.numeric else "vs: [u8]"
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
        arg = "std.num.parse_i64(a)?" if task in NUMERIC else "a"
        arms.append(f"        {i} => q{i}({arg}),")
    lines = "\n".join(arms)
    return f"""fn run(k: i64, a: str) -> i64 fails {{ std.Malformed, std.Overflow }} {{
    match k {{
{lines}
        _ => 0,
    }}
}}

pub fn main() -> u8 {{
    provide {{ std.sys.Host }} {{
        let args: Vec<str> = std.os.args()
        let out: std.bytes.Bytes = std.bytes.Bytes.new()
        try {{
            let k: i64 = std.num.parse_i64(args[0])?
            for i in 1..args.len() {{
                out.push_i64(run(k, args[i])?)
                out.push_byte('\\n')
            }}
            std.sys.Stdio.write_out(out.view_of())?
            0
        }} catch {{
            std.Malformed {{ .. }} | std.Overflow {{ .. }} | std.sys.IoError {{ .. }} => 1,
        }}
    }}
}}
"""


def files():
    manifest = 'Package {\n    name: "suite"\n    src: "."\n    entry: "suite.main"\n}\n'
    program = "\n\n".join(["namespace suite", *kernels().values(), driver()])
    return {"package.blood": manifest, "suite.blood": program}


def build(folder, tools):
    """`blood build --release`, the default release build, which links with the host Clang."""
    # Blood keeps its object and plan caches under $HOME/.cache/blood; keep them in the build folder.
    env = {"HOME": str(folder / ".blood" / "home")}
    step([tools / TOOL, "build", "--release", "-o", ARTIFACT], cwd=folder, env=env, timeout=600)
    return [ARTIFACT]
