# About this build

This documentation was built on **2026-12-22 00:59 UTC** from commit ae5ac7c on branch main, for **arioso 0.0.82** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.82) is ahead of the latest release on PyPI (0.0.81): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | ae5ac7cfe9b1b8f58a4a849997301313dab7cda8 |
| Branch              | main                                     |
| Tags at this commit | 0.0.82                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 50939819987                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | edfbb26866e8b9ea51bf3d8297f111c7ba9f3335 (in the history of the built commit) |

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

Latest release: 0.0.81, older than the documented version (0.0.82).

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout ae5ac7cfe9b1b8f58a4a849997301313dab7cda8
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
