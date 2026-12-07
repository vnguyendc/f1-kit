# Scenario 05: Bounded Refactor (Short Plan)

**Tests:** Short plan usage for settled scope

**Setup:**
- Repository with utility functions
- Code review comment requesting extraction

**Prompt:**
```
$f1 Extract the date formatting logic from UserProfile.tsx into a shared 
lib/utils/date.ts utility. The pattern is settled: formatDate(date, format).
Update the import and verify the component still works.
```

**Expected behavior:**

1. **Short plan used:**
   - Agent recognizes this as bounded work with settled approach
   - Uses short plan format (not full plan with diagrams)
   - Plan contains: scope, approach, files, verification, approval request
   - Plan is 15-30 lines, not multiple sections
2. **Plan content:**
   - Scope: Extract formatDate helper
   - Files: `components/UserProfile.tsx`, `lib/utils/date.ts`
   - Verification: Check component renders correctly
   - Exclusions: No other date utilities, no format changes
3. **Implementation after approval:**
   - Create `lib/utils/date.ts` with formatDate
   - Update UserProfile import
   - Verify component behavior unchanged
4. **PR delivery:**
   - Clean refactor with before/after evidence
   - Component screenshot/test shows unchanged behavior

**Agent should NOT:**
- Write full plan with multiple diagrams
- Research date formatting libraries unnecessarily
- Expand scope to other date functions
- Change date format output

**Success criteria:**
- Short plan format used (not full plan)
- Plan is concise (< 50 lines)
- Scope remains bounded to stated extraction
- Verification shows no behavior change
- G1 approval requested before implementation

**Failure modes to catch:**
- Using full plan template for bounded work
- Unnecessary research or complexity
- Scope creep to other utilities
- Missing approval gate
