# About this build

This documentation was built on **2026-12-16 14:09 UTC** from commit 8c87dee on branch main, for **arioso 0.0.79** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 8c87dee134a6d3ce55563d61bd5fd7364f0b0ec1 |
| Branch              | main                                     |
| Tags at this commit | 0.0.79                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 49815048616                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | ec4dbcd664570a9372f14ad5dd99d34ee8ffc158 (in the history of the built commit) |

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

Latest release: 0.0.79, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout 8c87dee134a6d3ce55563d61bd5fd7364f0b0ec1
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
