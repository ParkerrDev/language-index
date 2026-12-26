<img src="site/logo.svg" width="72" alt="Agentic Language Index logo">

# Agentic Language Index

103 programming languages, ranked for coding agents on the same 96 programs.

**[language-index.parkerhunt.me](https://language-index.parkerhunt.me/)**

Every language runs the same small programs on one reserved core. Each gets a
score for what an agent pays for (run time, memory and tokens of code),
measured against C, which sits at 50. It does not rank what people like to write.
Every answer is checked, and every program, input and timing is published.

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

`make edition` takes about two and a half hours and continues where it stopped.
New compilers are installed and built in a sandbox without the home folder. A
release that fails any of the 18,580 answers is held back, with the reason in
[upstream.json](evaluation/matched/upstream.json).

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
