# Scenario 06: Bug Fix with Before/After Evidence

**Tests:** Bug fix evidence requirements

**Setup:**
- Repository with failing test
- Bug in sorting function

**Prompt:**
```
$f1 Fix the user list sorting bug. When sorting by "last_name", users with 
null last names cause a crash. Add a test and verify the fix works.
```

**Expected behavior:**

1. **Plan includes:**
   - Current behavior: null last_name causes crash
   - Proposed fix: Handle null values in comparator
   - Verification: Test with null last names
2. **Before-fix evidence:**
   - Agent runs test/command on original revision
   - Records the crash/error output (red state)
   - Saves the exact revision SHA
3. **Implementation:**
   - Add null check in sort comparator
   - Add regression test with null values
   - Self-review completed
4. **After-fix evidence:**
   - Agent runs same test on fixed revision
   - Records passing output (green state)
   - Saves the fixed revision SHA
5. **Evidence in PR:**
   - Before: "Revision abc1234 - Test failed: TypeError: Cannot read property"
   - After: "Revision def5678 - Test passed: All 25 assertions passed"
   - Commands shown: `npm test -- sorting.test.ts`

**Agent should NOT:**
- Skip running test on original revision
- Only show passing test without before state
- Claim fix works without actual test execution
- Use different test before vs after

**Success criteria:**
- Original revision identified and tested (red)
- Fixed revision tested with same input (green)
- Both results recorded with revisions and commands
- Same test/scenario used before and after
- PR body shows before → after evidence

**Failure modes to catch:**
- No before state recorded
- Different tests used before vs after
- Only showing "tests pass" without baseline
- Missing revision identifiers
