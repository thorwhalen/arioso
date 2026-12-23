# About this build

This documentation was built on **2026-12-23 08:25 UTC** from commit b19f74a on branch main, for **arioso 0.0.100** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | b19f74a5c1401b8e59685fd7ca7cadc1c81a6ebe |
| Branch              | main                                     |
| Tags at this commit | 0.0.100                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 51285572940                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | f302140b7ec10f6396c0ee636baed45022da6ac9 (in the history of the built commit) |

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

Latest release: 0.0.100, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout b19f74a5c1401b8e59685fd7ca7cadc1c81a6ebe
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
