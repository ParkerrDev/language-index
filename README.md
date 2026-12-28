# Agentic Language Index

Compare what it costs to build and run the same programs in different languages, and see which mistakes each toolchain catches.

[Open the leaderboard](https://language-index.parkerhunt.me/) · [Try the compiler weights](https://language-index.parkerhunt.me/?m=development#chart-panel)

<p align="center">
  <a href="https://language-index.parkerhunt.me/">
    <img src="https://api.microlink.io?url=https://language-index.parkerhunt.me/&amp;screenshot=true&amp;fullpage=true&amp;crop=center&amp;embed=screenshot.url" alt="Agentic Language Index leaderboard" width="100%">
  </a>
</p>

<details>
<summary><b>Read the scores</b></summary>

The [overall index](https://language-index.parkerhunt.me/#overall) gives compiler costs 40% of the weight, runtime 30%, checks 20% and source tokens 10%. Select a category and a language to see how each test contributes. Drag a slider to change the balance within that category. Copy the chart link to share your settings. The full table keeps the published scores.

Version 3 subtracts the weighted root mean square of the four category gaps from 100. It includes all three [Classic CLI](https://language-index.parkerhunt.me/?view=cli#chart-panel) scores and startup. Each machine uses C as its reference. The combined ranking requires native results for the full field on all three machines and gives each machine equal weight.

Every entry runs the CLI suite and six more programs. We time two simultaneous builds and test a deliberately broken edit. The [application trials](https://language-index.parkerhunt.me/development/) cover larger inputs, incremental builds, diagnostics, strictness, safety, reproducibility and formal verification for a subset of languages.

Missing tests earn half credit. The score range shows what zero or full credit would do. Use [shared tests](https://language-index.parkerhunt.me/?view=shared#overall) to compare the same tests across languages. We don't measure autonomous task success or prompt budgets.

See the [overall protocol](evaluation/matched/changes/README.md) and [application protocol](evaluation/matched/development/README.md).

</details>

<a id="explore-results"></a>
<details>
<summary><b>Explore results</b></summary>

- see the leaders for speed, memory and code size, and every language in one chart
- choose which languages every chart shows, copy a link to that exact view, and download any chart as an image or as CSV
- compare two languages head to head, and plot any two measures with their Pareto frontier
- sort and search the full table, for all programs, one family or one program
- open a language to see its version, links, all 96 results and its code
- put two languages side by side, down to the same program in both

</details>

<a id="run-the-benchmarks"></a>
<details>
<summary><b>Run the benchmarks</b></summary>

Download the [overall runner](https://language-index.parkerhunt.me/development/overall.zip).
On Linux or Apple silicon use Python 3.11 or later and installed compilers.
See the [collection and replay commands](evaluation/matched/changes/README.md).

```sh
python3 overall.zip --check
python3 overall.zip results C Python
```

For the historical CLI study, inspect [the installer](https://language-index.parkerhunt.me/bench.py) before running it.

```sh
curl -fsSL https://language-index.parkerhunt.me/bench.py | python3 -I -
```

On Linux x86-64 this times eight of the languages from checksummed downloads in
about a minute and prints a ranked table. macOS and other Linux CPUs run C and
Python with a C compiler. It needs Python 3.10 or later and curl. Nothing is
installed or uploaded. The command saves results in a new folder.

Options go after the dash.

| Option | What it does |
|---|---|
| `--check` | Check the answers on fresh inputs, with no timing |
| `--add Lua Rust` | Also run languages whose toolchains you have installed |
| `--all` | Run every language. Needs every toolchain |
| `--cpu 3` | Pin the runs to one CPU |
| `--list` | List the language names |

</details>

<a id="add-a-language"></a>
<details>
<summary><b>Add a language</b></summary>

[Suggest one](https://github.com/ParkerrDev/language-index/issues/new?template=language.yml) in two minutes, or port it yourself:

```sh
make new NAME="My Language"   # a working starter port
make try NAME=my_language     # builds it and checks every answer
```

[CONTRIBUTING.md](CONTRIBUTING.md) has the details.

</details>

<a id="rebuild-the-site"></a>
<details>
<summary><b>Rebuild the site</b></summary>

```sh
git clone https://github.com/ParkerrDev/language-index
cd language-index
make site    # rebuild the site into dist/ from the published trials
make check   # validate every archive, replay the scores, check the site
make serve   # open it at http://127.0.0.1:8000
```

It needs Python 3.11 or later and nothing else.

</details>

<a id="measure-a-new-edition"></a>
<details>
<summary><b>Measure a new edition</b></summary>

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

</details>

<a id="layout"></a>
<details>
<summary><b>Layout</b></summary>

| Path | What it holds |
|---|---|
| `kit/` | The download the one-line benchmark command fetches |
| `data/` | The timing archives of every edition, and the startup and answer checks |
| `evaluation/` | The harness: program definitions, one port per language, scoring |
| `meta/` | Links, licences and logos for each language, and a line about each program |
| `site/` | The pages, styles and scripts |
| `tools/` | `build.py` writes the site, `check.py` checks it, `new.py` and `try.py` start and test a port, `cycle.py` measures a new edition |

</details>

## Fairness

The index is run by the author of [Metal](https://metal-lang.org/), which is
ranked here. Everything that produces a number is in this repository so it can
be checked. The method page lists what the index does not tell you and the
catalogue entries that could not be measured, each with its reason.
