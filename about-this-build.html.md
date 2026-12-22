# About this build

This documentation was built on **2026-12-22 20:46 UTC** from commit cfbfa20 on branch main, for **arioso 0.0.98** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | cfbfa203773a8ab4b617a4b5358b2942f67d73ad |
| Branch              | main                                     |
| Tags at this commit | 0.0.98                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 51164756716                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 14b7494131e3ba9a59481645c9393f8ad69e7621 (in the history of the built commit) |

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

Latest release: 0.0.98, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout cfbfa203773a8ab4b617a4b5358b2942f67d73ad
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
