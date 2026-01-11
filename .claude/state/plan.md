# Task Plan: Fix Duplicate and Out-of-Order Migrations

## Overview
Fix 5 identified migration issues across 4 Django apps:
1. **assignments** - duplicate 0012 and 0017
2. **notifications** - 0012b naming issue
3. **materials** - out-of-order 0004 and 0017
4. **reports** - verify no issues

## Task Group 1: Assignments App Migration Fixes (Sequential)

### Task t_assign_0012_rename: Fix duplicate 0012 migrations in assignments
**Objective**: Rename and fix dependencies for two 0012 versions

**Actions**:
1. Read both 0012 files to understand dependencies
2. Rename: `0012_assignment_history_versioning.py` → `0012a_assignment_history_versioning.py`
3. Rename: `0012_plagiarism_detection.py` → `0012b_plagiarism_detection.py`
4. Update 0012b to depend on 0012a
5. Verify file moves

**Files affected**:
- `/home/mego/Python Projects/THE_BOT_platform/backend/assignments/migrations/0012a_assignment_history_versioning.py` (rename)
- `/home/mego/Python Projects/THE_BOT_platform/backend/assignments/migrations/0012b_plagiarism_detection.py` (rename)

**Success Criteria**:
- Files renamed correctly
- 0012b depends on 0012a
- No other files reference old names yet

---

### Task t_assign_0017_rename: Fix duplicate 0017 migrations in assignments
**Objective**: Rename and fix dependencies for two 0017 versions

**Actions**:
1. Read both 0017 files to understand dependencies
2. Rename: `0017_late_submission_handling.py` → `0017a_late_submission_handling.py`
3. Rename: `0017_question_ordering.py` → `0017b_question_ordering.py`
4. Update 0017b to depend on 0017a
5. Verify file moves

**Files affected**:
- `/home/mego/Python Projects/THE_BOT_platform/backend/assignments/migrations/0017a_late_submission_handling.py` (rename)
- `/home/mego/Python Projects/THE_BOT_platform/backend/assignments/migrations/0017b_question_ordering.py` (rename)

**Success Criteria**:
- Files renamed correctly
- 0017b depends on 0017a
- No other files reference old names yet

---

### Task t_assign_update_deps: Update assignment migrations dependencies
**Objective**: Update all downstream dependencies in assignments app

**Actions**:
1. Update 0013_webhook_models.py: dependencies must include 0012b
2. Update 0018_merge_0017.py: dependencies must reference 0017a and 0017b
3. Update 0019_merge_0012.py: dependencies must reference 0012a and 0012b
4. Update 0020_submissionfeedback_and_more.py: update all dependency references
5. Update 0021_merge.py: update all dependency references
6. Verify: `python manage.py showmigrations assignments` shows proper order

**Files affected**:
- 0013_webhook_models.py
- 0018_merge_0017.py
- 0019_merge_0012.py
- 0020_submissionfeedback_and_more.py
- 0021_merge.py

**Success Criteria**:
- All files updated with correct dependencies
- No duplicate dependency names
- showmigrations shows sequential order

---

## Task Group 2: Notifications App Migration Fixes

### Task t_notif_0012b_rename: Fix 0012b naming in notifications
**Objective**: Rename 0012b → 0013 and renumber all subsequent migrations

**Actions**:
1. Rename: `0012b_add_device_token_models.py` → `0013_add_device_token_models.py`
2. Rename: `0013_add_push_delivery_log.py` → `0014_add_push_delivery_log.py`
3. Rename: `0014_notificationclick.py` → `0015_notificationclick.py`
4. Rename: `0015_merge.py` → `0016_merge.py`
5. Rename: `0016_remove_notification_notif_user_read_time_idx_and_more.py` → `0017_remove_notification_notif_user_read_time_idx_and_more.py`
6. Rename: `0017_add_notification_scope.py` → `0018_add_notification_scope.py`
7. Rename: `0018_alter_devicetoken_token_and_more.py` → `0019_alter_devicetoken_token_and_more.py`
8. Rename: `0019_alter_broadcast_error_log.py` → `0020_alter_broadcast_error_log.py`
9. Update all dependencies in renamed files

**Files affected**:
- All 8 files from 0013 → 0020

**Success Criteria**:
- All files renamed correctly
- All dependencies updated to reference new names
- showmigrations shows sequential order

---

## Task Group 3: Materials App Migration Fixes

### Task t_mat_reorder: Fix out-of-order migrations in materials
**Objective**: Move 0017 to proper position and renumber

**Actions**:
1. Rename: `0004_auto_20251026_0956.py` → `0004a_auto_20251026_0956.py`
2. Rename: `0017_bulkassignmentauditlog_materialdownloadlog_and_more.py` → `0005_bulkassignmentauditlog_materialdownloadlog_and_more.py`
3. Update 0005 dependencies: should depend on 0004a
4. Update 0018_merge_0004_0017.py:
   - Rename to `0019_merge_0004_0017.py`
   - Update dependencies to reference 0004a and 0005

**Files affected**:
- 0004a_auto_20251026_0956.py (rename)
- 0005_bulkassignmentauditlog_materialdownloadlog_and_more.py (rename from 0017)
- 0019_merge_0004_0017.py (rename from 0018)

**Success Criteria**:
- Files renamed correctly
- Dependencies updated
- Migrations now in proper numeric order
- showmigrations shows 0004a → 0005 → ... → 0019

---

## Task Group 4: Reports App Verification

### Task t_reports_verify: Verify reports app migrations
**Objective**: Ensure reports app has no duplicate or out-of-order migrations

**Actions**:
1. List all migrations in reports
2. Check for naming issues
3. Check for dependency loops
4. Verify merge migrations
5. Run: `python manage.py showmigrations reports`

**Files affected**: None (verification only)

**Success Criteria**:
- No duplicate numbers
- No out-of-order migrations
- All dependencies correctly resolved
- showmigrations shows clean sequential list

---

## Final Verification

### Task t_verify_all: Full migration verification
**Objective**: Verify all applications have correct migrations

**Actions**:
1. Run `python manage.py showmigrations` for each app (assignments, notifications, materials, reports)
2. Run `python manage.py makemigrations --dry-run` - should show no conflicts
3. Create log file: `/tmp/phase5_renamed_migrations.txt` with:
   - List of all renamed files
   - All updated dependencies
   - showmigrations output for each app

**Success Criteria**:
- All apps show sequential migration order
- No conflicts detected
- Log file created with full trace

---

## Dependencies:
- All tasks are sequential - must complete in order
- Task Group 1 must complete before Task Group 2
- Task Group 2 must complete before Task Group 3
- Task Group 3 must complete before Task Group 4
- All groups must complete before final verification

## Notes:
- Do NOT run migrate command - only preparation
- Rename files using Bash mv command
- Update dependencies by editing migration files
- Create detailed log of all changes
- Preserve existing migration content - only rename and update dependencies

Duration: 60-90 minutes
