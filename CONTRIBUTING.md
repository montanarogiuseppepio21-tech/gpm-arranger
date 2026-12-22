# Contributing

Issues can be written in English or Italian.

## Setup

```sh
git clone https://github.com/montanarogiuseppepio21-tech/gpm-arranger
cd gpm-arranger
pip install -e ".[dev]"
ruff check .
pytest
```

On Windows, if numba fails with "filename or extension is too long", use a virtual environment in a shorter path.

## Guidelines

- Keep a pull request to one change, and add a test that fails without it.
- **Never commit audio.** Tests generate their own in `tests/make_test_track.py`. To report a wrong analysis,
  name the track and describe its real structure; do not upload copyrighted music.
- Changes to detection thresholds need evidence: say which tracks you tried and what changed.
- Update `CHANGELOG.md` when users will notice the change.

## Releases

Update the version in `pyproject.toml` and `gpm_arranger/__init__.py`, move the changelog entries under the new
version, then tag `vX.Y.Z` and publish a GitHub release.
