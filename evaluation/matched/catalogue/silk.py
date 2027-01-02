"""Silk: emit each shared tree as a function in one native executable.

Use ordinary signed i64 operations (division truncates toward zero), widen
str bytes and lengths to i64, and give each call its own zeroed [257]i64.
Only the standard library conversion of main's raw argv needs unsafe.
Use the documented single-file -O2 build with the default direct backend
and its default optimized bounds policy: https://silklang.org/docs/tools/compiler
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from ..emit import body
from . import step

NAME, KEY = "Silk", "silk"
NOTE = "Native direct backend at -O2. Signed i64 arithmetic and byte-indexed str."
VERSION = "0.1.0-dev.14046+g8b83a55afb99"
REVISION = "8b83a55afb992a5aa2a6193a360e1d9c605c7358"
SOURCE, LICENSE, TOOL = "https://github.com/silk-lang/silk", "MIT", "bin/silk"
DIGEST = "dbf8a5a45f1f2d013bddf4f72f36da23aa5b6757973bc4f68525953a349c4baa"
ARTIFACT, LAUNCH, RUN_ENV = "suite", ["./suite"], {}

OPS = {
    ast.Or: ("||", 1), ast.And: ("&&", 2),
    ast.Eq: ("==", 3), ast.NotEq: ("!=", 3),
    ast.Lt: ("<", 4), ast.LtE: ("<=", 4), ast.Gt: (">", 4), ast.GtE: (">=", 4),
    ast.Add: ("+", 5), ast.Sub: ("-", 5),
    ast.Mult: ("*", 6), ast.FloorDiv: ("/", 6), ast.Mod: ("%", 6),
}


def expr(node, outer=0):
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):  # len(s)
        return "@cast<i64>(s.len)"
    if isinstance(node, ast.Subscript):
        item = f"{node.value.id}[{expr(node.slice)}]"
        return f"@cast<i64>({item})" if node.value.id == "s" else item
    if isinstance(node, ast.UnaryOp):
        return "-" + expr(node.operand, 7)
    if isinstance(node, ast.BoolOp):
        op, level = OPS[type(node.op)]
        text = f" {op} ".join(expr(v, level) for v in node.values)
    elif isinstance(node, (ast.BinOp, ast.Compare)):
        if isinstance(node, ast.Compare):
            op_node, = node.ops
            right, = node.comparators
        else:
            op_node, right = node.op, node.right
        op, level = OPS[type(op_node)]
        text = f"{expr(node.left, level)} {op} {expr(right, level + 1)}"
    else:
        raise ValueError(ast.dump(node))
    return f"({text})" if level < outer else text


def block(statements, names, depth=1):
    names = names.copy()
    pad = "  " * depth
    for index, st in enumerate(statements):
        if isinstance(st, ast.Return):
            yield pad + "return " + expr(st.value)
        elif isinstance(st, ast.Assign):
            target, = st.targets
            name = expr(target)
            if name == "table":
                yield pad + "var table: [257]i64 = {}"
                continue
            if isinstance(target, ast.Name) and name not in names:
                names.add(name)
                # Silk rejects var bindings that are never subsequently written.
                mutable = any(
                    isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)
                    for later in statements[index + 1:] for n in ast.walk(later)
                )
                binding = "var" if mutable else "const"
                name = f"{binding} {name}: i64"
            yield pad + f"{name} = {expr(st.value)}"
        elif isinstance(st, ast.AugAssign):
            yield pad + f"{expr(st.target)} {OPS[type(st.op)][0]}= {expr(st.value)}"
        elif isinstance(st, (ast.If, ast.While)):
            keyword = "if" if isinstance(st, ast.If) else "while"
            yield pad + f"{keyword} ({expr(st.test)}) {{"
            yield from block(st.body, names, depth + 1)
            if st.orelse:
                yield pad + "} else {"
                yield from block(st.orelse, names, depth + 1)
            yield pad + "}"
        else:
            raise ValueError(ast.dump(st))


@cache
def kernels():
    result = {}
    for i, task in enumerate(TASKS):
        param = "n: i64" if task in NUMERIC else "s: str"
        result[task] = "\n".join([f"fn q{i}({param}) -> i64 {{", *block(body(task), set()), "}"])
    return result


HEAD = """import std.collections.bytes { ByteBuf }
import std.env
import std.io
import std.mem.system { SystemAllocator }
import std.text

fn number(s: str) -> i64 {
  return match text.parseI64(s) {
    .Some(n) => n,
    .None => 0,
  }
}"""

MAIN = r"""fn main(argc: i32, argv: **u8) -> i32 {
  if (argc < 2) { return 1 }
  const system = SystemAllocator.new()
  const alloc = system.allocRef()
  const args = match unsafe { env.argsFromMain(alloc, argc, argv) } {
    .Ok(items) => items,
    .Err(_) => { return 1 },
  }
  const inputs = args.asSlice()
  const k = number(inputs[1])
  var out = ByteBuf.new(alloc)
  for (var i: usize = 2; i < inputs.len; i++) {
    const a = inputs[i]
    const answer = match k {
%s
      _ => { return 1 },
    }
    match out.pushI64(answer) {
      .Ok(_) => {},
      .Err(_) => { return 1 },
    }
    match out.pushStr("\n") {
      .Ok(_) => {},
      .Err(_) => { return 1 },
    }
  }
  io.print(out.asStr())
  return 0
}"""


def files():
    arms = []
    for i, task in enumerate(TASKS):
        arg = "number(a)" if task in NUMERIC else "a"
        arms.append(f"      {i} => q{i}({arg}),")
    parts = [HEAD, *kernels().values(), MAIN % "\n".join(arms)]
    return {"suite.silk": "\n\n".join(parts) + "\n"}


def build(folder, tools):
    step([tools / TOOL, "-O2", "-o", ARTIFACT, "suite.silk"], cwd=folder)
    return [ARTIFACT]
