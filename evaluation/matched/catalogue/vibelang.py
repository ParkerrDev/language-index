"""VibeLang: the shared trees as one TypeScript file, compiled to JavaScript by VibeLang and run by Node.

VibeLang is a TypeScript compiler with opt-in syntax plugins named in a `vibe.config.json`. With no
plugins selected it type checks and emits with unmodified TypeScript 6.0.3, and the plugins that
exist (Effect syntax, proofs, Smithers workflows) add nothing to integer and byte loops, and are
private while in development. So the honest route is plain TypeScript: the kernels and driver are
the TypeScript entry's own emitted source, statement for statement (`number` for every integer,
`Math.trunc` for `/`, `charCodeAt` for a byte, a `Float64Array` for the table). Without a
`vibe.config.json` the project is a stock TypeScript project, as VibeLang's documentation says.
VibeLang checks the file under `strict` with Node's type declarations and emits `suite.js`, which
the same Node that runs the TypeScript entry launches.
"""

from functools import cache
import json
import shutil

from ..cases import TASKS
from ..emit import Kernel, source
from . import step


NAME = "VibeLang"
KEY = "vibelang"
NOTE = (
    "TypeScript compiled by VibeLang with no syntax plugins selected, then run by Node. "
    "The source is the TypeScript entry's, so only the compiler differs."
)
VERSION = "1eaa05ed"
SOURCE = "https://github.com/smithersai/vibelang"
REVISION = "1eaa05ed87dd098bdde2f074cc900b4783ae9382"
LICENSE = "Apache-2.0"
TOOL = "compiler/bin/vibelang"
DIGEST = "1844fca63178acc3cb936d9781473d351718358dbf03e0020765385bec5703cd"
ARTIFACT = "suite.js"
LAUNCH = ["node", "./suite.js"]
RUN_ENV = {}


@cache
def kernels():
    return {task: Kernel("ts", task).generate(i) for i, task in enumerate(TASKS)}


def files():
    return {"suite.ts": source("TypeScript")}


def config(tools):
    """Node's declarations come from the tools folder, the one dependency a type checked build needs."""
    options = {
        "target": "es2024",
        "module": "commonjs",
        "strict": True,
        "types": ["node"],
        "typeRoots": [str(tools / "types/node_modules/@types")],
        "outDir": ".",
    }
    return json.dumps({"compilerOptions": options, "files": ["suite.ts"]}, indent=2) + "\n"


def build(folder, tools):
    """`vibe -p .` on a project of one file: VibeLang type checks it and writes `suite.js`."""
    (folder / "tsconfig.json").write_text(config(tools))
    node = shutil.which("node")
    if not node:
        raise ValueError("VibeLang needs node on PATH")
    step([node, tools / TOOL, "-p", "."], cwd=folder)
    return [node, ARTIFACT]
