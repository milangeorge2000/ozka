# Contributing

You need a Mac and [uv](https://docs.astral.sh/uv/). Tests need no API key.

    git clone https://github.com/milangeorge2000/ozka && cd ozka
    git switch dev
    uv sync
    uv run pre-commit install

## Branches

| Branch | Means | How changes arrive | What runs |
|---|---|---|---|
| `dev` | Latest work | Pull request, or a push by the owner | CI |
| `qa` | Being tried out | Pull request from `dev` | CI, install test, then a release candidate (`v0.2.0-rc.1`) |
| `prod` | Released, the default branch | Pull request from `qa` | CI, install test, the owner's approval, then a release (`v0.2.0`) |

Use merge commits between these branches, not squash, or their histories drift apart.

## Hooks

| When | What runs |
|---|---|
| Commit | File hygiene, ruff (lint and format), mypy, codespell, gitleaks, actionlint, zizmor, `uv.lock` check |
| Commit message | [Conventional Commits](https://www.conventionalcommits.org): `feat:`, `fix:`, `docs:`, ... |
| Push | The offline tests |

CI runs the same hooks, so skipping them locally only delays the failure.

## Release

1. Raise `version` in `pyproject.toml`, run `uv lock`, and date the section in `CHANGELOG.md`.
2. Open a pull request from `dev` to `qa`. Merging it publishes a release candidate. Try it.
3. Open a pull request from `qa` to `prod`. Merge it, then approve the `prod` deployment.

If the version already has a release, step 3 publishes nothing.
