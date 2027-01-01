"""Check the audio helper against floor inequalities for every pair of bytes.

These tools run on the coordinator. No claim about other functions, machine
code, or the availability of a verifier on a particular client follows.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .ports import digest, REPO, sources

C_DRIVER = """
unsigned char nondet_byte(void);
int main(void) {
    int64_t x = nondet_byte(), y = nondet_byte();
    int64_t v = smooth(x, y);
    __CPROVER_assert(4*v <= 3*x+y && 3*x+y < 4*(v+1), "rounding");
}
"""
RUST_DRIVER = """
#[kani::proof]
fn rounding() {
    let x = i64::from(kani::any::<u8>());
    let y = i64::from(kani::any::<u8>());
    let v = smooth(x, y);
    assert!(4*v <= 3*x+y && 3*x+y < 4*(v+1));
}
"""
RULE = """spec(x,y) =
    (0 <= x <= 255 && 0 <= y <= 255 && 4*out <= 3*x+y && 3*x+y < 4*(out+1)) ||
    (!(0 <= x <= 255 && 0 <= y <= 255) && out == 0)
"""
SWEAT_DRIVER = """
fn rounding(x: U8, y: U8) -> Int {
  ensures 4 * result <= 3 * to_int(x) + to_int(y) && 3 * to_int(x) + to_int(y) < 4 * (result + 1)
  smooth(to_int(x), to_int(y))
}
"""
TOOLS = {"C": "CBMC", "C++": "CBMC", "Rust": "Kani", "Metal": "Metal", "Sweat": "Sweat"}


def _sweat_tool():
    if os.getenv("AGENT_TOOLS"):
        candidate = Path(os.environ["AGENT_TOOLS"]) / "Sweat/bin/sweat"
        if candidate.is_file():
            return str(candidate)
    return "sweat"


def helper(name):
    text = next(iter(sources(name).values()))
    if name == "Metal":
        return text.splitlines()[0]
    return re.search(r"(?m)^(?:static int64_t|fn) smooth\([^\n]+\n.+\n}", text)[0]


def check(name, src, folder):
    if name == "Metal":
        (folder / "impl.metl").write_text(src + "\nfn main(x,y) = smooth(x,y)\n")
        (folder / "rule.metl").write_text(RULE)
        cmd = [REPO / "metal", "--json", "check", "impl.metl", "--spec", "rule.metl"]
        good, bad = b'"success":true', b'"code":"E34"'
    elif name == "Rust":
        (folder / "proof.rs").write_text(src + "\n" + RUST_DRIVER)
        cmd = ["kani", "proof.rs", "--harness", "rounding"]
        good, bad = b"VERIFICATION:- SUCCESSFUL", b"VERIFICATION:- FAILED"
    elif name == "Sweat":
        (folder / "proof.swt").write_text("module proof\nuse std.rt (to_int)\n" + src + "\n" + SWEAT_DRIVER)
        cmd = [_sweat_tool(), "check", "proof.swt", "--verify-contracts", "--json"]
        good, bad = b'"proved":1,"refuted":0,"residual":0', b'"refuted":1'
    else:
        path = "proof.cpp" if name == "C++" else "proof.c"
        (folder / path).write_text("#include <stdint.h>\n" + src + "\n" + C_DRIVER)
        cmd = [os.getenv("CBMC", "cbmc"), path]
        good, bad = b"VERIFICATION SUCCESSFUL", b"VERIFICATION FAILED"
    p = subprocess.run(cmd, cwd=folder, capture_output=True, timeout=120)
    log = p.stdout + p.stderr
    if p.returncode == 0 and good in log:
        return "verified"
    if p.returncode != 0 and bad in log and (name != "Rust" or b"assertion failed" in log):
        return "counterexample"
    raise ValueError((name, log[-750:]))


def replay(name):
    src = helper(name)
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        clean = check(name, src, base)
        mutant = check(name, src.replace("3 * x", "2 * x"), base)
        if (clean, mutant) != ("verified", "counterexample"):
            raise ValueError((name, clean, mutant))
    cmd = {"Metal": [REPO / "metal"], "Kani": ["kani"], "CBMC": [os.getenv("CBMC", "cbmc")],
           "Sweat": [_sweat_tool()]}[TOOLS[name]]
    return dict(tool=TOOLS[name], executable=digest(Path(shutil.which(str(cmd[0]))).read_bytes()),
                helper=digest(src.encode()), clean=clean, mutant=mutant)


if __name__ == "__main__":
    print(json.dumps({name: replay(name) for name in TOOLS}, indent=2))
