# About this build

This documentation was built on **2026-12-23 13:37 UTC** from commit 5f34eeb on branch main, for **arioso 0.0.101** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.101) is ahead of the latest release on PyPI (0.0.100): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 5f34eebc25e479ea8035808733ce7531aac42b0a |
| Branch              | main                                     |
| Tags at this commit | 0.0.101                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 51345059626                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 286bf83fbd0b699a2798eef7f2094de6910dfee7 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme pydata_sphinx_theme) |
| accent        | #923240                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.100, older than the documented version (0.0.101).

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout 5f34eebc25e479ea8035808733ce7531aac42b0a
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
