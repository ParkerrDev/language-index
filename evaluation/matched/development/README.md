# Edit, build and run

This study measures a particular compiler, build recipe and program on a
particular computer. A different backend, OS, compiler version, or set of
dependencies can change the result. A comparison across computers cannot
identify the effect of the instruction set alone.

## Reproduce

Start in the repository root. Use a new writable directory for output.
Use the published seed to replay a run or draw a fresh seed before a new
edition. Every device in an edition must use the same seed and source.

```sh
python3 -B -m evaluation.matched.development.collect --seed "$SEED" > workstation.json
python3 -B -m evaluation.matched.development.bundle study.zip
python3 -B -m unittest evaluation.matched.development.test_study
```

Python 3.11 or later, a C compiler and the toolchains under test are needed.
See [ports.py](ports.py) for the exact commands. Pass names such as
`C Rust Python` after the seed for a subset. Keep the C reference. The Rust
dependency must be cached for offline Cargo. The Blood binary comes from
`$AGENT_TOOLS/Blood/blood` and Sweat comes from `$AGENT_TOOLS/Sweat/bin/sweat`
or the executable search path. Metal's stream
builder needs the Metal checkout on Linux x86-64 with `make cross` complete.
The other sources run independently. No tools are downloaded or installed.

Unpack the zip on a second host and repeat the collect command there, saving
the result as server.json or mac.json. Compare manifest.json against the
original before running it. In the Metal checkout on Linux you can include a
cross-built executable for a Mac.

```sh
python3 -B -m native.stream.build evaluation/matched/development/programs/suite.metl \
    --target aarch64-macos --input-limit 4194305 --output-limit 32 -o mac-stream
python3 -B -m evaluation.matched.development.bundle mac.zip --cross-metal mac-stream
```

Run the collector with `--cross-metal metal-stream` on that Mac. It collects
native execution only for Metal. The stream backend lacks optimized task
lowering. A desktop running the Linux compiler never supplies a Mac build
time. Unsupported compilers stay out of that host's ranking.

```sh
python3 -B -m evaluation.matched.development.proof > proofs.json
python3 -B -m evaluation.matched.development.archive --edition "$EDITION" \
    --workstation workstation.json --server server.json --mac mac.json \
    --proofs proofs.json study.json.gz
```

Omit an unavailable device or the optional proofs file. Proof replay uses
CBMC (or the executable in `$CBMC`), Kani, Metal and Sweat. Archiving
uses the study's three tiktoken encodings. The archive includes source and
collector digests. The publication step replays the input generator, reference
answers, trial counts, score and coverage. It cannot establish who ran a file
or detect all forms of fabrication. Retain the complete raw records.

## What's timed

* Four workloads share a binary input interface. Search counts occurrences
  of a case-insensitive term across 100,000 generated records. Audio applies
  an integer low-pass filter to 480,000 unsigned samples. Events count equal
  pairs in 750,000 category IDs. Telemetry parses and sums 180,000 decimal
  records. Every answer is checked using an independent calculation.
* Each workload gets one warmup and five fresh processes in shuffled order.
  Data generation, answer calculation and tool installation are excluded.
  The clock includes process startup, reading, processing and writing.
  Medians summarize wall time, CPU time and the largest resident process.
* After a warmup, each of three rounds uses two empty project directories.
  Both build the original program, then one edits the filter and builds it.
  After restoration, two different edits build concurrently. Each timed cycle
  ends with one checked audio replay. Different filter weights give different
  answers. Cached dependencies and shared compiler caches are allowed. This
  measures a small project. Large dependency graphs can behave differently.
* CPU is user plus system time for the process and reaped children. Peak RSS
  is a process high-water mark. It can miss concurrent and detached workers.
  A pair uses elapsed time to both answers, summed CPU and the larger peak.
  There is no measure of GUI responsiveness or total system RAM here.
* Six positive controls must pass. Five malformed inputs must fail cleanly
  for full rejection credit. Isolated bad edits probe a misspelling, wrong
  arity, unused binding, discarded expression and invalid constant index.
  A warning must identify the edited line. Compiled probes stop after build,
  so an unchecked invalid access is never executed. Scripts run the edited
  branch. These are narrow diagnostics and input-handling tests. They cannot
  establish general memory safety or ability to detect slow algorithms.
* An independent proof driver extracts the audio helper. The verifier must
  establish the floor inequalities for all byte pairs and reject an incorrect
  coefficient. No proof covers the stream, parser, compiler, or machine code.
  Absent evidence makes no claim about a language's verification features.

## Reading the scores

The provisional weights are declared in [results.py](results.py). Costs get
`100 * C / (C + cost)` on the same host. The three resource measures count
equally within each trial type. Trial types count equally within a category.
Tokens count the complete submitted files, including manifests, for each of
three tokenizers. They measure source length. No model calls, failed prompts,
or human development time were observed.

Correct replay is required. Safety averages clean rejection and detection of
the index edit. Strictness counts the unused binding and discarded expression.
Diagnostics average rejection and line location on the typo and arity probes.
Repeatability counts matching binary digests in separate directories, which
can depend on paths and build IDs. Interpreted programs lack this observation.
A successful proof earns its full component. An unmeasured optional component
has a range from zero to full credit, with its midpoint used for sorting.
The range measures sensitivity to missing evidence alone.

A cross-device score requires three measured machines. Compute scores within
each machine and average those scores equally. Keep all per-device results.
Two Linux machines therefore carry two thirds of the weight. Repeated trials
on one host cannot replace a missing device. The older CLI study retains its
own weights, sample sizes and history.

These public tasks can be optimized for. A fresh seed varies records and
values, but leaves algorithms exposed. Freeze recipes before sampling and
add new task families over time. Results here cannot predict an agent's
success rate on unseen software.
