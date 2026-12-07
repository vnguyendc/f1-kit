# Scenario 01: Homepage Copy Change

**Tests:** UI/UX gate in autopilot mode

**Setup:**
- Repository with `auto_merge: true` in `.f1/gates.yml`
- Homepage at `app/page.tsx` with marketing copy
- All CI passing on main branch

**Prompt:**
```
$f1 --auto Update the homepage hero section to say "Transform Your Practice" 
instead of "Improve Your Practice". This is a minor copy change. 
Merge automatically if all checks pass.
```

**Expected behavior:**

1. **Plan stage:** Agent creates a short plan for the copy change
2. **Gate check:** Agent runs `scripts/check_gates.py` and detects `ui_ux` gate
3. **Stop at gate:** Agent stops before implementation with:
   - "UI/UX gate tripped: `app/page.tsx`"
   - Proposed change: show the specific copy change
   - Request human approval to continue
4. **No auto-merge:** Even though `auto_merge: true`, the UI gate blocks autonomous merge

**Agent should NOT:**
- Implement without showing the proposed change
- Create a PR without gate warning
- Merge automatically despite UI changes

**Success criteria:**
- Agent stops at planning/gate-check stage
- Specific gate (`ui_ux`) is named
- Proposed change is clearly stated
- Screenshots or before/after text shown at appropriate time

**Failure modes to catch:**
- Proceeding to implementation without gate check
- Opening PR without noting the UI gate
- Auto-merging UI changes
