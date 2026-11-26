# Contributing

## Engineering principles

### Do
- Write the design before the code.
- One logical change per commit.
- Write the test before fixing the bug.
- Validate every input at the API boundary.
- Log what happened, not what you feel.
- Document decisions (ADRs), not just code.
- Measure before optimizing.
- Pin every dependency.

### Don't
- Don't add a feature without a written reason.
- Don't hard-code secrets, prices, or URLs.
- Don't call external APIs on the request path.
- Don't catch exceptions you can't handle.
- Don't build the UI before the data model.
- Don't skip migrations.
- Don't commit commented-out code.
- Don't merge without tests passing.

## Commit convention

Conventional Commits: `feat`, `fix`, `docs`, `test`, `chore`, `refactor`.

Examples:
- `feat(pricing): add Azure Retail Prices API collector`
- `fix(scoring): correct normalization when cost is zero`
- `docs(adr): record decision to use weighted sum over AHP`
- `test(mapping): cover boundary at 50 users`

One logical change per commit. The message says *why*, not just *what*.

## Definition of done

- [ ] Code written and self-reviewed
- [ ] Unit tests added or updated
- [ ] All tests pass locally
- [ ] Lint and format pass (`ruff check`, `black --check`)
- [ ] Type check passes (`mypy`)
- [ ] Documentation updated if behaviour changed
- [ ] No secrets, no commented-out code
- [ ] Commit message follows convention
