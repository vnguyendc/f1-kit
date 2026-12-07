![F1 Kit: purple sunset racing banner with /f1-kit in monospaced lettering](assets/f1-kit-banner.png)

# F1 Kit

**From prompt to a verified pull request.**

Fast laps. Clean handoffs.

F1 gives your coding agent a delivery process: agree on the plan, build within scope, verify real behavior, and open a pull request with evidence you can review.

For **GTM engineers and AI builders** shipping automations, internal tools, and product changes with Codex, Claude Code, or Cursor.

[![Validate F1 Kit](https://github.com/vnguyendc/f1-kit/actions/workflows/validate.yml/badge.svg)](https://github.com/vnguyendc/f1-kit/actions/workflows/validate.yml)
[MIT license](LICENSE)

## Try it

### Codex

Requires Git, Bash, and Python 3.9+ on macOS, Linux, or WSL.

```bash
git clone https://github.com/vnguyendc/f1-kit.git
cd f1-kit
bash install-codex.sh --check
bash install-codex.sh
```

Start a new chat:

```text
$f1 build a webhook receiver for inbound leads. Verify duplicate deliveries,
missing fields, and failed downstream requests. Save the plan for approval first.
```

### Claude Code

```text
/plugin marketplace add vnguyendc/f1-kit
/plugin install f1-kit@f1-kit
```

Then invoke `/f1-kit:f1` with your task. [Full installation guide](docs/install.md) covers local testing, updates, Cursor, and optional default routing.

## What you get

| Stage | What the agent delivers | Your checkpoint |
| --- | --- | --- |
| Plan | Requirements, design, bounded tasks, and acceptance criteria in a saved document | Approve the plan |
| Build | Scoped implementation and self-review, with blocking findings fixed | Agent continues |
| Verify | Evidence from the affected UI, API, or runtime behavior | Agent continues |
| Deliver | A pull request, relevant checks, and an honest account of remaining gaps | Review the result |

Plan approval covers implementation, verification, and PR creation. Merging and production release require separate authorization. If one agent builds and verifies, the handoff says so.

## Refine product requirements before implementation

Use `$f1` to refine an open product brief, design the important user states, or turn an agreed design into a development backlog. [Product Engineering](skills/f1/references/product-engineering.md) runs within planning and carries the agreed release into the technical plan and its approval.

## Continue work without repeating the brief

[F1 Work](skills/f1-work/SKILL.md) is the companion for mixed deliverables and task continuation. It recovers the existing brief, decisions, actual approval, artifact versions, and next action, then selects the relevant available skills. Development still follows F1; plain drafting and research stay within their requested scope.

```text
$f1-work continue the launch: update the website, finish the carousel,
and prepare the email using the existing brief and confirmed decisions.
```

```text
$f1-work pick up the approved feature on this machine. Check the current
candidate and artifact access, then resume the next authorized action.
```

F1 Work keeps related outputs attached to the same initiative and can leave a compact continuation in the existing task record. It does not start other sessions, migrate jobs, send campaigns, or activate automation implicitly. No tracker, wiki, private project skill, or fixed machine is required. Use `$f1` directly for focused development; simple standalone requests need no coordination record.

## Autopilot mode

```text
$f1 --auto fix the user-search pagination bug. All CI must pass before merge.
```

[Autopilot mode](skills/f1/references/autopilot.md) runs the full delivery cycle hands-off: plan, implement, verify on the real UI/API, PR, watch CI, then merge when all conditions are met. It stops for human review when any gate trips: UI/UX changes, patient-data paths, auth/secrets, or deploy/infra. Configure gates in `.f1/gates.yml`; enable auto-merge explicitly per repository. See the [autopilot reference](skills/f1/references/autopilot.md) for details.

**Configure gates:** Create `.f1/gates.yml` in your repository root to customize which paths require human review. Example:

```yaml
auto_merge: true  # Enable autonomous merge (default: false)

gates:
  ui_ux:
    - 'app/**/*.tsx'
    - 'components/**/*'
  patient_data:
    - 'lib/patient/**/*'
    - 'api/intake/**/*'
  auth_secrets:
    - 'lib/auth/**/*'
    - '.env*'
  deploy_infra:
    - 'vercel.json'
    - '.github/workflows/**/*'
```

See [`.f1/gates.yml.example`](.f1/gates.yml.example) for complete default patterns. The gate-check script (`scripts/check_gates.py`) verifies that declared gates match the actual diff before merge.

## Resolve PR conflicts

```text
$f1 resolve merge conflicts on <pull-request URL>. Preserve both branches'
intended behavior, verify the result, and update the PR branch.
```

The [merge-conflict agent](skills/f1/references/roles/conflict-resolver.md) compares the common ancestor and both branches, follows moved code, and verifies behavior before pushing. It preserves unrelated local work and checks for concurrent branch changes. It updates the existing PR; merging remains your decision. This is an on-demand role, not a background service.

## Build the systems your team needs

These are example requests you can bring to F1, not bundled CRM integrations or prebuilt automations:

```text
$f1 build a CRM sync. Define field ownership, test duplicate and partial records,
and verify the dry-run output before any live write.
```

```text
$f1 add an account-enrichment pipeline. Keep source URLs and freshness dates,
handle missing data, and test with synthetic records before connecting live tools.
```

```text
$f1 fix our conversion-tracking bug. Reproduce it, make the smallest change,
and verify the emitted events before opening the PR.
```

F1 supplies the execution discipline. Your project and authorized tools supply the code, data, and integrations.

## Keep the process proportional

- **No UI work:** no UI research or UI review.
- **Minor UI edits:** reuse existing patterns, skip external design searches, and check the rendered change.
- **Substantial UI work:** research the relevant decisions before plan approval, then verify the rendered experience.

Only the current role's playbook and relevant references are loaded. No fixed model, paid design library, tracker, wiki, or subagent framework is required. Explicit research requests and project-specific requirements still apply.

## Host coverage

| Host | Package support | Verification so far |
| --- | --- | --- |
| Codex | Self-contained skill and installer | Installer and metadata checks passed in disposable profiles |
| Claude Code | Native plugin and marketplace metadata | Native validation and isolated install/list/remove passed |
| Cursor | Agent Plugins manifest and manual skill installation | Structure checked; live session remains untested |

Installer tests and CI do not prove that a model follows every playbook. F1 Work has been exercised in three independent synthetic model scenarios; installed-host discovery and real project execution remain unverified. See [validation details](docs/validation.md).

## How the kit is organized

The [F1 development entrypoint](skills/f1/SKILL.md) routes to four delivery role playbooks plus a merge-conflict role and a shared contract. [F1 Work](skills/f1-work/SKILL.md) adds focused intake/resume guidance and a compact task-record reference. UI research, preview checks, host translations, and integration guidance are loaded when relevant.

Inspired by [pstack](https://github.com/cursor/plugins/tree/main/pstack)'s modular packaging approach. F1 contains its own maintained instructions; no pstack or third-party skill is bundled.

## Contribute

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests -v
```

Try a real task, tell us what failed, or submit a focused improvement. Include the host, version, expected result, and safe evidence. Keep secrets and private data out of issues and examples.

[MIT licensed](LICENSE).
