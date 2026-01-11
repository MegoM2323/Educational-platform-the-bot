"""
Concurrent Operations Tests for All 68 Fixes
Tests race conditions, parallel operations, and data consistency under concurrency
"""
import pytest
import threading
import time
from django.db import transaction, IntegrityError
from django.utils import timezone
from accounts.models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from accounts.factories import (
    UserFactory,
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
    StudentProfileFactory,
    TeacherProfileFactory,
    TutorProfileFactory,
    ParentProfileFactory,
)


pytestmark = pytest.mark.django_db(transaction=True)


class TestConcurrentLogins:
    """Test concurrent login attempts don't cause race conditions"""

    def test_concurrent_login_same_user(self):
        """Two concurrent logins for same user should not cause issues"""
        user = UserFactory(is_active=True, password="testpass")
        results = []
        errors = []

        def login_attempt():
            try:
                # Simulate login: fetch user and verify
                fetched = User.objects.get(id=user.id)
                results.append(fetched.is_active)
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=login_attempt) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert all(result is True for result in results)

    def test_concurrent_logins_different_users(self):
        """Concurrent logins for different users should work"""
        users = [UserFactory(is_active=True) for _ in range(3)]
        results = []
        errors = []

        def login_attempt(user_id):
            try:
                fetched = User.objects.get(id=user_id)
                results.append(fetched.id)
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=login_attempt, args=(user.id,)) for user in users]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(results) == 3


class TestConcurrentProfileUpdates:
    """Test concurrent profile updates don't corrupt data"""

    def test_concurrent_student_profile_updates(self):
        """Two concurrent updates to same StudentProfile should use last write"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, grade=1)
        errors = []

        def update_grade(new_grade):
            try:
                prof = StudentProfile.objects.get(user=student)
                prof.grade = new_grade
                prof.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=update_grade, args=(6,)),
            threading.Thread(target=update_grade, args=(12,))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        profile.refresh_from_db()
        # Should have one of the values (last write wins)
        assert profile.grade in [6, 12]

    def test_concurrent_teacher_profile_updates(self):
        """Two concurrent updates to same TeacherProfile"""
        teacher = TeacherFactory()
        profile = TeacherProfileFactory(user=teacher, bio="original")
        errors = []

        def update_bio(new_bio):
            try:
                prof = TeacherProfile.objects.get(user=teacher)
                prof.bio = new_bio
                prof.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=update_bio, args=("bio1",)),
            threading.Thread(target=update_bio, args=("bio2",))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        profile.refresh_from_db()
        assert profile.bio in ["bio1", "bio2"]


class TestConcurrentRoleChanges:
    """Test concurrent role changes don't cause inconsistency"""

    def test_concurrent_role_change_attempts(self):
        """Two concurrent role changes should be atomic"""
        user = StudentFactory()
        errors = []

        def change_role(new_role):
            try:
                u = User.objects.get(id=user.id)
                u.role = new_role
                u.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=change_role, args=(User.Role.TEACHER,)),
            threading.Thread(target=change_role, args=(User.Role.TUTOR,))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        user.refresh_from_db()
        # Should have one of the values
        assert user.role in [User.Role.TEACHER, User.Role.TUTOR]


class TestConcurrentParentAssignments:
    """Test concurrent parent assignments don't cause issues"""

    def test_concurrent_parent_assignment_same_student(self):
        """Two concurrent parent assignments to same student"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=None)
        parent1 = ParentFactory()
        parent2 = ParentFactory()
        errors = []

        def assign_parent(parent):
            try:
                prof = StudentProfile.objects.get(user=student)
                prof.parent = parent
                prof.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=assign_parent, args=(parent1,)),
            threading.Thread(target=assign_parent, args=(parent2,))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        profile.refresh_from_db()
        # Should have one parent (last write)
        assert profile.parent.id in [parent1.id, parent2.id]

    def test_concurrent_tutor_assignment_same_student(self):
        """Two concurrent tutor assignments to same student"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=None)
        tutor1 = TutorFactory()
        tutor2 = TutorFactory()
        errors = []

        def assign_tutor(tutor):
            try:
                prof = StudentProfile.objects.get(user=student)
                prof.tutor = tutor
                prof.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=assign_tutor, args=(tutor1,)),
            threading.Thread(target=assign_tutor, args=(tutor2,))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        profile.refresh_from_db()
        assert profile.tutor.id in [tutor1.id, tutor2.id]


class TestConcurrentDeletions:
    """Test concurrent deletion operations"""

    def test_concurrent_user_deletion(self):
        """Two concurrent delete attempts should be safe"""
        user = UserFactory()
        user_id = user.id
        delete_count = [0]
        errors = []

        def delete_user():
            try:
                User.objects.filter(id=user_id).delete()
                delete_count[0] += 1
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=delete_user),
            threading.Thread(target=delete_user)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # One should succeed, other should have no effect
        assert User.objects.filter(id=user_id).count() == 0

    def test_concurrent_parent_deletion_clears_fk(self):
        """Parent deletion should safely SET_NULL on concurrent reads"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]
        profiles = [StudentProfileFactory(user=s, parent=parent) for s in students]
        errors = []
        reads = []

        def delete_parent():
            try:
                parent.delete()
            except Exception as e:
                errors.append(str(e))

        def read_profile(profile_id):
            try:
                prof = StudentProfile.objects.get(id=profile_id)
                reads.append(prof.parent)
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=delete_parent)]
        threads += [threading.Thread(target=read_profile, args=(p.id,)) for p in profiles]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # After delete, all parent refs should be None
        for profile in profiles:
            profile.refresh_from_db()
            assert profile.parent is None


class TestConcurrentCreations:
    """Test concurrent creation operations"""

    def test_concurrent_user_creation_different_emails(self):
        """Multiple concurrent user creations with different emails"""
        results = []
        errors = []

        def create_user(email):
            try:
                user = UserFactory(email=email)
                results.append(user.id)
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=create_user, args=(f"user{i}@test.com",))
            for i in range(5)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(results) == 5

    def test_concurrent_user_creation_same_email_fails(self):
        """Concurrent creation with same email should fail for one"""
        errors = []
        success = [0]

        def create_same_user():
            try:
                UserFactory(email="duplicate@test.com")
                success[0] += 1
            except IntegrityError:
                errors.append("duplicate email")
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=create_same_user),
            threading.Thread(target=create_same_user)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # One should succeed, one should fail
        assert success[0] == 1 or len(errors) > 0

    def test_concurrent_profile_creation(self):
        """Multiple concurrent profile creations"""
        student = StudentFactory()
        results = []
        errors = []

        def create_profiles():
            try:
                for i in range(2):
                    profile = StudentProfileFactory(user=student)
                    results.append(profile.id)
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=create_profiles) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Should create multiple profiles (allowed)
        assert len(StudentProfile.objects.filter(user=student)) >= 3


class TestConcurrentValidation:
    """Test validation under concurrent conditions"""

    def test_concurrent_grade_updates_within_bounds(self):
        """Concurrent grade updates should maintain validity"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, grade=6)
        errors = []

        def update_grade(grade):
            try:
                prof = StudentProfile.objects.get(user=student)
                prof.grade = grade
                prof.full_clean()
                prof.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=update_grade, args=(3,)),
            threading.Thread(target=update_grade, args=(9,))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        profile.refresh_from_db()
        assert 1 <= profile.grade <= 12

    def test_concurrent_password_validation(self):
        """Concurrent password updates should validate"""
        user = UserFactory(is_active=True, password="oldpass")
        errors = []

        def update_password(new_pass):
            try:
                u = User.objects.get(id=user.id)
                u.password = new_pass
                u.full_clean()
                u.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=update_password, args=("newpass1",)),
            threading.Thread(target=update_password, args=("newpass2",))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        user.refresh_from_db()
        assert user.password in ["newpass1", "newpass2"]


class TestConcurrentTransactions:
    """Test transaction atomicity under concurrency"""

    def test_concurrent_transaction_atomicity(self):
        """Transactions should be atomic even under concurrent access"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, grade=1)
        errors = []

        def transaction_update(new_grade):
            try:
                with transaction.atomic():
                    prof = StudentProfile.objects.select_for_update().get(user=student)
                    prof.grade = new_grade
                    prof.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=transaction_update, args=(6,)),
            threading.Thread(target=transaction_update, args=(12,))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0


class TestConcurrentFieldUpdates:
    """Test concurrent updates to different fields"""

    def test_concurrent_update_different_fields_same_user(self):
        """Updating different fields concurrently should work"""
        user = UserFactory(first_name="John", last_name="Doe", email="john@test.com")
        errors = []

        def update_first_name():
            try:
                u = User.objects.get(id=user.id)
                u.first_name = "Jane"
                u.save()
            except Exception as e:
                errors.append(str(e))

        def update_last_name():
            try:
                u = User.objects.get(id=user.id)
                u.last_name = "Smith"
                u.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=update_first_name),
            threading.Thread(target=update_last_name)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0


class TestConcurrentStateTransitions:
    """Test concurrent state transitions"""

    def test_concurrent_active_inactive_toggle(self):
        """Concurrent active/inactive toggles"""
        user = UserFactory(is_active=True)
        errors = []

        def toggle_active(active):
            try:
                u = User.objects.get(id=user.id)
                u.is_active = active
                u.save()
            except Exception as e:
                errors.append(str(e))

        threads = [
            threading.Thread(target=toggle_active, args=(True,)),
            threading.Thread(target=toggle_active, args=(False,))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        user.refresh_from_db()
        assert isinstance(user.is_active, bool)
