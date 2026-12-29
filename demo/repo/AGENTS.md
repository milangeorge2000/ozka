# shopkit

Small shop backend. Standard library only; do not add dependencies.

- Run tests with `python -m pytest -q`.
- Money is always integer cents. Never use floats for money.
- Errors raised for bad input are `ShopError`.
- Every bug fix needs a regression test in `tests/`.
