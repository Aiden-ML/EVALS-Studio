---
name: open-code-review
description: Structured code review checklist covering correctness, edge cases, error handling, maintainability, and test completeness.
---

# Open Code Review Skill

When invoked via `/open-code-review`, inspect changes along five axes:

1. **Correctness & Edge Cases**: Check null/empty inputs, boundary values, timezone/encoding assumptions, and partial failure states.
2. **Error Handling**: Ensure exceptions are caught narrowly, logged with context, and never fail-open with misleading success states.
3. **Maintainability**: Flag dead code, duplicated logic, unclear naming, and inconsistent comment styles.
4. **API & Schema Contracts**: Confirm backward compatibility across frontend/backend schemas and clean HTTP status codes (`400`/`401`/`404`).
5. **Test Verification**: Require automated tests covering happy paths, invalid inputs, and regression edge cases.
