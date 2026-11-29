# Contributing

Bug reports and bank-export samples are the most useful contributions. **Remove or replace all real names, account numbers and amounts before attaching anything.**

1. `python -m pip install -e '.[dev]'`
2. Add a test next to the behaviour you change (`tests/`); matching rules need a test for the case they fix *and* one showing they do not over-match.
3. `python -m pytest` must pass.
4. Your own work only, no copied code; contributions are under the MIT license.

## Dependency pins

CI installs third-party packages with `constraints-ci.txt` and uses GitHub Actions pinned to commit SHAs. To refresh the pins, run `uv pip compile pyproject.toml --extra dev --universal --python-version 3.10 --no-emit-package invoice-pdf-extractor -o constraints-ci.txt`, run the tests, and open a pull request.
