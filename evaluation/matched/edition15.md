# Matched CLI study, edition 15

Move every entry with a newer release since [edition 14](edition14.md) to that release.
Keep the same 96 programs, 24 families, scoring, startup samples and memory method.
Build every executable fresh, recheck it and collect fresh trials for all entries.

Edition 14 joins the earlier editions in [frozen.json.gz](frozen.json.gz), with the
[version rule](edition11.md#version-rule) unchanged.

## New entries

The field grows from 100 to 103 languages. Each new port passed the same 18,580
answer checks before collection. There are 19,776 warmups and 79,104 timed program
launches across two sessions, plus separate startup and memory trials.

- [CleverLang](catalogue/cleverlang.py) uses 0.4.2 with checked arithmetic. The
  0.4.3 tag had no matching Linux package at the official download endpoint.
- [Kit Lang](catalogue/kitlang.py) uses 2026.7.12 and Zig 0.16.0. Loops use tail
  calls. The table uses immutable list updates. Integer division and remainder
  use Int.div and Int.mod.
- [HV](catalogue/hv.py) uses 0.1.0 with H 0.5.3. It shares H's kernels and
  uses its own driver. The strict Broker and Target startup path is included.
  Peak memory follows the launched process, so it excludes separate worker memory.

## Toolchain notes

Ruby moved from 4.0.10 to 4.1.0 and Pomarlang from 0.1.2 to 0.1.3.
AILANG 1.6.4 runs with `AILANG_NO_CACHE=1` to preserve compilation on every launch.
With no cache directory, its new default writes a warning to standard error.
The check continues to require empty standard error.

AICore, NanoLang and Vera moved to newer commits without changing their version
numbers. NanoLang uses its C bootstrap compiler. Its second stage failed to build,
but the bootstrap compiled the full suite and passed all answers.
Sweat 1.2.6 and SEMAPRAX 0.14.0 were tagged without matching Linux release files.
ZeroLang 0.3.4 remains the last release that compiles source files.

## Updated entries

<!-- updated entries -->
| Entry | Edition 14 | Edition 15 | Revision |
|---|---|---|---|
| AILANG | 1.6.1 | 1.6.4 | 409aab703914 |
| Alien | 12a14299 (native O2) | 083ffa1e (native O2) | 083ffa1efea1 |
| Blood | 0.0.22 | 0.0.23 | f3fc22cb0bea |
| Clank | dev+8f31b35 | dev+4c38fd7 | 4c38fd7f0f43 |
| Dewdrop | 0.6.0 | 0.7.0 | b597e3d9b87a |
| Fire | 0.0.3.9 (native, system dialect) | 0.0.3.13 (native, system dialect) | v0.0.3.13 |
| Foundation | 1.7.0 | 1.7.1 | d29841166501 |
| H | 0.5.2 | 0.5.3 | 93e5376f66bf |
| Koru | 0.1.7 (1837aafff, Zig 0.15.2, ReleaseFast) | 0.1.7 (47f27a77c, Zig 0.15.2, ReleaseFast) | 47f27a77c4f9 |
| Omega | 1.7.1 (72a487132, native) | 2.0.2 (cd4e8a353, native) | cd4e8a353478 |
| Quod | 1.6.0 | 1.7.0 | d0c90b4e1749 |
| Sigil | 0.0.0 (6d90089) | 0.0.0 (1fe07cf) | 1fe07cf65db8 |
| Ultra | 0.87.0 | 0.88.2 | 93bb7bbe9b2d |
| VibeLang | 1eaa05ed | 46419878 | 464198786b44 |
<!-- end -->
