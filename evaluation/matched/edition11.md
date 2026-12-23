# Matched CLI study, edition 11

Move every entry from [edition 10](edition10.md) to its newest upstream version, and
replace Blood's bawk with [Blood](https://blood-lang.org/) itself, and add
[H](https://h-lang.dev/). The field has 93 entries.

Keep the same 96 programs, 24 families, scoring and memory method.
Build every executable fresh, recheck it and collect fresh trials for all 93 entries.
Each session uses a warmup and four measured launches per program and entry.
That gives 17,856 warmups and 71,424 measured launches across two sessions.
Run startup and extra answer checks separately. The 92 elapsed comparisons
against C form the planned family. All 4,278 pairwise comparisons are exploratory.

Earlier editions keep what they measured. Their protocol, field, build plans and
version strings are stored in [frozen.json.gz](frozen.json.gz), and their archives
are validated against it, so updating a port does not change an old result.

## Version rule

Each entry takes its newest tagged release when that release is at or after the
edition 10 pin. When the edition 10 pin was an untagged commit newer than every tag,
the entry takes the head of its default branch. No entry moves to an older version.
An entry stays on its edition 10 version only when every newer version fails the
answer check or cannot build the port without breaking the port rules. Each such
case is listed below with its reason.

## Blood

Edition 2 to 10 ran the suite as AWK through bawk 0.1.1, an AWK interpreter written
in Blood. Edition 11 retires that entry and adds a native [Blood port](catalogue/blood.py)
on the [v0.0.19 release](https://github.com/anomalyco/blood/releases/tag/v0.0.19)
(tag commit 2d107f137191), checked against the release's SHA256SUMS.txt.
`blood build --release` compiles the suite; Blood generates and links code through the
host clang. Blood has no default integer type, so every variable is `i64`, and signed
overflow traps in release builds. Blood has no formatter yet: the layout follows
`blood guide` and Blood's own code, and `blood lint` reports no findings. The
[toolchain report](catalogue/reports/Blood.md) records the download and digest.

## H

[H](https://github.com/hlangdev/h-lang) was requested by its author in
[issue 5](https://github.com/ParkerrDev/language-index/issues/5). The [port](catalogue/hlang.py)
uses the [v0.5.2 release](https://github.com/hlangdev/h-lang/releases/tag/v0.5.2)
(tag commit fc147507), checked against the release's SHA256SUMS.txt, and builds with
`hlc -O3 --no-gc`, the mode the author recommends. H has other garbage collection modes,
which this edition does not measure. Integers are H's default `I64`; signed overflow wraps
and a bad index aborts. `hlfmt` leaves the generated file unchanged. Under `--no-gc` the
compiler refuses `std/env.args`, `std/process.argv` and string interpolation, so the driver
reads its arguments through `hl_argc` and `hl_argv`, the entry points of H's own no-GC
runtime, declared with `extern "C"` exactly as `std/process.hln` declares them. The kernels
call nothing outside H. The [toolchain report](catalogue/reports/H.md) records the download
and digest. H's logo is a trademark of its author and appears only on H's own entry.

## Catalogue entries

| Entry | Edition 10 | Edition 11 | Revision |
|---|---|---|---|
| Agentica | 0.46.0 | 0.48.0 | 6db9c7afa518 |
| AILANG | 1.0.2+898853d | 1.4.1 | 9f6afb7d1b77 |
| Aver | 0.40.0-dev | 0.40.0 | fd090ae015c2 |
| BuildLang | 2.11.0 | 2.11.2 | a6cff4d85a05 |
| F* | v2026.12.06 | v2026.12.20 | 5087496e942f |
| Faber | 1.38.0 | 1.41.0 | d3782bfd21ee |
| Goose | be0d98b2 | 6a4acbf2 (default branch head) | 6a4acbf24437 |
| Hale | 0.50.0 | 0.56.0 | e1a9392a4099 |
| Hot | 3.0.24 | 3.0.27 | 6a73dfef0c5f |
| ilo | 26.5.0 | 2.0.0 | d5a62a9f3365 |
| Intent | dev-2061364 | dev-c8933f0 (default branch head) | c8933f0a461d |
| Kujo | 1.10.0 | 1.11.0 | 82c79a67849d |
| LLMLang | 0.5.0 | 2.0.0 | 474ecaba20de |
| Lom | 1.18.0 (ff8104) | 1.18.0 (tag commit) | 70548cf2ceed |
| Lumen | 0.6.3 | 0.7.0 | 43ae8ac2fa5b |
| Millipede | 0.1.0+cec903f | 0.1.0+113ff3e | 113ff3e3e09c |
| NanoLang | 5.1.0 (3f036c2) | 5.1.0 (default branch head) | 45b2c502d94f |
| Omega (CathedralOS) | 0.1.0-alpha.6 | 0.1.0-alpha.8 | 1352ed2b5bbb |
| Quod | 1.4.0 | 1.5.1 | 7040b5f431d9 |
| SEMAPRAX | 0.10.1 | 0.12.0 | 46d94de76cd9 |
| Sigil | 0.0.0 (f0157b4) | 0.0.0 (0de0d01) | 0de0d01edc9a |
| Sweat | 1.1.2 | 1.1.5 | 2d6d19d52a6c |
| Vera | 0.2.11 (0d643753) | 0.2.11 (default branch head) | 8002da37a1d0 |

AICore, Astra, BHC, Calor, Clank, Codong, Goth, H0, Idris, ll-lang, Modula-9, MoonBit,
Prove, Raptor, Rattle, Tacit, Truss, Ultraviolet, V, VibeLang, Vow and With were
already at their newest version. Rattle has no releases or tags, and 3237c149 is
still the head of its default branch. V has no weekly tag after weekly.2026.50.
MoonBit's latest archive is byte for byte the pinned one. SEMAPRAX tagged v0.13.0
during collection without a release binary, so it stays on 0.12.0.

Goose's newest tag, v2026.6, is 135 commits older than the edition 10 pin, so Goose
takes the head of its default branch. Intent's newest tag, v0.4.0, is also older than
its pin; the edition 6 notes say it had no release tag, which is no longer true.

### Port changes the new versions required

- **Sweat 1.1.5** ([PR 4](https://github.com/ParkerrDev/language-index/pull/4), by the
  Sweat author): the emitter now writes `min=` and `max=` updates, counted loops, inlines
  `len` when it is read at most three times, declares the table as `var table[257]` and
  lays out short kernels on one line. These are Sweat idioms the author chose; the
  algorithms, loop order and early exits are unchanged, and the source token count drops.
- **BuildLang 2.11.2** ([PR 3](https://github.com/ParkerrDev/language-index/pull/3)):
  a version bump with the same port.
- **Omega (CathedralOS) alpha.8**: plain `bool` is rejected, so the driver's `negative`
  parameter is `bool8`; the system imports moved to `{system}/arguments/arguments.omg`
  and `{system}/console/console.omg`; the source follows the new `omega source format`
  layout.
- **Faber 1.41**: the `int` spelling is rejected (E1980), so the same integer type is
  written `signed`.
- **ilo 2.0**: the source extension is `.@`; a `.ilo` file prints a deprecation hint on
  stderr, so the suite is `suite.@`.
- **LLMLang 2.0**: types are required on the shape field and every function result,
  input and output go through `I io stdin` and `I io stdout`, and the native `%`
  replaces the `rem` helper. LLMLang 2.0 also builds for x86-64-v3 instead of the native
  CPU and no longer forks worker threads, so part of any timing change comes from that.
- **F\* v2026.12.20**: the release's OCaml library sources are the same as v2026.12.06;
  the new `fstar.exe` reports `compiler=Cherry (clang-21)`. Extraction still writes OCaml.

## Language-specific entries

- **Alien** moves to 834abc8b3ba8996ec3da8119b355df96134fc99e, the head of `main`.
- **Gig** moves to 2458ad01587616f734c2bf1a76d155566ec8c3ce, the head of the `gig`
  branch, still `0.1.0-dev`.
- **Koru** moves to a7af76aa7221faa3e75a69c7c7a5e650109574dc, still `koruc 0.1.7` with
  Zig 0.15.2. Upstream removed `cond(...)`, so the dispatch is `pick = switch()` with
  `| [k == N]` arms and `| default -> -1`. The kernels are unchanged.
- **Pomarlang** moves to the official 0.1.2 release binary.
- **Omega** moves to the compiler in tag
  [v1.3.0](https://github.com/drakestapleton/omega-mv/tree/v1.3.0),
  89ff769063fb6377e55b10632bc64cd10eae6285, the same `seed/out/omc-x86_64` as the head of
  `main` (sha256 cbffc17ce01858c85bde3e6fca477e3c269a26a9ee595b612755efaf7ab41d55, checked
  against the committed `.sha256`). It compiles the edition 9 and 10 OM-2 source unchanged.
  [PR 6](https://github.com/ParkerrDev/metal-lang/pull/6) prepared an Omega `short {}`
  port for commit 9c4b9ef47, but that commit is not public: no branch, tag or commit of
  omega-mv contains it, and no public compiler accepts `short {` (the infix front end
  lists `short` only as a type). The short port stays in [omega.py](omega.py) for the
  first edition whose compiler is public.
- **Fire stays at 0.0.3.2.** Release 0.0.3.12 returns 56 instead of 30 on `nonadjacent`,
  and 0.0.3.11 fails seven tasks.
- **ZeroLang stays at 0.3.4.** From 0.10.0 Zero takes programs as hex bytes and has no
  `import` or `build` command, so 0.3.4 is the last release of the compiled language.
- **Kova stays at 0.1.0**, its only version tag; newer releases are bootstrap seeds.
- **Metal** is built by the compiler at the edition's revision.

## Mainstream toolchains

| Entry | Edition 10 | Edition 11 |
|---|---|---|
| Rust | 1.99.0 | 1.100.1 |
| Go | 1.26.11 | 1.27.5 |
| Java | 21.0.13.1 | 27.0.1.1 |
| Kotlin | 2.4.21 | 2.5.0 (on Java 27) |
| Scala | 2.13.16 | 3.10.1 (on Java 27) |
| Dart | 3.14.1 | 3.14.5 |
| JavaScript, TypeScript | Node 26.14.0 | Node 26.15.1 |
| C#, F#, Visual Basic | SDK 10.0.114, net10.0 | SDK 11.0.101, net11.0 |
| Haskell | GHC 9.6.7 | GHC 9.14.2 |
| Tcl | 8.6.16 | 9.1.0 |
| PHP | 8.5.13 | 8.6.1 |
| Ruby | 3.4.13 | 4.0.10 |
| Python | 3.14.10 | 3.15.3 |
| OCaml | 5.5.0 | 5.5.2 |
| Nim | 2.4.2 | 2.4.4 |
| Pascal | FPC 3.2.2 | FPC 3.2.4 |
| Lean | 4.34.0 | 4.37.1 |
| Objective-C | clang 23.1.5 | clang 23.1.7 |
| AWK | gawk 5.4.1 | gawk 5.4.2 |

Java takes release 27, the newest, rather than 25 LTS, since the port compiles
unchanged. Scala moves to Scala 3 because the same `Suite.scala` compiles with no
errors or warnings; `SCALA_LIB` names the Scala 3 library jar. .NET moves to 11, the
system SDK and runtime: the private .NET 10 folder holds a runtime and no SDK, so the
edition 10 build can no longer be reproduced. Calor and ll-lang reuse the same project
and also build net11.0. Ruby and Python are built from the official source releases.
C, C++, Fortran, Ada, Crystal, Zig, D, Swift, SBCL, Guile, Vala, R, Lua, Perl and Bash
were already at their newest release. No port source changed.
