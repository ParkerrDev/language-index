# Matched CLI study, edition 17

Move every entry with a newer release since [edition 16](edition16.md) to that release.
Keep the original CLI series comparable across 96 programs and 24 families.
Build every executable fresh, recheck it and collect fresh trials for all entries.

Edition 16 joins the earlier editions in [frozen.json.gz](frozen.json.gz), with the
[version rule](edition11.md#version-rule) unchanged.

## Building the suite

After timing, the SHA-256 of the finished trial archive seeds a second set of
inputs. Every language also keeps the fixed audit inputs. Replay regenerates
both and checks the exact answers. This changes the data in every edition,
while keeping the timed CLI series comparable. New application workloads,
builds after edits and two-worker trials have a [separate protocol](development/README.md).

This edition runs each language's build alone. For every invoked build step,
the CLI timer records elapsed time, user and system CPU time, faults, context
switches and maximum resident KiB. The comparison adds times and takes the
largest single process peak across steps. A multi-process build can occupy
more memory at once. Compiler services outside the process tree can escape
these counters. Source generation, downloads, tool version probes and the
Kova source formatting pass are outside the measurement.

Build directories start empty. Installed dependencies and system caches can
be warm. The readings describe one release build per language, including the
checks required by its adapter. A language with no build step has no build
reading. These samples do not enter the historical CLI score.

[Sweat 1.2.8](https://github.com/ParkerrDev/language-index/pull/17) uses the
contributed dispatch emitter. Kova moves from 0.2.0 to 0.3.2 (73d067b4166a).
NanoLang uses the C bootstrap compiler after the second stage rejected this
system's assembler. ZeroLang stays on the last release that compiles source.

## Updated entries

<!-- updated entries -->
| Entry | Edition 16 | Edition 17 | Revision |
|---|---|---|---|
| Agentica | 0.50.0 | 0.50.1 | e562fa1ae485 |
| AICore | 0.1.0 (aa688b746) | 0.1.0 (5fa14dec3) | 5fa14dec3287 |
| Alien | 9787caea (native O2) | 8ea314a3 (native O2) | 8ea314a3daba |
| Aver | 0.40.0 | 0.40.1 | f18300a12514 |
| BHC (Haskell) | 0.2.35 | 0.2.36 | 17f8b09d15ed |
| Blood | 0.0.24 | 0.0.25 | 427981f4d5a5 |
| Faber | 1.42.0 | 1.43.0 | 4d035a9b3b9b |
| Fire | 0.0.3.13 (native, system dialect) | 0.0.3.15 (native, system dialect) | v0.0.3.15 |
| Foundation | 1.7.3 | 1.7.5 | 625b87f957ba |
| H0 | 0.1.1 (017272080) | 0.1.1 (9d853f94a) | 9d853f94a57f |
| Hot | 3.0.29 | 3.0.33 | 5fdee4b6093c |
| HV | 0.1.0 | 0.1.1 | c3a7ce6d0edb |
| Koru | 0.1.7 (47f27a77c, Zig 0.15.2, ReleaseFast) | 0.1.7 (8630f215d, Zig 0.15.2, ReleaseFast) | 8630f215d545 |
| LLMLang | 2.0.3 | 2.0.8 | a4074ccc0a6a |
| Millipede | 0.1.0+10f3d74 | 0.1.0+6ee8661 | 6ee8661163bf |
| Modula-9 | 0.32.0 | 0.33.1 | 3642a74f5ee0 |
| NanoLang | 5.1.0 (72ae8982c) | 5.1.0 (db7b13410) | db7b1341033e |
| Omega | 2.0.3 (120c1ba22, native) | 2.1.0 (398929940, native) | 39892994061e |
| Quod | 1.9.0 | 1.11.0 | 4f533629ab8a |
| SEMAPRAX | 0.13.0 | 0.14.0 | cdeb42d639aa |
| Sigil | 0.0.0 (1fe07cf) | 0.0.0 (0397e7f) | 0397e7fe24aa |
| Sweat | 1.2.7 | 1.2.8 | dc031f1e154b |
| Vera | 0.2.11 (8c2742b54) | 0.2.11 (15e637129) | 15e6371298a4 |
| VibeLang | 96eeaf6c | 0c399181 | 0c3991812d31 |
<!-- end -->
