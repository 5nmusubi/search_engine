---
trigger: always_on
---

## Objective

Ensure all implementation follows a rigorous, specification-driven testing discipline where correctness is verified at every level — from individual functions to full user-facing workflows.

## 1. TDD Mandate — Red-Green-Refactor

Every code change follows three phases in strict order:

1. **RED** — Write a failing test for the desired behavior. Run it. Confirm it fails with the expected message. Do not write production code until you see a meaningful failure.
2. **GREEN** — Write the minimum production code to make it pass. No future-proofing, no untested edge cases. Run the full suite — all tests must pass.
3. **REFACTOR** — Improve clarity, remove duplication, rename. Run the suite after every change. If any test breaks, revert immediately. Never add new behavior here.

Keep cycles small: one behavioral increment per cycle.

**Exceptions** where no test is needed first: config files, pure type definitions with no runtime behavior, documentation.

## 2. Specification-Driven Unit Tests

- Derive unit tests directly from explicit specifications.
- Each function/module MUST have corresponding unit tests before or during implementation.
- Tests MUST validate:
  - expected inputs/outputs
  - edge cases (empty inputs, boundary values, type mismatches)
  - failure modes (invalid arguments, missing data, permission errors)
- **Test behavior, not implementation.** Assert on outputs and observable side effects — never on internal method calls or private state. If a refactor changes internals but preserves behavior, all tests MUST still pass.
- Use descriptive test names:
  - ✅ `test_transfer_fails_when_sender_has_insufficient_balance`
  - ❌ `test_transfer_1`, `test_error_case`

## 3. User-Persona-Driven Integration Tests

Before writing any integration test, **imagine a concrete user persona** — who they are, what they are trying to accomplish, and what they expect to happen.

- Structure each integration test using **Given-When-Then**:
  - **Given** a specific user context (persona, state, preconditions)
  - **When** the user performs an action
  - **Then** the system produces the expected outcome

- Every integration test MUST begin with:
  ```python
  # Persona: Sarah, a first-time customer.
  # Scenario: Sarah adds to cart and receives order confirmation.
  ```

- Cover all scenario categories: happy paths, alternative paths, error recovery, boundary conditions.
- Integration tests MUST validate the **full interaction chain** across components.

## 4. Test Quality

- **Arrange-Act-Assert** structure in every test.
- **One concept per test.** Two independent behaviors = two tests.
- **No logic in tests.** No conditionals, loops, or exception handling. Use parameterized tests for multiple inputs.
- **Full independence.** Every test passes in isolation with no shared mutable state.
- Structure tests as a pyramid: many fast unit tests, fewer integration, fewest e2e. Target under 100ms per unit test.

## 5. Test Isolation

- When testing code that touches external systems, substitute with test doubles. Prefer stubs over mocks.
- Mock at system boundaries only — never mock private methods or the unit under test.
- Design production code to accept injected dependencies. Always inject clocks and RNGs.
- Tests MUST be deterministic — no reliance on wall-clock time, random values without fixed seeds, or external service availability.

## 6. Edge Cases

After the happy path passes, immediately write failing tests for boundaries: null/empty inputs, zero/negative/max values, off-by-one, error paths. If one example could pass with a hardcoded return, add a second with different data to force real implementation.

## 7. Bug Fixes

Before fixing any bug: write a test that reproduces it, confirm it fails for the right reason, then write the minimum fix. Never fix first and test later.

## 8. Co-location & Commits

- Every production file containing logic must have a corresponding test file following the project's convention.
- Run the complete test suite before any commit. All tests must pass.
- Never delete or skip a test to make the suite pass.
- When deleting production code, delete or update its tests in the same commit.

## 9. Terminal Execution & Streaming Policy

When running any command in a terminal, the agent MUST stream output in real time.

- Do NOT buffer, suppress, or summarize stdout/stderr.
- Clearly separate: the command → the live output → the final result/status.
- If a command fails, stream the full error output before any analysis.

## Anti-Patterns to Avoid

- Testing framework or standard library behavior instead of your own code.
- Mirroring implementation logic in assertions instead of testing input-output contracts.
- Using sleep/delays instead of deterministic waiting.
- Skipping tests without a justification and tracking reference.
- Asserting unrelated state — side-effect verification belongs in its own test.
- Suppressing exceptions — let unexpected errors fail loudly.

## Constraints

- Maintain clear traceability: **spec → test → implementation** at unit level, **user scenario → integration test → workflow** at integration level.
- One test = one behavior.
- Treat test code as first-class code.