# Autopilot Mode

Autopilot mode (`$f1 --auto` or equivalent invocation) runs the full delivery cycle without human gates: plan (saved), implement, self-review, adversarial verification on the real UI/API/CLI, PR creation, then watch and repair CI until decided, and finally merge if all conditions are met. It stops and returns control to the human when any gate trips.

Inspired by compound-engineering's `/lfg` autonomous execution pattern. Use only when explicitly requested by the user via `--auto` flag or equivalent.

## Flow

1. **Plan** → save planning document (required)
2. **Implement** → build within approved scope
3. **Self-review** → fix P0/P1 findings
4. **Verify** → behavioral checks on actual UI/API/CLI (not just unit tests)
5. **PR** → create pull request with evidence
6. **CI watch** → monitor checks, repair failures within bounded attempts
7. **Merge** → auto-merge only when all conditions met

## Gates: when autopilot stops

Autopilot stops and hands control to the human when ANY of these gates trip:

### UI/UX gate
Any user-visible change, including:
- Website pages, components, layouts
- Styles, CSS, design tokens
- Copy, text content, marketing language
- Images, icons, visual assets
- SEO metadata (titles, descriptions)

**At stop:** Provide the proposed change at plan time, and before/after screenshots at PR time.

### Patient-data paths gate
Code that reads, stores, transmits, or logs patient data:
- Forms and intake flows
- Patient records and PHI
- EHR integrations
- Practice management system connections

**At stop:** State which paths are affected and why they require human review.

### Auth and secrets gate
Authentication, authorization, and sensitive configuration:
- Login flows and session management
- User roles and permissions
- Access control middleware and guards
- API keys, tokens, signing secrets
- Webhook secrets
- Environment variable reads or settings
- `.env` files

**At stop:** State which auth/secrets components are touched.

### Deploy and infrastructure gate
Deployment and infrastructure configuration:
- `vercel.json`, `next.config.*`
- CI/CD workflows (`.github/workflows/`)
- Dockerfiles and container config
- Infrastructure as Code (Terraform, etc.)
- DNS settings
- CSP and security headers

**At stop:** State which deploy/infra components are modified.

## Gate detection

Gate detection must be **structural**, not vibes-based:

1. **Config file:** `.f1/gates.yml` in the repository root defines path globs per gate category. When absent, use documented default patterns (see `.f1/gates.yml.example`).

2. **Planner declaration:** The planner must declare which gates the plan touches in the planning document.

3. **Pre-merge check:** Before merge, run `scripts/check_gates.py` to verify the actual diff against the config globs. Compare declared gates with actual touched gates.

4. **Fail closed:** If declared and actual disagree, or if anything is uncertain, treat as gated and stop. Present the specific gate(s) and affected files.

## Merge conditions

Auto-merge is authorized ONLY when ALL of these hold:

1. Repository config explicitly sets `auto_merge: true` in `.f1/gates.yml` (default is false)
2. All required CI checks are green on the exact head SHA
3. Zero gates tripped (no UI/UX, patient-data, auth-secrets, or deploy-infra changes)
4. Zero open P0/P1 findings
5. The gate-check script passes (declared vs actual gates match, or no gates touched)

## Merge execution

Before merging, run the mechanical check:

```bash
python3 scripts/check_gates.py --merge-check --base main
```

This command exits 0 ONLY if:
- Config sets `auto_merge: true`
- No gates are touched
- Declared gates match actual (if --declared was used)

Any non-zero exit means stop - do not merge.

When the check passes, merge via platform API:

```bash
gh pr merge --merge --match-head-commit <exact-sha>
```

Never:
- Direct push to main
- Force-push
- Delete data
- Touch production environment or deploy settings
- Merge without citing --merge-check output

Stop and report when:
- Plan blocked or scope expanded beyond safe fix
- No safe fix exists for the reported issue
- CI still red after bounded repair attempts (3 attempts max)
- Any step requires evidence-less speculation
- Any merge condition not met

## Bounded CI repair

When CI fails:
1. Inspect the failure logs
2. Identify root cause
3. Fix within approved scope
4. Commit, push, re-verify
5. Repeat up to 3 times total
6. If still failing after 3 attempts, stop and report

Do not retry indefinitely. Each repair must be a genuine fix with evidence.

## Residual findings

Record any unresolved findings in the PR body before merge:
- P2/P3 issues for future work
- Verification gaps or limitations
- Known edge cases
- Deferred improvements

Present a clear handoff even when merging autonomously.

## Stop conditions

Always stop (do not merge) and return control when:
- Any gate tripped
- Plan becomes blocked or requires material scope change
- Diagnosis found no safe fix
- Fix would be divergent or too risky
- CI repair attempts exhausted
- Any merge condition unmet
- Required access unavailable
- Evidence-less step encountered

State which gate or condition stopped the run, and why.

## Configuration

Create `.f1/gates.yml` in the repository root:

```yaml
# Enable auto-merge (default: false)
auto_merge: true

# Define gate patterns
gates:
  ui_ux:
    - 'app/**/*.tsx'
    - 'components/**/*'
    # ... patterns
  
  patient_data:
    - 'lib/patient/**/*'
    - 'api/intake/**/*'
    # ... patterns
  
  auth_secrets:
    - 'lib/auth/**/*'
    - '.env*'
    # ... patterns
  
  deploy_infra:
    - 'vercel.json'
    - '.github/workflows/**/*'
    # ... patterns
```

See `.f1/gates.yml.example` for complete default patterns.

## Usage

```bash
$f1 --auto fix the user-search pagination bug. All CI must pass before merge.
```

The agent:
1. Plans the fix (saved document required)
2. Checks which gates the plan touches
3. If gates touched: stops and shows the plan for approval
4. If no gates: implements, verifies, opens PR, watches CI, merges when green
5. Reports final state (merged, stopped at gate, CI failed, etc.)

Autopilot mode does not bypass the planning requirement. The saved plan is mandatory. Human approval is implicit for non-gated changes when `--auto` is requested; gated changes stop for explicit approval.
