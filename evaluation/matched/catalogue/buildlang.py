"""BuildLang: the shared trees as concise BuildLang colon functions over i64 and &str, built natively at -O 3.

BuildLang's default integer type is checked signed 64-bit `i64` with C-compatible truncating
division (`/`) and remainder (`%`), short-circuit `&&` and `||`, postfix `++`/`--`, and
stack-allocated `[257]table` zeroed `i64` arrays. Top-level colon-equation functions (`q0 n:...`
for `i64`, `q12 s:...` inferred as `&str` when indexed or measured with `$s`) default the return
type to `i64` and bind a mutable local on its first `=` assignment in lexical scope. `$s` reads the
O(1) byte length as `i64`, and `s[i]` widens one unsigned byte of `&str` to `i64` with bounds
checking. Each function sits on one canonical line that `buildc fmt` preserves unchanged, keeping
every shared variable name from the tree. Built with `buildc Suite.bld -O 3 -o suite`, the
documented release build (`README.md`), which links a zero-libc freestanding x86-64 ELF binary
when the module uses only integer, slice, argument, and buffered standard-output operations.
"""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from ..emit import body
from . import step

NAME = "BuildLang"
KEY = "buildlang"
NOTE = "Self-hosted effect-typed systems compiler built at -O 3 into a freestanding zero-libc ELF; checked 64-bit integers and bounds."
VERSION = "2.11.2"
SOURCE = "https://github.com/HarperZ9/buildlang"
REVISION = "a6cff4d85a0522ce7acb2b4b89611bbff77aaef2"
LICENSE = "AGPL-3.0-only"
TOOL = "bin/buildc"
DIGEST = "c50f446f9ed9e398b619127b87bbd0b3ce4dc7212764d90c168e9986b46753a7"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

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
LEVEL = {
    ast.Or: 1,
    ast.And: 2,
    ast.Eq: 3,
    ast.NotEq: 3,
    ast.Lt: 3,
    ast.LtE: 3,
    ast.Gt: 3,
    ast.GtE: 3,
    ast.Add: 4,
    ast.Sub: 4,
    ast.Mult: 5,
    ast.FloorDiv: 5,
    ast.Mod: 5,
}
UNARY, ATOM = 7, 8


def level(node):
    if isinstance(node, (ast.BoolOp, ast.BinOp)):
        return LEVEL[type(node.op)]
    if isinstance(node, ast.Compare):
        return LEVEL[type(node.ops[0])]
    if isinstance(node, ast.UnaryOp):
        return UNARY
    return ATOM


def starts_negative(stmt):
    return (
        isinstance(stmt, ast.Return)
        and isinstance(stmt.value, ast.UnaryOp)
        and isinstance(stmt.value.op, ast.USub)
    )


class Kernel:
    def __init__(self, task):
        self.nodes = body(task)
        self.numeric = task in NUMERIC

    def operand(self, node, parent, tight):
        text = self.expr(node)
        weaker = level(node) < parent or (tight and level(node) == parent)
        return f"({text})" if weaker else text

    def expr(self, node):
        if isinstance(node, ast.Constant):
            return str(node.value)
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "$s"
        if isinstance(node, ast.Subscript):
            return f"{node.value.id}[{self.expr(node.slice)}]"
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return "-" + self.operand(node.operand, UNARY, False)
        if isinstance(node, ast.BoolOp):
            op = OPS[type(node.op)]
            return op.join(self.operand(v, level(node), True) for v in node.values)
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, op, right = node.left, node.ops[0], node.comparators[0]
        elif isinstance(node, ast.BinOp):
            left, op, right = node.left, node.op, node.right
        else:
            raise ValueError(ast.dump(node))
        compare = isinstance(node, ast.Compare)
        mine = level(node)
        return (
            f"{self.operand(left, mine, compare)}"
            f"{OPS[type(op)]}"
            f"{self.operand(right, mine, True)}"
        )

    def open_if(self, node):
        if isinstance(node, ast.If):
            return not node.orelse or (len(node.orelse) == 1 and self.open_if(node.orelse[0]))
        return isinstance(node, ast.While) and len(node.body) == 1 and self.open_if(node.body[0])

    def block(self, statements, top=False):
        rows = []
        for idx, st in enumerate(statements):
            last = top and idx == len(statements) - 1
            row = self.statement(st, last)
            if row:
                if idx + 1 < len(statements) and starts_negative(statements[idx + 1]) and not row.endswith("}"):
                    row += ";"
                rows.append(row)
        return rows

    def inner(self, statements):
        rows = self.block(statements, False)
        return " " + rows[0] if len(rows) == 1 else "{" + " ".join(rows) + "}"

    def statement(self, st, last):
        if isinstance(st, ast.Return):
            val = self.expr(st.value)
            return val if last else f"return {val}"
        if isinstance(st, ast.While):
            return f"while {self.expr(st.test)}{self.inner(st.body)}"
        if isinstance(st, ast.If):
            then = self.inner(st.body)
            if not st.orelse:
                return f"if {self.expr(st.test)}{then}"
            if not then.startswith("{") and len(st.body) == 1 and self.open_if(st.body[0]):
                then = "{" + then.strip() + "}"
            els = self.inner(st.orelse)
            if then.endswith("}"):
                return f"if {self.expr(st.test)}{then}else{els}"
            return f"if {self.expr(st.test)}{then} else{els}"
        if isinstance(st, ast.AugAssign):
            val = self.expr(st.value)
            op = OPS[type(st.op)]
            if val == "1" and op in ("+", "-"):
                return f"{st.target.id}{op}{op}"
            return f"{st.target.id}{op}={val}"
        if isinstance(st, ast.Assign) and len(st.targets) == 1:
            target = st.targets[0]
            if isinstance(target, ast.Name) and target.id == "table":
                return "[257]table"
            val = self.expr(st.value)
            if isinstance(target, ast.Subscript):
                return f"table[{self.expr(target.slice)}]={val}"
            return f"{target.id}={val}"
        raise ValueError(ast.dump(st))

    def render(self, index):
        param = "n" if self.numeric else "s"
        return f"q{index} {param}:" + " ".join(self.block(self.nodes, True))


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


@cache
def files():
    body_text = "\n".join(kernels().values())
    arms = [
        f"            {i} => q{i}({'a.parse_int()' if task in NUMERIC else '&a'}),"
        for i, task in enumerate(TASKS)
    ]
    drv = (
        "\n\nfn main() ~ Console + Environment {\n"
        "    c := args_count();\n"
        "    if c < 2 {\n"
        "        return;\n"
        "    }\n"
        "    k := args_get(1).parse_int();\n"
        "    idx := 2;\n"
        "    while idx < c {\n"
        "        let a: String = args_get(idx);\n"
        "        ans := match k {\n"
        + "\n".join(arms)
        + "\n            _ => 0,\n"
        "        };\n"
        '        println!("{}", ans);\n'
        "        idx += 1;\n"
        "    }\n"
        "}\n"
    )
    return {"Suite.bld": body_text + drv}


def build(folder, tools):
    step([tools / TOOL, "Suite.bld", "-O", "3", "-o", ARTIFACT], folder)
    return [folder / ARTIFACT]
