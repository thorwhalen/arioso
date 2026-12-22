# About this build

This documentation was built on **2026-12-22 01:53 UTC** from commit 239c645 on branch main, for **arioso 0.0.85** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.85) is ahead of the latest release on PyPI (0.0.84): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 239c6459ee04c6bc6acbd30700e9f545eabd7a04 |
| Branch              | main                                     |
| Tags at this commit | 0.0.85                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 50948226653                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | b5ae4dc87f2c5e0226126f13126175a1ef5d6789 (in the history of the built commit) |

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

Latest release: 0.0.84, older than the documented version (0.0.85).

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout 239c6459ee04c6bc6acbd30700e9f545eabd7a04
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
