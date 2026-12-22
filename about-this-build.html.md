# About this build

This documentation was built on **2026-12-22 20:37 UTC** from commit 00730e0 on branch main, for **arioso 0.0.97** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.97) is ahead of the latest release on PyPI (0.0.96): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 00730e089b65def8890ee62a7c23657ce9b5824e |
| Branch              | main                                     |
| Tags at this commit | 0.0.97                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/thorwhalen/arioso     |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/arioso                                                             |
| Run          | 51163019756                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 52158b66a36adfaf5c275e5fb8efd4509e4add80 (in the history of the built commit) |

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

Latest release: 0.0.96, older than the documented version (0.0.97).

## Reproduce

```bash
git clone https://github.com/thorwhalen/arioso && cd arioso
git checkout 00730e089b65def8890ee62a7c23657ce9b5824e
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
