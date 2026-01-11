from django.core.management.base import BaseCommand
from django.db import transaction
from accounts.models import User


class Command(BaseCommand):
    help = "Ensure admin users have all required flags set (is_staff, is_superuser, is_active)"

    def add_arguments(self, parser):
        parser.add_argument(
            '--admin-emails',
            type=str,
            default='alexander@master.com,mikhail@master.com',
            help='Comma-separated email addresses of admins to verify/fix (default: alexander@master.com,mikhail@master.com)'
        )
        parser.add_argument(
            '--check-only',
            action='store_true',
            help='Only check admin flags without fixing'
        )

    @transaction.atomic
    def handle(self, *args, **options):
        admin_emails = [email.strip() for email in options['admin_emails'].split(',')]
        check_only = options['check_only']

        admins = User.objects.filter(email__in=admin_emails)

        if not admins.exists():
            self.stdout.write(
                self.style.ERROR(f"No admins found with emails: {', '.join(admin_emails)}")
            )
            return

        issues_found = False

        for admin in admins:
            needs_fix = (
                admin.role != User.Role.ADMIN or
                not admin.is_active or
                not admin.is_staff or
                not admin.is_superuser
            )

            if needs_fix:
                issues_found = True
                self.stdout.write(
                    self.style.WARNING(f"\nIssue found for {admin.email}:")
                )
                self.stdout.write(f"  role: {admin.role} (expected: {User.Role.ADMIN})")
                self.stdout.write(f"  is_active: {admin.is_active} (expected: True)")
                self.stdout.write(f"  is_staff: {admin.is_staff} (expected: True)")
                self.stdout.write(f"  is_superuser: {admin.is_superuser} (expected: True)")

                if not check_only:
                    admin.role = User.Role.ADMIN
                    admin.is_active = True
                    admin.is_staff = True
                    admin.is_superuser = True
                    admin.save()
                    self.stdout.write(
                        self.style.SUCCESS(f"  ✓ Fixed {admin.email}")
                    )
            else:
                self.stdout.write(
                    self.style.SUCCESS(f"✓ {admin.email} - All flags OK")
                )

        if check_only and issues_found:
            self.stdout.write(
                self.style.WARNING("\nRun without --check-only to fix these issues")
            )
        elif not issues_found:
            self.stdout.write(
                self.style.SUCCESS("\n✓ All admins have correct flags!")
            )
