"""Adapt historical backends to the smaller input without changing their archived code."""

from . import collect, worker

# The original 96 functions all had locals. The billing function needs none.
DECLARATIONS = {
    "AWK": ("function q0(vn,   )", "function q0(vn)"),
    "Pascal": ("\n  var\nbegin", "\nbegin"),
}


def prepare(name):
    from .. import toolchains, ports
    # Nim defaults to one object directory per basename. Both projects are Suite.nim.
    if name == "Nim":
        toolchains.BUILD["nim"] = "nim c --nimcache:./nimcache -d:release --opt:speed -o:suite Suite.nim"
    if name in DECLARATIONS:
        old, new = DECLARATIONS[name]
        original = ports.source(name)
        if original.count(old) != 1:
            raise ValueError("unexpected declaration for " + name)
        toolchains.source = lambda n: original.replace(old, new) if n == name else ports.source(n)
    return standard(name)


standard = worker.prepare
worker.prepare = prepare
collect.MODULE = "evaluation.matched.changes.adapters"

if __name__ == "__main__":
    collect.main()
