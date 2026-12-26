"""HV uses the H kernels and a strict Target with no foreign declarations."""

from . import hlang, step

NAME = "HV"
KEY = "hv"
NOTE = "hvc build -O3 with the strict policy. Each launch includes the Broker, Target and sandbox setup."
VERSION = "0.1.0"
SOURCE = "https://github.com/hlangdev/hv-lang/releases/tag/v0.1.0"
REVISION = "3100e3dbed4c97937b474610749e266fbc8f31eb"
LICENSE = "Apache-2.0"
TOOL = "bin/hvc"
DIGEST = "7932184c1d0e421830122af07479ef5e17db9147f53c6296ec88e74fc47597e2"
ARTIFACT = "suite"
LAUNCH = ["./suite"]
RUN_ENV = {}
kernels = hlang.kernels

HEAD = """import "std/env" as env
import "std/str" as str
import "std/arena_util" as au"""

MAIN = """def main() -> I32
  args = env.args()
  k = str.parse_i64(args[1]) ?? 0
  buf = StaticArray[U8, 32].zero()
  i: Usize = 2
  while i < args.len
    out = au.fixed_buf_from_slice(buf.as_slice)
    out.append_i64(run(k, args[i]))
    puts(bitcast[String](out.written()))
    i += 1
  end
  0
end
"""


def files():
    return {"suite.hlv": "\n\n".join([HEAD, *kernels().values(), hlang.dispatch(), MAIN])}


def build(folder, tools):
    h = tools.parent / hlang.NAME
    env = {"HLC": str(h / hlang.TOOL), "H_HOME": str(h / "share/h"), "HV_HOME": str(tools / "share/hv-lang")}
    step([tools / TOOL, "build", "-O3", "suite.hlv", "-o", ARTIFACT], cwd=folder, env=env)
    return [ARTIFACT]
