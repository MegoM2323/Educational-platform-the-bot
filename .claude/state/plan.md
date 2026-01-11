# Task Plan: Add Protected Field Validation in Serializers

## Task Group 1 (Single Task - Independent)

### Task t_protected_field_validation: Add protected field validation to profile update serializers

**Objective**: Implement protected field validation in StudentProfileUpdateSerializer, TeacherProfileUpdateSerializer, TutorProfileUpdateSerializer, and ParentProfileUpdateSerializer to prevent non-admin users from modifying critical fields.

**Protected fields (cannot be changed by non-admin)**:
- role
- email
- is_active
- is_staff
- is_superuser
- username
- created_at
- updated_at

**Files to modify**:
1. `/home/mego/Python Projects/THE_BOT_platform/backend/accounts/serializers.py` - Profile update serializers

**Implementation Pattern**:

For each ProfileUpdateSerializer (Student, Teacher, Tutor, Parent):
```python
class StudentProfileUpdateSerializer(serializers.ModelSerializer):
    # ... existing code ...

    def validate(self, data):
        """Protect fields that only ADMIN can modify"""
        user = self.context['request'].user

        # Define protected User fields
        protected_user_fields = ['role', 'email', 'is_active', 'is_staff', 'is_superuser', 'username', 'created_at', 'updated_at']

        # Check if attempting to modify protected fields
        for field in protected_user_fields:
            if field in self.initial_data:
                if not user.is_superuser:
                    raise serializers.ValidationError({
                        field: f"Это поле защищено и может быть изменено только администратором."
                    })

        return data
```

**Changes required**:

1. **StudentProfileUpdateSerializer** (line ~776):
   - Add validate() method that checks for protected fields
   - Raise ValidationError for non-admin users
   - Allow admins to modify any field

2. **TeacherProfileUpdateSerializer** (line ~834):
   - Add validate() method with same protection logic
   - Profile fields (experience_years, bio) remain editable by owner

3. **TutorProfileUpdateSerializer** (line ~865):
   - Add validate() method with same protection logic
   - Profile fields (specialization, experience_years, bio) remain editable by owner

4. **ParentProfileUpdateSerializer** (line ~961):
   - Add validate() method with same protection logic
   - Currently has no fields, but add protection for future

**Testing**:
- Run: `pytest backend/accounts/tests/test_roles_protected_fields.py -xvs --tb=short`
- Expected: All 45 tests pass
- Verify: Protected fields cannot be modified by non-admin users

**Success Criteria**:
- All 45 tests in test_roles_protected_fields.py pass
- Non-admin users cannot modify protected fields
- Admin/superuser CAN modify protected fields
- ValidationError returned with Russian error message
- Code formatted with black
- No mypy errors

**Duration**: 15-20 minutes

---

## Dependencies:
- None (independent task)
- No model changes needed
- No view changes needed
- Pure serializer-level validation

## Notes:
- Tests are at model level (User.save() level) but specification asks for serializer validation
- This task implements serializer-level validation
- Model-level protection for is_staff/is_superuser already exists in User.save()
- Serializer validation adds API-level protection
- is_superuser and is_staff synced with role in User.save(), so main concern is role/email/username/is_active
