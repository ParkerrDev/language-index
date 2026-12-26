"""Kit Lang. Lower each loop to a tail call with its live variables as arguments."""

import ast
from functools import cache
import os

from ..cases import NUMERIC, TASKS
from ..functional import Emitter, indent, live, writes
from . import step, verify

NAME = "Kit"
DISPLAY = "Kit Lang"
KEY = "kitlang"
NOTE = "Native Kit release build with Zig 0.16.0. Loops are tail calls and the table uses List.set."
VERSION = "2026.7.12"
SOURCE = "https://gitlab.com/kit-lang/kit-lang/-/releases/v2026.7.12"
REVISION = "70a635005a394fbc5f591722a8b8784274018ca2"
LICENSE = "MIT"
TOOL = "bin/kit"
DIGEST = "fda9aed5946467ef4db5372dff48fdcc927664923a536c78a3facb8c0fd9606c"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}


class Kernel(Emitter):
    def expr(self, node, env):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return f"(0 - {self.expr(node.operand, env)})"
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return f"(String.length {env['s']})"
        if isinstance(node, ast.Subscript):
            index = self.expr(node.slice, env)
            if node.value.id == "s":
                return f"(Option.unwrap (String.byte-at {env['s']} {index}))"
            return f"(Option.unwrap (List.nth {index} {env['table']}))"
        return super().expr(node, env)

    def binary(self, op, args):
        if op in ("mod", "/"):
            return self.call("Int.mod" if op == "mod" else "Int.div", args)
        op = {"=": "==", "and": "&&", "or": "||"}.get(op, op)
        return "(" + f" {op} ".join(args) + ")"

    def assignment(self, st, env):
        target = st.target if isinstance(st, ast.AugAssign) else st.targets[0]
        if isinstance(target, ast.Name) and target.id == "table":
            return "table", "List.replicate 257 0"
        return super().assignment(st, env)

    def call(self, target, arguments):
        if target == "put":
            table, index, value = arguments
            return f"(List.set {index} {value} {table})"
        return super().call(target, arguments)

    def bind(self, name, value, rest, kind="i64"):
        return f"{name} = {value}\n{rest}"

    def choice(self, test, value, old):
        return f"if {test} then {value} else {old}"

    def branch(self, test, yes, no):
        return f"if {test} then\n{indent(yes)}\nelse\n{indent(no)}"

    def function(self, name, args, result, code):
        types = {"s": "String", "table": "[Int]"}
        signature = ", ".join(f"v{k}: {types.get(k, 'Int')}" for k in args)
        return f"{name} = fn({signature}) =>\n{indent(code)}"

    def loop(self, node, rest, env, end, parent):
        # A loop with one live result returns it directly. This keeps nested loops
        # self-recursive, so stack use need not grow with the product of their bounds.
        if len(writes(node.body) & live(rest, end.live)) == 1 and not any(
            isinstance(n, ast.Return) for n in ast.walk(node)
        ):
            return super().loop(node, rest, env, end, parent)
        # Pass the continuation's inputs too. Both loop exits return the kernel result.
        key = self.fresh(self.name + "loop")
        args = sorted(env.keys() & live([node, *rest], end.live))
        nested = {n: "v" + n for n in args}

        def again(state):
            return self.call(key, [state[n] for n in args])

        again.live = set(args)
        body = self.block(node.body, nested, again, parent)
        after = self.block(rest, nested, end, parent)
        code = self.branch(self.expr(node.test, nested), body, after)
        self.helpers.append(self.function(key, args, "Int", code))
        return again(env)


@cache
def kernels():
    return {task: Kernel(DISPLAY, task).render(task) for task in TASKS}


def files():
    arms = "\n".join(f"  | {i} -> q{i} {'(number a)' if task in NUMERIC else 'a'}" for i, task in enumerate(TASKS))
    driver = """number = fn(a: String) => Result.unwrap (Int.parse a)

dispatch = fn(k: Int, a: String) =>
  match k
""" + arms + """
  | _ -> 0

main = fn(env) =>
  k = number (Option.unwrap (List.nth 1 env.args))
  List.each (fn(a) => println (dispatch k a)) (List.drop 2 env.args)
"""
    return {"suite.kit": "\n\n".join(["module Suite", *kernels().values(), driver])}


def build(folder, tools):
    verify(tools / "zig/zig", "2317bbb91798556d9d0f38aabdac23db83f0979b25f767259ae474546724087c", "Zig 0.16.0")
    home = folder / ".kit-home"
    home.mkdir(exist_ok=True)
    (home / "std").symlink_to(tools / "std", target_is_directory=True)
    env = {"KIT_HOME": str(home), "PATH": str(tools / "zig") + os.pathsep + os.environ["PATH"]}
    step([tools / TOOL, "build", "--release", "suite.kit", "-o", ARTIFACT], cwd=folder, env=env)
    return [ARTIFACT]
