"""Zed: the shared trees as one Zed file, compiled to a native program by `zedc build`.

Zed (Luke Hutchison's dataflow language, https://github.com/ZedPL/zedc, not the editor) has no
mutable places: a name is bound once and a block runs in dependency order. Its documented
sequential construct is `loop`, and every shared `while` becomes one. `initial vx = e;` declares a
value the loop carries, `while c;` is the test before each step, a bare `vx` reads the value from
the previous step and `vx' = e;` defines the one of this step, which later statements read as
`vx'`. A step may write `vx'` once on a path, so a tree that stores a name again in the same step
binds the earlier values to `vx1`, `vx2` and so on, and an `if` that changes such a name is an
if-expression. Inside an arm of an `if`, a value the arm reads again is bound to such a local
before it is stored, because zedc 0.9.0 reads the old value there when it is asked for a `vx'` that
only the `else` arm defines. Names a step does not store carry over by themselves. A loop with one
result ends in the bare `vx'`; one with several exposes them as fields (`initial .vx`) that the
caller destructures, the two read-out forms of the style guide.

`return` in Zed exports a block's value and does not jump. A `return` inside a loop therefore sets
`vdone'` and `vresult'`, the explicit flag the style guide asks for, the rest of that step moves
into the `else`, and the loop's test starts with `!vdone`. Outside loops, the statements after an
early return move into the `else` in the same way.

`int` is Zed's normal integer. It is exact: 64-bit arithmetic that moves to a big integer instead
of overflowing. `div` and `mod` are Euclidean, which agrees with the study's for its operands, and
the checker proves each divisor nonzero. A failed index is a value (`#outOfBounds`) that must be
handled, so three helpers, written as in the style guide and the project's own programs, read a
byte, read the table and write the table with their bounds checks. The table is an `[int]` of 257
that the runtime updates in place while it has one owner. A string is the argument's `Bytes`.

`zedc fmt --check` holds the layout. The build is plain `zedc build`, whose default is
`--opt release`. The release archives do not contain the static runtime that `zedc build` links,
so the tools folder also has `lib/zed/libzed_aot_rt.a`, built by the same zedc from the runtime
sources of its tag and found there by its documented lookup. Nothing in these loops is parallel,
so no worker thread starts and no thread setting is used.
"""

import ast
from functools import cache
from hashlib import sha256
import re

from ..cases import NUMERIC, TASKS
from ..emit import body
from ..functional import live, writes
from . import step

NAME = "Zed"
KEY = "zed"
NOTE = (
    "The dataflow language from ZedPL, not the editor. Compiled by zedc build at its release"
    " default. A while is Zed's loop with carried values, and integers are exact."
)
VERSION = "0.9.0"
SOURCE = "https://github.com/ZedPL/zedc/releases/tag/v0.9.0"
REVISION = "80902a24f4fb14fc40489aad342b9ab6f00a4d36"
LICENSE = "MIT"
TOOL = "bin/zedc"
DIGEST = "c6e2fe4a0c2be3b0300652653b7dd4cb5a8204857aef3591bbd20670b2797164"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}
# The static runtime zedc links, built from crates/zed-rt and crates/zed-num of the release's tag.
RUNTIME = "lib/zed/libzed_aot_rt.a"
RUNTIME_DIGEST = "3e2c1a11c1a66d8367376df046e414fa60e66a8b87dc784df9277029cf421b2b"

INDENT = "    "
WIDTH = 110
OPS = {
    ast.Or: ("||", 1),
    ast.And: ("&&", 2),
    ast.Eq: ("==", 3),
    ast.NotEq: ("!=", 3),
    ast.Lt: ("<", 3),
    ast.LtE: ("<=", 3),
    ast.Gt: (">", 3),
    ast.GtE: (">=", 3),
    ast.Add: ("+", 4),
    ast.Sub: ("-", 4),
    ast.Mult: ("*", 5),
    ast.FloorDiv: ("div", 5),
    ast.Mod: ("mod", 5),
}
UNARY, ATOM = 6, 7

HELPERS = """at(s: Bytes, i: int) -> int = s[i] else #outOfBounds -> @sentinel 0;

get(xs: [int], i: int) -> int = xs[i] else #outOfBounds -> @sentinel 0;

put(xs: [int], i: int, v: int) -> [int] = if i >= 0 && i < xs.len { xs.set(i, v) } else { xs };"""


def indent(lines):
    return [INDENT + line for line in lines]


def returns(nodes):
    return any(isinstance(n, ast.Return) for n in ast.walk(ast.Module(nodes, [])))


def store(name, value):
    return ast.Assign([ast.Name(name, ast.Store())], value)


def expr(node, env):
    return term(node, env)[0]


def operand(node, parent, tight, env):
    """Parenthesize only where Zed's precedence would regroup the tree."""
    text, mine = term(node, env)
    return f"({text})" if mine < parent or tight and mine == parent else text


def term(node, env):
    """Text and binding strength of one expression."""
    if isinstance(node, ast.Constant):
        return str(node.value), ATOM
    if isinstance(node, ast.Name):
        return env[node.id], ATOM
    if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
        return env["s"] + ".len", ATOM
    if isinstance(node, ast.Subscript):
        read = "at" if node.value.id == "s" else "get"
        return f"{read}({env[node.value.id]}, {expr(node.slice, env)})", ATOM
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return "-" + operand(node.operand, UNARY, True, env), UNARY
    if isinstance(node, ast.BoolOp):
        op, mine = OPS[type(node.op)]
        return f" {op} ".join(operand(v, mine, True, env) for v in node.values), mine
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        left, kind, right = node.left, node.ops[0], node.comparators[0]
    elif isinstance(node, ast.BinOp):
        left, kind, right = node.left, node.op, node.right
    else:
        raise ValueError(ast.dump(node))
    op, mine = OPS[type(kind)]
    first = operand(left, mine, isinstance(node, ast.Compare), env)
    return f"{first} {op} {operand(right, mine, True, env)}", mine


def assignment(node, env):
    """The name one assignment stores, and its value as text."""
    if ast.unparse(node) == "table = [0] * 257":
        return "table", "for i in 0..<257 { 0 }"
    target = node.target if isinstance(node, ast.AugAssign) else node.targets[0]
    value = node.value
    if isinstance(node, ast.AugAssign):
        value = ast.BinOp(target, node.op, value)
    if isinstance(target, ast.Subscript):
        return "table", f"put({env['table']}, {expr(target.slice, env)}, {expr(value, env)})"
    return target.id, expr(value, env)


def define(name, text):
    """A binding's left side: the empty table needs its type."""
    return f"{name}: [int]" if text.startswith("for ") else name


def bind(left, lines):
    """`left = value;` for a value of one or more lines."""
    return [f"{left} = {lines[0]}", *lines[1:-1], lines[-1] + ";"] if lines[1:] else [f"{left} = {lines[0]};"]


def block(head, lines, tail=""):
    """A braced value: on the head's line when it is one expression, as the formatter puts it."""
    if len(lines) == 1:
        return [f"{head}{{ {lines[0]} }}{tail}"]
    return [head + "{", *indent(lines), "}" + tail]


def choose(test, yes, no):
    """An if-expression over two value blocks."""
    if len(yes) == len(no) == 1:
        return [f"if {test} then {yes[0]} else {no[0]}"]
    *lines, last = block(f"if {test} ", yes)
    if no[0].startswith("if ") and " then " not in no[0]:
        return [*lines, f"{last} else {no[0]}", *no[1:]]
    return [*lines, *block(f"{last} else ", no)]


def fold(line):
    """Give a choice that is too long for the formatter's line its braces."""
    match = re.fullmatch(r"( *)(.*) then (.*) else (.*)", line)
    if len(line) + len(INDENT) <= WIDTH or not match:
        return [line]
    space, head, yes, no = match.groups()
    return [f"{space}{head} {{", f"{space}{INDENT}{yes}", f"{space}}} else {{ {no[:-1]} }};"]


class Scope:
    """What the current loop carries, and every name the function has bound so far."""

    def __init__(self, state, taken):
        self.state = set(state)
        self.taken = taken
        self.taken |= {"v" + name for name in state}
        self.arms = 0

    def fresh(self, name):
        text, serial = "v" + name, 0
        while text in self.taken:
            serial += 1
            text = f"v{name}{serial}"
        self.taken.add(text)
        return text


def fields(names, texts):
    """The pattern that takes a loop's exposed values apart."""
    pairs = [t if t == f"v{n}" else f"v{n}: {t}" for n, t in zip(names, texts)]
    return "{ " + ", ".join(pairs) + " }"


def carried(name, text, rest):
    """True when a value's only reader is the `initial` of the next loop, which can then hold it."""
    for node in rest:
        if isinstance(node, ast.While):
            state = writes([node])
            return name in state and not {"v" + n for n in state - {name}} & set(re.findall(r"\w+", text))
        if name in live([node], set()) or name in writes([node]):
            return False
    return False


class Kernel:
    def __init__(self, task):
        self.nodes = body(task)
        self.arg = "n" if task in NUMERIC else "s"

    def reread(self, name, rest, scope):
        """True for a store in an arm of an if that the arm reads again."""
        return scope.arms > 0 and name in live(rest, set())

    def put(self, name, lines, rest, env, scope, pending):
        """One store: this step's value when it is the last on its path, else a new local."""
        final = name in scope.state and name not in pending
        if final and not self.reread(name, rest, scope):
            env[name] = f"v{name}'"
            return bind(env[name], lines)
        env[name] = scope.fresh(name)
        out = bind(define(env[name], lines[0]), lines)
        return [*out, f"v{name}' = {env[name]};"] if final else out

    def loop(self, node, rest, env, scope, after):
        """A while as a loop expression: its lines and the names it hands on."""
        outs = writes(node.body) & live(rest, after)
        head = live([node], outs)
        state = [n for n in env if n in writes(node.body) and n in head | outs]
        if not outs <= set(state):
            raise ValueError(f"{outs} not bound before the loop")
        early = returns(node.body)
        one = len(outs) == 1 and not early
        inner = {n: "v" + n if n in state else text for n, text in env.items()}
        scope = Scope(state, scope.taken)
        test = operand(node.test, 2, False, inner) if early else expr(node.test, inner)
        lines = ["initial .vdone = false;", "initial .vresult = 0;"] if early else []
        for name in state:
            dot = "." if name in outs and not one else ""
            lines.append(f"initial {define(f'{dot}v{name}', env[name])} = {env[name]};")
        lines.append(f"while !vdone && {test};" if early else f"while {test};")
        lines += self.effects(node.body, inner, scope, set(), head | outs)
        names = [n for n in state if n in outs]
        if one:
            lines.append(f"v{names[0]}'")
        return ["loop {", *indent(lines), "}"], names, one, early

    def simple(self, node, rest, env, scope, pending, after):
        """One statement without a return, in a function body or a loop step."""
        if isinstance(node, ast.While):
            lines, names, one, _ = self.loop(node, rest, env, scope, after)
            # A loop bound to a name it carries itself would hide that name inside its own step.
            scope.taken |= {f"v{n}" for n in names if one}
            left = [scope.fresh(n) for n in names]
            lines = bind(left[0] if one else fields(names, left), lines)
            for name, text in zip(names, left):
                env[name] = text
                if name in scope.state and name not in pending:
                    lines.append(f"v{name}' = {text};")
            return lines
        if isinstance(node, ast.If):
            return self.branch(node, rest, env, scope, pending, after)
        name, text = assignment(node, env)
        if (name not in scope.state or name in pending) and carried(name, text, rest):
            env[name] = text
            return []
        return self.put(name, [text], rest, env, scope, pending)

    def value(self, nodes, name, env, scope):
        """A block whose value is what the statements leave in one name."""
        env, lines = dict(env), []
        for i, node in enumerate(nodes):
            rest = nodes[i + 1 :]
            if not rest and isinstance(node, ast.If):
                return lines + self.pick(node, name, env, scope)
            if not rest and not isinstance(node, ast.While):
                return lines + [assignment(node, env)[1]]
            lines += self.simple(node, rest, env, scope, {name}, {name})
        return [*lines, env[name]]

    def pick(self, node, name, env, scope):
        arms = [self.value(arm, name, env, scope) for arm in (node.body, node.orelse)]
        return choose(expr(node.test, env), *arms)

    def branch(self, node, rest, env, scope, pending, after):
        """An if without an early exit: an if-expression, or blocks that define this step's values."""
        changed = writes([node]) & live(rest, after)
        last = {n for n in changed if n in scope.state and n not in pending}
        plain = all(isinstance(n, ast.Assign | ast.AugAssign) for n in node.body + node.orelse)
        if len(changed) == 1 and not returns([node]):
            (name,) = changed
            whole = len(node.body) == len(node.orelse) == 1 and plain
            again = self.reread(name, rest, scope)
            if name not in last or env[name] != "v" + name or whole or again:
                return self.put(name, self.pick(node, name, env, scope), rest, env, scope, pending)
        if changed != last or any(self.reread(n, rest, scope) for n in changed):
            raise ValueError(f"{changed} change together and are read again in the step")
        arms = []
        scope.arms += 1
        for arm in (node.body, node.orelse):
            keep = [store(n, ast.Name(n)) for n in env if n in last and env[n] != "v" + n]
            keep = [k for k in keep if k.targets[0].id not in writes(arm) or not plain]
            arms.append(self.effects([*arm, *keep], dict(env), scope, pending, live(rest, after)))
        scope.arms -= 1
        lines = [f"if {expr(node.test, env)} {{", *indent(arms[0])]
        if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If) and arms[1][0].startswith("if "):
            lines += ["} else " + arms[1][0], *arms[1][1:]]
        elif arms[1]:
            lines += ["} else {", *indent(arms[1]), "};"]
        else:
            lines.append("};")
        env.update({n: f"v{n}'" for n in last})
        return lines

    def effects(self, nodes, env, scope, pending, after):
        """The statements of one loop step."""
        lines = []
        for i, node in enumerate(nodes):
            rest = nodes[i + 1 :]
            if isinstance(node, ast.Return):
                return [*lines, "vdone' = true;", f"vresult' = {expr(node.value, env)};"]
            if isinstance(node, ast.If) and isinstance(node.body[-1], ast.Return) and not node.orelse:
                lines.append(f"if {expr(node.test, env)} {{")
                scope.arms += 1
                lines += indent(self.effects(node.body, dict(env), scope, pending, after))
                stay = self.effects(rest, env, scope, pending, after)
                scope.arms -= 1
                return [*lines, "} else {", *indent(stay), "};"] if stay else [*lines, "};"]
            lines += self.simple(node, rest, env, scope, writes(rest) | pending, after)
        return lines

    def function(self, nodes, env, scope):
        """The statements outside the loops, as one block value."""
        lines = []
        for i, node in enumerate(nodes):
            rest = nodes[i + 1 :]
            if isinstance(node, ast.Return):
                text = expr(node.value, env)
                if lines and lines[-1].startswith(text + " = "):
                    return [*lines[:-1], lines[-1].removeprefix(text + " = ")[:-1]]
                return [*lines, text]
            if isinstance(node, ast.If) and returns([node]):
                arms = [self.function([*a, *rest], dict(env), scope) for a in (node.body, node.orelse)]
                return lines + choose(expr(node.test, env), *arms)
            if isinstance(node, ast.While) and returns([node]):
                loop, names, _, _ = self.loop(node, rest, env, scope, set())
                left = [scope.fresh(n) for n in names]
                env.update(zip(names, left))
                lines += bind(fields(["done", "result", *names], ["vdone", "vresult", *left]), loop)
                return lines + choose("vdone", ["vresult"], self.function(rest, env, scope))
            if isinstance(node, ast.While) and len(rest) == 1 and ast.unparse(rest) in self.tails(node):
                return lines + self.loop(node, rest, env, scope, set())[0]
            lines += self.simple(node, rest, env, scope, set(), set())
        raise ValueError("a kernel must end in return")

    @staticmethod
    def tails(node):
        """The returns a loop's own value already is."""
        return [f"return {n}" for n in writes(node.body)]

    def render(self, index):
        lines = self.function(self.nodes, {self.arg: "v" + self.arg}, Scope((), {"v" + self.arg}))
        head = f"q{index}(v{self.arg}: {'int' if self.arg == 'n' else 'Bytes'}) -> int"
        lines = [part for line in lines for part in fold(line)]
        if lines[0].startswith("loop {") and lines[-1] == "}" and not any(x == "}" for x in lines[:-1]):
            return "\n".join([f"{head} = {lines[0]}", *lines[1:-1], "};"])
        return "\n".join([head + " {", *indent(lines), "}"])


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arms.append(f"    {i} -> q{i}({'number(a)' if task in NUMERIC else 'a.bytes()'}),")
    lines = "\n".join(arms)
    return f"""number(a: Utf8String) -> int = int(a) else #invalid -> @sentinel 0;

answer(k: int, a: Utf8String) -> int = match k {{
{lines}
    _ -> 0,
}};

main(m: MainArgs) -> int {{
    k = if m.args.len > 1 then number(m.args[1]) else 0;
    lines = loop i {{
        initial .out: [Utf8String] = [];
        while i + 2 < m.args.len;
        out' = out.push(Utf8String(answer(k, m.args[i + 2])) ++ "\\n");
    }}.out;
    m.stdout <- lines.concat("");
    0
}}
"""


def files():
    return {"suite.zed": "\n\n".join([HELPERS, *kernels().values(), driver()])}


def build(folder, tools):
    """The documented native release build, after a check that the layout is the formatter's."""
    if sha256((tools / RUNTIME).read_bytes()).hexdigest() != RUNTIME_DIGEST:
        raise ValueError(f"expected the v{VERSION} runtime at {tools / RUNTIME}")
    step([tools / TOOL, "fmt", "--check", "suite.zed"], cwd=folder)
    step([tools / TOOL, "build", "suite.zed", "-o", "./suite"], cwd=folder)
    return [ARTIFACT]
