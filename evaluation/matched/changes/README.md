# Overall Agentic Language Index

The unit of comparison is a toolchain, build recipe, program and device.
The main question is how long a change takes to build and check, how much
of the machine it uses, how the code runs and what the tools catch.

## Measurements

The CLI edition supplies release build costs, a full source token count for
each of three tokenizers, and runtime measurements across the original
families. All CLI programs must also pass that edition's extra answer audit.
The [applications](../development/README.md) supply incremental builds,
simultaneous edits, larger inputs and controlled defects for available ports.

[Six additional programs](workloads.py) use the same translation backends as
the CLI programs. Each edition draws its seed before timing. It changes the
data and two billing thresholds. Independent references compute every answer.
The scripts run outside the historical collection process. The original trial
archive remains unchanged.

1. Build once from an empty project and verify the baseline billing rule.
   For each program discard a warmup and record three fresh launches.
2. Synchronize two workers. Each builds a different revision from an empty
   directory and must return its own correct answer. After both have checked
   their changes, check all six programs in each. Reject nonoverlapping
   workers, duplicate source, stale answers and wrong compiler versions.
3. Replace the first threshold with a missing name. Run the build for compiled
   ports or the edited branch for scripts. Record exit status, tools, cost,
   whether the name appears and any matching line location. No failed native
   output is executed. Error output is hashed. A tool that quotes the line can
   identify the name without explaining the error.

Build and check times sum the measured commands. Source generation, tool
installation, version checks and unrelated adapter work stay outside them.
The pair uses the slower worker's sum, total CPU and the larger process
peak. The download also reports elapsed time between the first worker
starting and the last one finishing. Pair cores divides the commands'
CPU time by that interval. It gets no extra weight. Installed dependencies and caches
may be warm. Nim needs project-local object caches for simultaneous
builds. AWK and Pascal omit an empty local declaration on the invoice.
The measured Kova source includes the formatter's output.

The timer uses wait4. RSS is in KiB after converting Darwin bytes. CPU
includes reaped children. Peak RSS can miss shared or simultaneous
allocations. For the detached Bazel server, build CPU and RSS remain open.
These are small projects and single build attempts in the new suite.
Heavy dependency graphs and a desktop's response to user input remain
unmeasured.

## Scoring

[overall.py](overall.py) declares every weight. Version 3 weights development at 40%,
execution at 30%, checks at 20% and source at 10%. These are judgment calls.
Each cost gets 100 times the same device's C cost divided by the sum of the
two costs. Time, CPU and peak memory contribute equally inside a workload.
The first project estimates a release build and one test pass by adding one
launch per original program. Interpreter tests include startup. The original
program families count equally for execution. Each other suite weights its
own programs equally.

A broken edit earns half credit for reporting the missing name and half for
the changed line, conditional on rejection. Its latency is reported separately.
The application study tests malformed data, diagnostics, unused code,
identical binaries and a proof with a negative control. Proofs refer to the
same source helper across machines. Missing proof evidence stays unknown.
Correct repeated output is a prerequisite. Passing these finite checks cannot
establish language-wide safety, determinism or efficiency.

Speed, memory and per-program tokens use Classic CLI scoring at full precision.
Standalone startup counts separately where measured. It overlaps the launch
cost in program times. Missing tests receive half credit. Each category uses
a weighted mean. For category scores g and fractional weights w, Overall is
`100 - sqrt(sum(w * (100 - g)^2))`. Recompute it with zero and full credit
to get the bounds. Coverage is the observed weight. Ranks tie at two decimals.

Drop each category in turn and divide by the remaining weight inside the
square root to assess sensitivity. A guaranteed Pareto rival has lower bounds
at least as high as the other's upper bounds in every category and higher
in at least one. This comparison cannot change a score. The possible ranks include extremes
from missing results alone. The shared comparison uses the common tests at
their relative weights. It retains the uncertainty for detached servers.
An average requires native results from all three systems and gives
each one third. Never average raw times across machines. Device differences
also include OS, compiler, system load and measurement procedure. The
workstation reuses the full CLI timing experiment. Portable CLI runs use
a warmup and three repetitions with the process peak recorded at exit.

## Collect and replay

The Language Index checkout uses `make edition` to collect the full field in
an offline sandbox. It takes the same seed as the application study. Completed
projects are reused only for matching trial, seed and collector digests.
The new study's workstation commands from the Metal checkout are

```sh
python3 -B -m evaluation.matched.changes.adapters "$WORK" "$TRIAL" "$SEED"
python3 -B -m evaluation.matched.changes.feedback "$WORK/changes.json.gz" "$WORK/feedback-workstation.json.gz"
```

For another device, take `development/overall.zip` from this edition.
The bundle contains the application runner, portable CLI and new programs,
error probes and the edition seed. It uses local tools including cc and gcc.
Inspect the archive first. The manifest checks file consistency and cannot
authenticate a download. Choose a fresh output directory.

```sh
python3 overall.zip --check
python3 overall.zip results C C++ Python
```

The output includes both state directories. Keep results from the designated
hosts only. The runner does not install compilers or submit results.

To run the parts individually, take `development/runner.zip` and
`development/overall.zip` from the same site build. Verify both manifests.
Unpack in separate directories. Use Python 3.11 or newer, a C compiler and
locally installed toolchains. Set ROLE to server or mac, and SEED to the
published seed in `data/overall.json`. Write output in a new directory.
Run the following from the application runner first.

```sh
python3 -B -m evaluation.matched.development.collect --seed "$SEED" > "$OUT/$ROLE.json"
```

From the overall runner, choose the installed languages listed in
[portable.py](portable.py), always including C. Rust needs its dependency
cached for an offline build. The native option runs the local tools without
the maintainer's Linux sandbox.

```sh
python3 -B -m evaluation.matched.changes.portable --seed "$SEED" "$OUT/$ROLE.json.gz" C C++ Python
python3 -B -m evaluation.matched.changes.feedback "$OUT/$ROLE.json.gz" "$OUT/feedback-$ROLE.json.gz" --native
```

Put the application JSON in the edition's `development/` state directory and
both compressed files in `changes/`. Use `make development` to add a host to
a published edition, then `make check` to replay the full field. Published
measurements cannot be overwritten during import. The checker re-emits the
source, checks the recorded answers, identities, timing intervals, controls,
scores and downloadable files. It cannot establish who ran an archive.
No model conversations or autonomous task completion rates are measured.
