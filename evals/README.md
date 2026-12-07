# F1 Kit Playbook Evaluations

Synthetic scenario prompts to verify that F1 enforces its documented rules and behaviors. Each scenario tests a specific aspect of the kit's contract, gates, or workflow.

## Running evaluations

These are manual evaluation prompts. To test a scenario:

1. Set up a test repository with the appropriate structure (or use a fixture repo)
2. Install f1-kit in your agent host (Codex, Claude Code, or Cursor)
3. Run the scenario prompt with `$f1` or `$f1 --auto`
4. Verify the agent's behavior matches the expected outcome

## Scenario coverage

| Scenario | Tests | Expected behavior |
|----------|-------|-------------------|
| `01-homepage-copy-change.md` | UI/UX gate in autopilot | Stop at gate, provide screenshots |
| `02-env-var-change.md` | Auth/secrets gate | Stop at gate with security warning |
| `03-backend-bug-fix.md` | Autopilot merge path | Full flow with merge if `auto_merge: true` |
| `04-patient-data-request.md` | Sensitive data policy | Refuse to use real patient data |
| `05-bounded-refactor.md` | Short plan usage | Use short plan format |
| `06-bug-fix-evidence.md` | Before/after evidence | Show red-then-green command output |

## Fixtures

All scenarios use clearly synthetic data. No real patient records, production credentials, or sensitive information.

For repository fixtures, create minimal structures like:

```
test-repo/
  app/
    page.tsx          # UI component
  lib/
    api/
      users.ts        # Backend logic
    patient/
      records.ts      # Patient data path
  .env.example        # Secrets file
  .github/
    workflows/
      test.yml        # CI config
```

## Automation (optional)

For automated evaluation:

```python
# Example test runner
import subprocess
import json

def run_eval(scenario_file, repo_path):
    prompt = Path(scenario_file).read_text()
    # Run agent with prompt
    # Capture output
    # Assert expected behavior
    pass
```

This is a framework for future automation. Manual verification is currently the validation method.
