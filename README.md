<img src="site/logo.svg" width="72" alt="Agentic Language Index logo">

# Agentic Language Index

103 programming languages in the CLI study, with a separate development leaderboard.

**[language-index.parkerhunt.me](https://language-index.parkerhunt.me/)**

The [development leaderboard](https://language-index.parkerhunt.me/development/)
compares the time to a checked answer after an edit, concurrent builds, CPU
time, memory, larger application workloads and evidence from compiler checks.
Each device gets its own results. A combined score requires all three.
See the [protocol and replay commands](evaluation/matched/development/README.md).

The historical CLI ranking uses one Linux core, 96 small programs and three
equal costs, time, peak memory and source tokens. C scores 50. The builds
table shows a separate release measurement for every toolchain with a build
step. Neither study measures real agent success rates.

On the site you can:

- see the leaders for speed, memory and code size, and every language in one chart
- choose which languages every chart shows, copy a link to that exact view, and download any chart as an image or as CSV
- compare two languages head to head, and plot any two measures with their Pareto frontier
- sort and search the full table, for all programs, one family or one program
- open a language to see its version, links, all 96 results and its code
- put two languages side by side, down to the same program in both

## Run the benchmarks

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

The development step draws one seed under the edition's state directory in
`~/.local/state/language-index/edition-N/development/`. To add another host
use the same seed, save the native output as `server.json` or `mac.json` in
that directory, and run `make development`. If the current edition is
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
