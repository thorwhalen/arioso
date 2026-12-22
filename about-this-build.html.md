# About this build

This documentation was built on **2026-12-22 05:36 UTC** from commit bb46a4b on branch main, for **arioso 0.0.88** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | bb46a4b94256e108bb5535f794cd8d06cc570e82 |
| Branch              | main                                     |
| Tags at this commit | 0.0.88                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 50981986662                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 6021ac9c45fcd56f1bdc905b6bdb125e175c81ca (in the history of the built commit) |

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

Latest release: 0.0.88, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout bb46a4b94256e108bb5535f794cd8d06cc570e82
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
