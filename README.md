<img src="site/logo.svg" width="72" alt="Agentic Language Index logo">

# Agentic Language Index

103 programming languages compared on the cost of building, checking and running code.

**[language-index.parkerhunt.me](https://language-index.parkerhunt.me/)**

The [overall leaderboard](https://language-index.parkerhunt.me/#overall)
weights development at 40%, execution at 30%, checks at 20% and source
tokens at 10%. Version 3 subtracts the weighted root mean square of the
four category gaps from 100. It includes all three Classic scores and startup.
Every entry has the original CLI programs, six new programs,
two simultaneous revisions and a deliberately broken edit. Builds include
CPU and peak memory alongside the time spent waiting.

The [application trials](https://language-index.parkerhunt.me/development/)
add incremental builds, larger inputs, diagnostics, strictness, safety
probes, reproducible builds and verification where measured. Unknown
evidence stays open from zero to full credit. Each missing test gets half credit for ranking. Compare the ranges or switch to the shared tests for a like-for-like
comparison. No autonomous task success rates or prompt budgets are measured.

Each device uses a local C reference. The combined score requires native
results on all three systems and gives each one third. The
leaderboard shows the scoring version alongside the data edition. Changing
columns keeps the overall score and rank in view. Select a score to inspect
its category scores. [Classic CLI](https://language-index.parkerhunt.me/?view=cli#chart-panel)
switches the chart and table to the original ranking by speed, memory and source tokens.
See the [overall protocol](evaluation/matched/changes/README.md) and
[application protocol](evaluation/matched/development/README.md).

## Explore results

- see the leaders for speed, memory and code size, and every language in one chart
- choose which languages every chart shows, copy a link to that exact view, and download any chart as an image or as CSV
- compare two languages head to head, and plot any two measures with their Pareto frontier
- sort and search the full table, for all programs, one family or one program
- open a language to see its version, links, all 96 results and its code
- put two languages side by side, down to the same program in both

## Run the benchmarks

Download the [overall runner](https://language-index.parkerhunt.me/development/overall.zip).
On Linux or Apple silicon use Python 3.11 or later and installed compilers.
See the [collection and replay commands](evaluation/matched/changes/README.md).

```sh
python3 overall.zip --check
python3 overall.zip results C Python
```

The following command runs the historical CLI study.

```sh
curl -fsSL https://language-index.parkerhunt.me/bench.py | python3 -I -
```

On Linux x86-64 this times eight of the languages from checksummed downloads in
about a minute and prints a ranked table. macOS and other Linux CPUs run C and
Python with a C compiler. It needs Python 3.10 or later and curl. Nothing is
installed or uploaded: the results are saved in a new folder where you run it.

Add options after the dash:

| Option | What it does |
|---|---|
| `--check` | Check the answers on fresh inputs, with no timing |
| `--add Lua Rust` | Also run languages whose toolchains you have installed |
| `--all` | Run every language. Needs every toolchain |
| `--cpu 3` | Pin the runs to one CPU |
| `--list` | List the language names |

## Add a language

[Suggest one](https://github.com/ParkerrDev/language-index/issues/new?template=language.yml) in two minutes, or port it yourself:

```sh
make new NAME="My Language"   # a working starter port
make try NAME=my_language     # builds it and checks every answer
```

[CONTRIBUTING.md](CONTRIBUTING.md) has the details.

## Rebuild the site

```sh
git clone https://github.com/ParkerrDev/language-index
cd language-index
make site    # rebuild the site into dist/ from the published trials
make check   # validate every archive, replay the scores, check the site
make serve   # open it at http://127.0.0.1:8000
```

It needs Python 3.11 or later and nothing else.

## Measure a new edition

This runs on the maintainer's machine, which keeps every compiler.

```sh
make updates   # list languages with a newer release
make edition   # install them, then build, time, score and check everything
make publish   # put the result on GitHub and the site
make schedule  # run make edition every Sunday at 03:00
```

`make edition` takes several hours and continues where it stopped.
New compilers are installed and built in a sandbox without the home folder. A
release that fails any of the 18,580 answers is held back, with the reason in
[upstream.json](evaluation/matched/upstream.json).

The development step draws one seed in the edition's state directory under
`~/.local/state/language-index/edition-N/development/`. Use the same seed on
each native host. Put the application output in that folder, and both
compressed records from the overall runner in the sibling `changes/` folder.
Use `make development` to check and import them. If the current edition is
already published, this accepts additional devices only. Existing trials,
programs, weights and proofs stay fixed. It checks the new results locally
and leaves publication to a separate step. Optional
`proofs.json` records successful positive and negative controls. The runner
creates it when Kani and CBMC are available. Set `CBMC` to choose a
particular executable. The release check validates the native results
before accepting them.

## Layout

| Path | What it holds |
|---|---|
| `kit/` | The download the one-line benchmark command fetches |
| `data/` | The timing archives of every edition, and the startup and answer checks |
| `evaluation/` | The harness: program definitions, one port per language, scoring |
| `meta/` | Links, licences and logos for each language, and a line about each program |
| `site/` | The pages, styles and scripts |
| `tools/` | `build.py` writes the site, `check.py` checks it, `new.py` and `try.py` start and test a port, `cycle.py` measures a new edition |

## Fairness

The index is run by the author of [Metal](https://metal-lang.org/), which is
ranked here. Everything that produces a number is in this repository so it can
be checked. The method page lists what the index does not tell you and the
catalogue entries that could not be measured, each with its reason.
