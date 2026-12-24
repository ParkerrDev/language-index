# Matched CLI study, edition 14

Move every entry with a newer version since [edition 13](edition13.md) to that version, and add
[six languages](#new-entries), for 100 entries.
Keep the same 96 programs, 24 families, scoring, startup samples and memory method.
Build every executable fresh, recheck it and collect fresh trials for all entries.
That gives 19,200 warmups and 76,800 measured launches across two sessions. The 99 elapsed
comparisons against C form the planned family. All 4,950 pairwise comparisons are exploratory.

Edition 13 joins the earlier editions in [frozen.json.gz](frozen.json.gz), with the
[version rule](edition11.md#version-rule) unchanged.

## New entries

Each one compiles the 96 shared trees statement for statement and passed all 18,580 answers before
timing. The linked report gives its digests, build route and departures.

| Entry | Version | License | Port | Report |
|---|---|---|---|---|
| [Dewdrop](https://dewdrop.sh/) | 0.6.0 | MITNC-1.0 | [dewdrop.py](catalogue/dewdrop.py) | [report](catalogue/reports/Dewdrop.md) |
| [Foundation](https://github.com/mirkobrombin/foundation-lang) | 1.7.0 | MIT or Apache-2.0 | [foundation.py](catalogue/foundation.py) | [report](catalogue/reports/Foundation.md) |
| [HolyC](https://holyc-lang.com/) | 0.0.17-beta | BSD-2-Clause | [holyc.py](catalogue/holyc.py) | [report](catalogue/reports/HolyC.md) |
| [Mojo](https://mojolang.org/) | 1.3.0 | MAX Platform license | [mojo.py](catalogue/mojo.py) | [report](catalogue/reports/Mojo.md) |
| [Odin](https://odin-lang.org/) | dev-2026-12a | Zlib | [odin.py](catalogue/odin.py) | [report](catalogue/reports/Odin.md) |
| [Zed](https://github.com/ZedPL/zedc) | 0.9.0 | MIT | [zed.py](catalogue/zed.py) | [report](catalogue/reports/Zed.md) |

- **Dewdrop** joins at its author's request in
  [issue 10](https://github.com/ParkerrDev/language-index/issues/10). Its compiler writes a static
  executable without libc. Overflow wraps and a bad index stops the program.
- **Foundation** has no optimization switch. The entry uses its default LLVM backend, because the
  project calls the new Forge backend experimental. Overflow and a bad index stop the program.
- **HolyC** is measured with hcc, the Linux compiler by James Barford-Evans, and not with the
  TempleOS compiler. Overflow wraps and indices are not checked.
- **Mojo** tunes for the host CPU by default, as Hale and LLMLang do. Its programs load the runtime
  libraries of the compiler, which shows in startup and memory.
- **Odin** is built with `-o:speed`, which keeps bounds checks. Overflow wraps.
- **Zed** is Luke Hutchison's dataflow language and not the editor. Its names are bound once, so
  every `while` becomes Zed's `loop` with carried values. Its integers are exact and grow instead of
  overflowing. A failed index is a value the program must handle, so it does not stop the program.
  The release lacks the static runtime its compiler links, so that was built from the same tag.

## Updated entries

<!-- updated entries -->
| Entry | Edition 13 | Edition 14 | Revision |
|---|---|---|---|
| AILANG | 1.5.0 | 1.6.1 | f294d09c768b |
| Alien | 604a7f8c (native O2) | 12a14299 (native O2) | 12a1429931de |
| Blood | 0.0.21 | 0.0.22 | 0d07ddcf8972 |
| Koru | 0.1.7 (6fe6075a0, Zig 0.15.2, ReleaseFast) | 0.1.7 (1837aafff, Zig 0.15.2, ReleaseFast) | 1837aafffcc5 |
| Millipede | 0.1.0+38105d2 | 0.1.0+10f3d74 | 10f3d74c2d1a |
| Omega | 1.6.0 (b6b7135c7, native) | 1.7.1 (72a487132, native) | 72a487132fe3 |
| SEMAPRAX | 0.12.0 | 0.13.0 | f3578ff6d242 |
| Sigil | 0.0.0 (9f8e1ad) | 0.0.0 (6d90089) | 6d90089faf71 |
| Sweat | 1.2.2 | 1.2.4 | 10936e323918 |
| Ultra | 0.83.0 | 0.87.0 | 572fbf4b260f |
| VibeLang | 805dc4f7 | 1eaa05ed | 1eaa05ed87dd |
<!-- end -->

Every download matches the digest its release publishes, or comes from the named commit.
Each new version passed all 18,580 answers before it replaced the old one.

- **Outside the table:** Rust goes to 1.101.0 and Kova to 0.2.0. AICore, NanoLang and Vera go to
  newer commits that keep their version numbers.
- **Omega and Sweat** match [PR 11](https://github.com/ParkerrDev/language-index/pull/11) and
  [PR 8](https://github.com/ParkerrDev/language-index/pull/8) by their authors.
- **Ultra** takes the port its author prepared in
  [PR 9](https://github.com/ParkerrDev/language-index/pull/9). Functions now declare their effects, and
  `/=`, `%=` and a general unary minus replace the earlier workarounds.
- **Fixed:** ZeroLang 0.3.4 is the last release that compiles source code.
- **Not added:** Bend 2.0.41 still has no signed 64-bit integer. Unit is a visual language and rzk is
  a proof assistant, so neither can hold the shared programs. Jai has no public compiler.
