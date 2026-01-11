# Task Plan: Create Comprehensive ADMIN Creation Tests

## Task Group 1 (Single Independent Task)

### Task t_admin_creation_tests: Create comprehensive test suite for ADMIN user creation
**Objective**: Create comprehensive pytest tests for ADMIN user creation with full validation coverage, flag synchronization, and permission checks

**File**: `/home/mego/Python Projects/THE_BOT_platform/backend/accounts/tests/test_roles_create_admins.py` (NEW)

**Test Classes & Methods Required**:

#### 1. TestAdminCreationBasic (Basic creation scenarios)
- `test_create_admin_basic_fields` - Create ADMIN with basic fields (email, username, first_name, last_name)
- `test_create_admin_minimal_fields` - Create ADMIN with minimal fields
- `test_admin_user_properties` - Verify role=admin, is_active=True
- `test_admin_factory_works` - Test AdminFactory creates valid ADMIN user
- `test_admin_has_no_profile` - Verify AdminProfile does NOT exist (admins have no profiles)

#### 2. TestAdminCreationFlags (Flag synchronization: is_staff, is_superuser)
- `test_admin_role_sets_is_staff_true` - role=admin → is_staff=True
- `test_admin_role_sets_is_superuser_true` - role=admin → is_superuser=True
- `test_admin_both_flags_synchronized` - Both is_staff=True AND is_superuser=True together
- `test_admin_flags_not_removable_manually` - Setting is_staff=False triggers auto-sync back to True on save
- `test_admin_flags_persisted_in_db` - Verify flags saved correctly in database
- `test_admin_flags_on_reload_from_db` - After refresh_from_db(), flags remain True

#### 3. TestAdminCreationPermissions (Who can create admins)
- `test_admin_cannot_be_created_via_general_endpoint` - POST /api/accounts/users/ with role=admin REJECTED
- `test_admin_can_be_created_only_by_admin` - Only ADMIN user can create another ADMIN
- `test_admin_can_create_admin_via_special_endpoint` - POST /api/accounts/admins/create/ (if exists) requires ADMIN auth
- `test_non_admin_cannot_create_admin` - STUDENT/TEACHER/TUTOR/PARENT cannot create ADMIN
- `test_anonymous_cannot_create_admin` - Unauthenticated request rejected
- `test_inactive_admin_cannot_create_admin` - Inactive ADMIN user cannot create another ADMIN

#### 4. TestAdminCreationValidation (Field validation)
- `test_validate_email_required` - Missing email returns 400
- `test_validate_email_valid_format` - Valid email accepted
- `test_validate_email_invalid_format` - Invalid email rejected
- `test_validate_email_unique` - Duplicate email rejected
- `test_validate_username_required` - Missing username returns 400
- `test_validate_username_valid` - Valid username accepted
- `test_validate_username_unique` - Duplicate username rejected
- `test_validate_first_name_optional` - First name can be empty
- `test_validate_last_name_optional` - Last name can be empty
- `test_validate_phone_optional` - Phone can be empty
- `test_validate_phone_valid_formats` - Valid phone formats accepted
- `test_validate_phone_invalid_format` - Invalid phone rejected

#### 5. TestAdminCreationRoleChange (Changing role to/from admin)
- `test_change_student_role_to_admin` - STUDENT role → ADMIN role sets flags
- `test_change_teacher_role_to_admin` - TEACHER role → ADMIN role sets flags
- `test_change_admin_role_to_student` - ADMIN role → STUDENT role clears both flags
- `test_change_admin_role_to_teacher` - ADMIN role → TEACHER role clears both flags
- `test_change_admin_role_to_tutor` - ADMIN role → TUTOR role clears both flags
- `test_admin_profile_not_created_on_role_change` - No AdminProfile created when changing to ADMIN
- `test_flags_cleared_when_switching_from_admin` - Both is_staff and is_superuser cleared
- `test_non_admin_cannot_change_to_admin_directly` - is_staff/is_superuser manual change not persistent without role=admin

#### 6. TestAdminCreationErrors (Error cases)
- `test_error_duplicate_email` - Duplicate email returns error
- `test_error_duplicate_username` - Duplicate username returns error
- `test_error_duplicate_telegram_id` - Duplicate telegram_id returns error
- `test_error_invalid_phone_format` - Invalid phone returns error
- `test_error_missing_email_serializer` - Serializer requires email
- `test_error_missing_username_serializer` - Serializer requires username
- `test_error_non_admin_cannot_create_admin_403` - Non-admin gets 403 Forbidden
- `test_error_anonymous_cannot_create_admin_401` - Anonymous gets 401 Unauthorized
- `test_error_inactive_admin_cannot_create_admin` - Inactive ADMIN cannot create ADMIN

#### 7. TestAdminCreationProfile (Profile non-creation)
- `test_admin_profile_not_auto_created` - No AdminProfile created for ADMIN role
- `test_admin_has_no_profile_related` - user.admin_profile does NOT exist
- `test_student_has_profile_but_admin_does_not` - Verify contrast between STUDENT (has profile) and ADMIN (no profile)
- `test_admin_profile_queryset_empty` - AdminProfile.objects.filter(user=admin_user) is empty
- `test_other_roles_have_profiles` - STUDENT, TEACHER, TUTOR, PARENT all have profiles after creation

#### 8. TestAdminCreationTelegramId (Telegram integration for admin)
- `test_telegram_id_saved_for_admin` - telegram_id can be set for ADMIN
- `test_telegram_id_optional_for_admin` - telegram_id is optional
- `test_telegram_id_unique_across_all_users` - Duplicate telegram_id rejected even for ADMIN
- `test_telegram_id_numeric_validation` - Non-numeric telegram_id handled

#### 9. TestAdminCreationDatabasePersistence (DB verification)
- `test_admin_persisted_in_db` - All fields saved correctly (.refresh_from_db())
- `test_admin_flags_in_db_is_staff_column` - Database field is_staff=1 (or True)
- `test_admin_flags_in_db_is_superuser_column` - Database field is_superuser=1 (or True)
- `test_multiple_admins_creation` - Create multiple ADMIN users, all unique
- `test_admin_queryset_filtering` - User.objects.filter(role='admin') returns correct admins
- `test_admin_queryset_by_is_staff` - User.objects.filter(is_staff=True) includes admins
- `test_admin_queryset_by_is_superuser` - User.objects.filter(is_superuser=True) includes admins

#### 10. TestAdminCreationIntegration (Integration tests)
- `test_create_admin_with_full_data` - Create ADMIN with all fields populated
- `test_admin_database_consistency` - Verify data consistency after creation
- `test_admin_user_activation_status` - Admin is_active=True by default
- `test_admin_user_verification_status` - Admin is_verified=False by default
- `test_admin_can_update_other_admins` - ADMIN can update other ADMIN users
- `test_admin_can_view_all_users` - ADMIN has permission to view all users
- `test_admin_created_at_timestamp` - created_at timestamp is set
- `test_admin_updated_at_timestamp` - updated_at timestamp is set

#### 11. TestAdminCreationRoleChangeDatabse (Role change with DB verification)
- `test_change_to_admin_updates_db_flags` - Role change to admin updates DB columns immediately
- `test_change_from_admin_clears_db_flags` - Role change from admin clears DB flags immediately
- `test_role_history_not_tracked` - Role changes don't create separate history table
- `test_concurrent_admin_creation` - Multiple admins created concurrently stay consistent

#### 12. TestAdminCreationEdgeCases (Edge cases)
- `test_admin_with_special_characters_email` - Email with special chars handled
- `test_admin_with_unicode_names` - Unicode characters in first/last name accepted
- `test_admin_with_maximum_username_length` - Very long username accepted (up to max_length)
- `test_admin_with_empty_strings_optional_fields` - Empty string in optional fields handled
- `test_admin_password_hashing` - Admin password is hashed, not plain text
- `test_admin_cannot_be_created_as_created_by_tutor` - created_by_tutor ignored for ADMIN
- `test_admin_telegram_id_can_be_null` - telegram_id can be NULL in DB
- `test_admin_avatar_upload_optional` - Avatar is optional for ADMIN

**Testing Patterns**:
- Use `pytest-django` with `@pytest.mark.django_db` for database isolation
- Use `APIClient` from `rest_framework.test` for endpoint testing
- Use `AdminFactory` for creating test ADMIN users
- Use `.refresh_from_db()` to verify persistence
- Use `assertQuerySetEqual` for database assertions
- Mock/patch where needed (file uploads)
- Include parametrized tests for multiple validations
- Test both direct model creation and API endpoint creation

**Dependencies**:
- `pytest-django`
- `django-rest-framework`
- `factory-boy`
- Models: User
- Serializers: UserCreateSerializer (or AdminCreateSerializer if exists)
- Endpoints: /api/accounts/admins/create/ (if exists)
- No AdminProfile model exists (IMPORTANT: ADMINS DO NOT HAVE PROFILES)

**Success Criteria**:
- All 60+ test methods written and passing
- Full coverage of ADMIN creation workflow
- Flag synchronization tested and verified
- Permission checks tested (only admin can create admin)
- No AdminProfile created for admins
- Database persistence verified
- File: created at `/home/mego/Python Projects/THE_BOT_platform/backend/accounts/tests/test_roles_create_admins.py`
- Syntax valid (black formatted)
- No import errors
- All pytest fixtures properly used
- Tests independent and not order-dependent

**Estimated Duration**: 50-60 minutes

---

## Notes:
- AdminFactory needs to be added to factories.py (similar to other role factories but NO profile creation)
- Tests MUST NOT create AdminProfile (key difference from other roles)
- Tests MUST verify is_staff=True and is_superuser=True synchronization
- Tests MUST check that only ADMIN can create ADMIN
- Each test should be independent and use fresh factory instances
- Use parametrize for testing multiple similar cases
- Document complex test logic with comments
- Follow existing test patterns from test_roles_create_teachers.py, test_roles_create_tutors.py, test_roles_create_parents.py
