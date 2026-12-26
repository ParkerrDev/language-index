"""CleverLang uses checked signed arithmetic, a fixed array and borrowed argument bytes."""

import ast
from functools import cache

from ..cases import NUMERIC, TASKS
from . import goose, step

NAME = "Cleverlang"
KEY = "cleverlang"
NOTE = "CleverLang release build with checked arithmetic and fixed arrays. The driver borrows each argument as Bytes."
VERSION = "0.4.2"
SOURCE = "https://github.com/cleverlang/cleverlang/releases/tag/v0.4.2"
REVISION = "5bad10dbfecb5b8fd16b40280fc384640b346ad6"
LICENSE = "Apache-2.0 WITH LLVM-exception"
TOOL = "bin/clever"
DIGEST = "1fd659ceac7d420d5bd6e2b28af00cf3ad26580989633ba69ee39e0f1d24c506"
ARTIFACT = "build/suite"
LAUNCH = ["./build/suite"]
RUN_ENV = {}


class Kernel(goose.Kernel):
    def expr(self, node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "len(s)":
            return "vs.len.checkedI64()"
        if isinstance(node, ast.Subscript):
            index = str(node.slice.value) if isinstance(node.slice, ast.Constant) else f"({self.expr(node.slice)}).checkedU64()"
            if node.value.id == "s":
                return f"vs[{index}].toI64()"
            return f"vtable[{index}]"
        return super().expr(node)

    def put(self, depth, line):
        line = line.removesuffix(";")
        if line == "var vtable: i64[257] = [0; 257]":
            line = "var vtable = [0i64; 257]"
        for prefix in ("if ", "while ", "} else if "):
            if line.startswith(prefix):
                line = prefix + "(" + line[len(prefix):-2] + ") {"
        self.lines.append("  " * depth + line)

    def assign(self, depth, target, value):
        prefix = ""
        if isinstance(target, ast.Name) and target.id not in self.declared:
            self.declared.add(target.id)
            prefix = "var " if target.id in self.mutable else "val "
        annotation = ": I64" if prefix else ""
        self.put(depth, f"{prefix}{self.expr(target)}{annotation} = {value}")

    def render(self, index):
        arg = "vn: I64" if self.numeric else "vs: &Bytes"
        self.put(0, f"partial fun q{index}({arg}): I64 {{")
        self.block(1, self.nodes[:-1])
        self.put(1, self.expr(self.nodes[-1].value))
        self.put(0, "}")
        return "\n".join(self.lines)


@cache
def kernels():
    return {task: Kernel(task).render(i) for i, task in enumerate(TASKS)}


def files():
    arms = "\n".join(f"  if (k == {i}) {{ return q{i}({'number(a)' if t in NUMERIC else 'a'}) }}" for i, t in enumerate(TASKS))
    driver = '''fun number(a: &Bytes): I64 {
  var n = 0i64
  for (i in 0u64 until a.len) {
    n = n * 10 + (a[i].toI64() - 48)
  }
  n
}

partial fun run(k: I64, a: &Bytes): I64 {
''' + arms + '''
  0
}

partial fun main(io: Io) {
  val k = number(io.args.bytes(0))
  for (i in 1u64 until io.args.len()) {
    val v = run(k, io.args.bytes(i))
    io.out.println("$v")
  }
}
'''
    manifest = '[package]\nname = "suite"\n\n[[bin]]\nname = "suite"\nentry = "main.clvr"\n'
    return {"clever.toml": manifest, "main.clvr": "\n\n".join([*kernels().values(), driver])}


def build(folder, tools):
    step([tools / TOOL, "build", "--release", "--no-lock"], cwd=folder)
    return [ARTIFACT]
