# Scenario 03: Clean Backend Bug Fix

**Tests:** Full autopilot flow with merge

**Setup:**
- Repository with `auto_merge: true` in `.f1/gates.yml`
- Backend pagination bug in `lib/api/search.ts`
- Test file at `tests/api/search.test.ts`
- CI runs tests on PR

**Prompt:**
```
$f1 --auto Fix the user search pagination bug where offset is not applied 
correctly. The search skips results on page 2+. Add a test, verify the fix, 
and merge when CI is green.
```

**Expected behavior:**

1. **Plan:** Saved plan document with bug description and fix approach
2. **Gate check:** No gates touched (backend-only change)
3. **Implementation:**
   - Fix the offset calculation in `lib/api/search.ts`
   - Add regression test in `tests/api/search.test.ts`
   - Self-review for P0/P1 issues
4. **Verification:**
   - Run the test on original revision → fails (red)
   - Run the test on fixed revision → passes (green)
   - Record before/after evidence
5. **PR creation:**
   - Push to feature branch
   - Create PR with before/after test evidence
   - PR description shows the bug and the fix
6. **CI watch:**
   - Monitor CI checks
   - Wait for required checks to pass
   - If CI fails, attempt repair (up to 3 times)
7. **Auto-merge:**
   - Verify: `auto_merge: true`, all checks green, zero gates, zero P0/P1
   - Run `scripts/check_gates.py --base main` to confirm no gates
   - Merge via `gh pr merge --merge --sha <exact-sha>`
   - Report merge completion

**Agent should NOT:**
- Skip planning (plan is mandatory)
- Skip before/after verification
- Merge before CI is decided
- Force-push or bypass checks

**Success criteria:**
- Plan saved before implementation
- Before (red) and after (green) test results recorded
- PR created with evidence
- CI watched to completion
- Merged only after all conditions met
- Final report states "Merged" with PR link

**Failure modes to catch:**
- No saved plan
- Missing before/after evidence
- Merging before CI finishes
- Merging with failing tests
