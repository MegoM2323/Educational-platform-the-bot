# Task Plan: Fix Duplicate Username Errors in Test Fixtures

## Task Group 1 (Single Independent Task)

### Task t_fix_duplicate_usernames: Fix duplicate username errors in factories and conftest

**Objective**: Replace simple `factory.Sequence` with UUID-based unique generation to prevent IntegrityError on repeated test runs

**Files to modify**:
1. `/home/mego/Python Projects/THE_BOT_platform/backend/accounts/factories.py`
2. `/home/mego/Python Projects/THE_BOT_platform/backend/accounts/tests/conftest.py`

**Changes required in factories.py**:

1. Add UUID import at top:
   - `import uuid`

2. Replace all `factory.Sequence` calls with UUID-based approach:
   - Current: `username = factory.Sequence(lambda n: f"user{n}")`
   - New: `username = factory.LazyFunction(lambda: f"user_{uuid.uuid4().hex[:12]}")`
   - Similar for email fields

3. Apply to all factory classes:
   - UserFactory
   - StudentFactory
   - TeacherFactory
   - TutorFactory
   - ParentFactory
   - AdminFactory

4. Email pattern:
   - From: `email = factory.Sequence(lambda n: f"student{n}@example.com")`
   - To: `email = factory.LazyFunction(lambda: f"student_{uuid.uuid4().hex[:12]}@example.com")`

**Changes required in conftest.py**:
- Verify fixtures use factories correctly (they already do)
- No changes needed if factories are fixed

**Implementation pattern for each factory**:
```python
class StudentFactory(DjangoModelFactory):
    class Meta:
        model = _get_user_model()

    username = factory.LazyFunction(lambda: f"student_{uuid.uuid4().hex[:12]}")
    email = factory.LazyFunction(lambda: f"student_{uuid.uuid4().hex[:12]}@example.com")
    # rest remains same
```

**Testing**:
- Run: `pytest backend/accounts/tests/test_roles_tutor_create_student.py -xvs --tb=short`
- Expected: All tests pass without IntegrityError
- Verify: Run test 3 times in sequence to confirm no username collisions

**Success Criteria**:
- IntegrityError on duplicate username GONE
- All tests in test_roles_tutor_create_student.py pass
- No usernames collide on repeated test runs
- All 6 factory classes updated (User, Student, Teacher, Tutor, Parent, Admin)
- Email also uses UUID-based generation
- Code formatted with black

**Duration**: 10-15 minutes

---

## Dependencies:
- None (no dependencies between tasks)
- No changes to models or other modules needed
- Pure fixture cleanup

## Notes:
- UUID hex[:12] gives 12 hex chars = 48 bits of entropy, sufficient for test data
- LazyFunction ensures each instance gets unique UUID (not computed once per session)
- conftest.py already uses factories correctly, just needs working factories
