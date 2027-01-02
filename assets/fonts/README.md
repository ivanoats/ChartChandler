# Bundled typefaces

The route atlas measures and draws every name with three of these files, so a map comes out the same on macOS and Linux. QGIS print maps made on Linux use all six. The factory never reads fonts from the operating system for new atlases.

| File | Used for | SHA-256 |
|---|---|---|
| `liberation/LiberationSans-Bold.ttf` | Names on print and web maps, print headings | `3973aa5054fb467dd5627245d3dc82e37bf16fe075756156a570455871351582` |
| `liberation/LiberationSans-Regular.ttf` | Print legend and margins | `4659bc0c58c5028dd488ec928d41d9265db43d9b669fc14ca8b0832daca7b144` |
| `liberation/LiberationSans-Italic.ttf` | Island names on the Linux terrain study | `830c5fa600505fb4c1a271b4271c53c44bae43f492b2a240d0e98a3a7a380121` |
| `liberation/LiberationSerif-Bold.ttf` | Linux guide cover and relief plate names | `9e66c25e20868756bf12eb24a520a4552727c9cd108f577f7ae33e3c0110e39c` |
| `liberation/LiberationSerif-Italic.ttf` | Water names and guide notes on Linux | `eaeaf7f2b12544ecde64290c1fa7ec403ff70fd58b313637b265400b20249242` |
| `liberation/LiberationSerif-Regular.ttf` | Print titles | `705903ae1382f0150f115d6f10a30f5b2f3d6ade649c474afe6366c39174fb65` |

The files are unmodified copies from the Debian package `fonts-liberation` 1:2.1.5-3. They carry the SIL Open Font License 1.1 in [their own licence file](liberation/LICENSE), separate from the Apache license of the factory.

[typefaces.py](../../services/factory/chart_chandler/renderers/typefaces.py) refuses a file whose hash differs. To change a typeface, add a new font set there rather than replacing these files, because finished jobs are checked against the set they recorded. See [ADR-027](../../docs/adr/027-bundled-typefaces.md). The [QGIS launcher](../../adapters/qgis/qgis_renderer/__init__.py) keeps its own copy of the six hashes, because the two programs share no code. See [ADR-071](../../docs/adr/071-linux-print-container.md).
