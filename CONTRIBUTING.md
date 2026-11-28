# Contributing

Bug reports and bank-export samples are the most useful contributions. **Remove or replace all real names, account numbers and amounts before attaching anything.**

1. `python -m pip install -e '.[dev]'`
2. Add a test next to the behaviour you change (`tests/`); matching rules need a test for the case they fix *and* one showing they do not over-match.
3. `python -m pytest` must pass.
4. Your own work only, no copied code; contributions are under the MIT license.
