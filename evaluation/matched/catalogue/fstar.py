"""F*: the shared trees as one F* module, extracted to OCaml by Custard and built by ocamlopt -O3.

F* (FStar) is a proof-oriented language whose programs run once extracted to OCaml. The kernels
are F* over `FStar.Int64` in the `ML` effect, statement for statement, in the functional form F*
needs: an assignment is a `let` that shadows the old name, a `while` is a local tail-recursive
`let rec` whose parameters are the names the loop stores and whose `else` holds the code after the
loop, and an `if` that falls through to more code binds that code first as a local function
(a join point) whose parameters are the names the branches store. An `if` whose branch always
returns places the rest in the other branch instead. The table is a 257-entry OCaml `int64 array`
declared in F* with `custard_extern` (the attribute ulib's own OCaml realizations use), and so are
the byte read and length of a string, which F*'s `FStar.String` counts in code points.

Custard turns an `Int64` literal into a decimal string conversion at every evaluation, so every
literal is bound once at top level (`c5`, `cm1`) and the kernels name it. `open FStar.Int64` gives
the operators: `+ - * / %` (`/` and `%` truncate, as in C), `< <= > >=`, and `=^`, `<>^` for
equality. F* parses like OCaml: `||` below `&&` below comparison below `+ -` below `* / %`, all
left-associative, and application binds tightest. A negation that is not a literal is `c0 - x`.

`FStar.Int64` asks for a proof that no operation overflows and that no divisor is zero; those need
loop invariants the trees do not carry, so the module is checked with `--lax`. The extracted
arithmetic wraps on overflow, a zero divisor raises and a bad index raises.
"""

import ast
from functools import cache
import os

from ..cases import NUMERIC, TASKS
from ..emit import body
from . import step

NAME = "FStar"
DISPLAY = "F*"
KEY = "fstar"
NOTE = (
    "Extracted to OCaml by F*'s Custard backend and built by ocamlopt -O3 with flambda. Checked "
    "with --lax, so overflow is not proved and arithmetic wraps. The table, string bytes and argv "
    "bind OCaml's own through custard_extern."
)
VERSION = "v2026.12.20"
SOURCE = "https://github.com/FStarLang/FStar/releases/tag/v2026.12.20"
REVISION = "5087496e942ff076973b8ce24ef70a2ac4d48fbf"
LICENSE = "Apache-2.0"
TOOL = "fstar/bin/fstar.exe"
DIGEST = "2f28ebf9ca20eaf83ffee289d92c93b7bfdd8d908cc2ff6ac2f400ee473e471f"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}

INDENT = "  "
OPS = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.FloorDiv: "/",
    ast.Mod: "%",
    ast.Eq: "=^",
    ast.NotEq: "<>^",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.And: "&&",
    ast.Or: "||",
}
# F*'s binding strength, which is OCaml's.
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
APPLY, ATOM = 6, 7


def literal(value):
    return f"cm{-value}" if value < 0 else f"c{value}"


def constant(node):
    """The literal a node stands for, or None: `-5` is a negation of 5 in the tree."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = constant(node.operand)
        return None if inner is None else -inner
    return None


def level(node):
    if constant(node) is not None:
        return ATOM
    if isinstance(node, ast.BoolOp | ast.BinOp):
        return LEVEL[type(node.op)]
    if isinstance(node, ast.Compare):
        return LEVEL[type(node.ops[0])]
    if isinstance(node, ast.UnaryOp):
        return LEVEL[ast.Sub]
    if isinstance(node, ast.Call | ast.Subscript):
        return APPLY
    return ATOM


def stored(nodes):
    """Names a statement list stores, the table aside."""
    found = set()
    for node in ast.walk(ast.Module(list(nodes), [])):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id != "table":
            found.add(node.id)
    return found


def returns(nodes):
    """Whether every path through a statement list ends in a return."""
    if not nodes:
        return False
    last = nodes[-1]
    if isinstance(last, ast.Return):
        return True
    if isinstance(last, ast.If):
        return returns(last.body) and returns(last.orelse)
    return False


def signature(names):
    if not names:
        return "(_: unit)"
    return "(" + " ".join("v" + n for n in names) + ": I.t)"


def call(head, names):
    return head + (" " + " ".join("v" + n for n in names) if names else " ()")


class Kernel:
    def __init__(self, task):
        self.nodes = body(task)
        self.numeric = task in NUMERIC
        self.lines = []
        self.count = 0

    def fresh(self, head):
        self.count += 1
        return f"{head}{self.count}"

    def operand(self, node, parent, tight):
        """Parenthesize only where F*'s precedence would regroup the tree."""
        text = self.expr(node)
        weaker = level(node) < parent or tight and level(node) == parent
        return f"({text})" if weaker else text

    def expr(self, node):
        value = constant(node)
        if value is not None:
            return literal(value)
        if isinstance(node, ast.Name):
            return "v" + node.id
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "len vs"
        if isinstance(node, ast.Subscript):
            at = self.operand(node.slice, ATOM, False)
            if node.value.id == "s":
                return f"byte vs {at}"
            return f"get vtable {at}"
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return "c0 - " + self.operand(node.operand, LEVEL[ast.Sub], True)
        if isinstance(node, ast.BoolOp):
            op = f" {OPS[type(node.op)]} "
            return op.join(self.operand(v, level(node), True) for v in node.values)
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, op, right = node.left, node.ops[0], node.comparators[0]
        elif isinstance(node, ast.BinOp):
            left, op, right = node.left, node.op, node.right
        else:
            raise ValueError(ast.dump(node))
        compare = isinstance(node, ast.Compare)
        mine = level(node)
        first = self.operand(left, mine, compare)
        return f"{first} {OPS[type(op)]} {self.operand(right, mine, True)}"

    def put(self, depth, line):
        self.lines.append(INDENT * depth + line)

    def block(self, depth, nodes, defined, after):
        """Emit a statement list; `after` is the expression that continues once it falls off."""
        defined = list(defined)
        for i, node in enumerate(nodes):
            rest = nodes[i + 1 :]
            if isinstance(node, ast.Return):
                return self.put(depth, self.expr(node.value))
            if isinstance(node, ast.While):
                return self.loop(depth, node, rest, defined, after)
            if isinstance(node, ast.If):
                return self.branch(depth, node, rest, defined, after)
            self.simple(depth, node, defined)
        if after is None:
            raise ValueError("a kernel falls off its end")
        self.put(depth, after)

    def simple(self, depth, node, defined):
        if ast.unparse(node) == "table = [0] * 257":
            return self.put(depth, "let vtable = table () in")
        if isinstance(node, ast.AugAssign):
            target = node.target
            op = OPS[type(node.op)]
            value = self.operand(node.value, LEVEL[type(node.op)], True)
            if isinstance(target, ast.Subscript):
                at = self.operand(target.slice, ATOM, False)
                return self.put(depth, f"set vtable {at} (get vtable {at} {op} {value});")
            name = self.expr(target)
            return self.put(depth, f"let {name} = {name} {op} {value} in")
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Subscript):
                at = self.operand(target.slice, ATOM, False)
                value = self.operand(node.value, ATOM, False)
                return self.put(depth, f"set vtable {at} {value};")
            if target.id not in defined:
                defined.append(target.id)
            return self.put(depth, f"let v{target.id} = {self.expr(node.value)} in")
        raise ValueError(ast.dump(node))

    def loop(self, depth, node, rest, defined, after):
        """`while` as a local tail-recursive function over the names the loop stores."""
        carried = [n for n in defined if n in stored(node.body)]
        head = self.fresh("w")
        again = call(head, carried)
        self.put(depth, f"let rec {head} {signature(carried)} : ML I.t =")
        self.put(depth + 1, f"if {self.expr(node.test)} then (")
        self.block(depth + 2, node.body, defined, again)
        self.put(depth + 1, ") else (")
        self.block(depth + 2, rest, defined, after)
        self.put(depth + 1, ")")
        self.put(depth, "in")
        self.put(depth, again)

    def branch(self, depth, node, rest, defined, after):
        if rest and returns(node.body) and not returns(node.orelse):
            return self.chain(depth, node.test, node.body, node.orelse + rest, defined, after)
        if rest and returns(node.orelse) and not returns(node.body):
            return self.chain(depth, node.test, node.body + rest, node.orelse, defined, after)
        if rest and not returns(node.body):
            # A join point: the code after the `if`, over the names the branches store.
            both = stored(node.body) & stored(node.orelse)
            joined = defined + sorted(n for n in both if n not in defined)
            changed = stored(node.body) | stored(node.orelse)
            carried = [n for n in joined if n in changed]
            head = self.fresh("k")
            self.put(depth, f"let {head} {signature(carried)} : ML I.t =")
            self.block(depth + 1, rest, joined, after)
            self.put(depth, "in")
            after = call(head, carried)
        self.chain(depth, node.test, node.body, node.orelse, defined, after)

    def chain(self, depth, test, then, orelse, defined, after):
        self.put(depth, f"if {self.expr(test)} then (")
        self.block(depth + 1, then, defined, after)
        while len(orelse) == 1 and isinstance(orelse[0], ast.If):
            inner = orelse[0]
            self.put(depth, f") else if {self.expr(inner.test)} then (")
            self.block(depth + 1, inner.body, defined, after)
            orelse = inner.orelse
        self.put(depth, ") else (")
        self.block(depth + 1, orelse, defined, after)
        self.put(depth, ")")

    def render(self, index):
        arg = "(vn: I.t)" if self.numeric else "(vs: string)"
        self.put(0, f"let q{index} {arg} : ML I.t =")
        self.block(1, self.nodes, ["n"] if self.numeric else [], None)
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


def literals():
    found = set()
    for task in TASKS:
        for node in ast.walk(ast.Module(body(task), [])):
            value = constant(node)
            if value is not None:
                found.add(value)
    found.add(0)
    return "\n".join(f"let {literal(v)} : I.t = {v}L" for v in sorted(found))


PRELUDE = """module Main

open FStar.All
open FStar.Int64
module I = FStar.Int64

(* OCaml's own array and string bytes, bound the way ulib binds its OCaml realizations. *)
[@@custard_extern "int64 array"]
assume new type table_t : Type0

[@@custard_extern "(fun () -> Array.make 257 0L)"]
assume val table : unit -> ML table_t

[@@custard_extern "(fun t i -> Array.get t (Int64.to_int i))"]
assume val get : table_t -> I.t -> ML I.t

[@@custard_extern "(fun t i x -> Array.set t (Int64.to_int i) x)"]
assume val set : table_t -> I.t -> I.t -> ML unit

[@@custard_extern "(fun s i -> Int64.of_int (Char.code (String.get s (Int64.to_int i))))"]
assume val byte : string -> I.t -> ML I.t

[@@custard_extern "(fun s -> Int64.of_int (String.length s))"]
assume val len : string -> Tot I.t

[@@custard_extern "(fun () -> Array.to_list Sys.argv)"]
assume val argv : unit -> ML (list string)

(* Custard computes an Int64 literal from its decimal text each time, so each is bound once. *)"""


def driver():
    arms = []
    for i, task in enumerate(TASKS):
        arg = "(I.of_string a)" if task in NUMERIC else "a"
        word = "if" if i == 0 else "else if"
        arms.append(f"  {word} k =^ {i}L then q{i} {arg}")
    lines = "\n".join(arms)
    return f"""let run (k: I.t) (a: string) : ML I.t =
{lines}
  else 0L

let rec answers (k: I.t) (args: list string) (out: string) : ML string =
  match args with
  | [] -> out
  | a :: rest -> answers k rest (out ^ I.to_string (run k a) ^ "\\n")

let main () : ML unit =
  match argv () with
  | _ :: k :: rest -> FStar.IO.print_string (answers (I.of_string k) rest "")
  | _ -> ()
"""


def files():
    return {"Main.fst": "\n\n".join([PRELUDE, literals(), *kernels().values(), driver()])}


def build(folder, tools):
    """Check with --lax, extract the whole program with Custard, then ocamlopt -O3 against fstar.lib."""
    switch = tools / "opam/fstar"
    # Name the compiler's own library and the switch's findlib, whatever OCaml the caller has set up.
    env = {
        "PATH": f"{tools / 'ocaml/bin'}:{switch / 'bin'}:{os.environ['PATH']}",
        "OCAMLLIB": str(tools / "ocaml/lib/ocaml"),
        "OCAMLFIND_CONF": str(switch / "lib/findlib.conf"),
        "OCAMLPATH": "",
        "CAML_LD_LIBRARY_PATH": "",
    }
    fstar = [tools / TOOL, "--lax", "--cache_dir", "cache"]
    step([*fstar, "--cache_checked_modules", "Main.fst"], cwd=folder, timeout=1800)
    extract = ["--codegen", "OCaml", "--custard_main", "Main.main", "--odir", "out", "Main.fst"]
    step([*fstar, *extract], cwd=folder, timeout=1800)
    ocaml = ["ocamlfind", "ocamlopt", "-O3", "-package", "fstar.lib", "-linkpkg"]
    step([*ocaml, "out/Custard.ml", "-o", ARTIFACT], cwd=folder, env=env, timeout=1800)
    # The binary is all that runs; the checked module and the OCaml objects go.
    step(["rm", "-rf", "cache", "out"], cwd=folder)
    return [ARTIFACT]
