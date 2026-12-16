# About this build

This documentation was built on **2026-12-16 14:29 UTC** from commit e69fd25 on branch main, for **arioso 0.0.80** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.80) is ahead of the latest release on PyPI (0.0.79): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | e69fd25e7ae3ce17d71d3afc6bf3aaca87cae6db |
| Branch              | main                                     |
| Tags at this commit | 0.0.80                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 49819495490                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 51afc96f2cd0fe4f7ce7e85b987b9b0ccca4d06c (in the history of the built commit) |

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

Latest release: 0.0.79, older than the documented version (0.0.80).

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout e69fd25e7ae3ce17d71d3afc6bf3aaca87cae6db
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
