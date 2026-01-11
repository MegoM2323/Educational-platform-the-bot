from django.core.management.base import BaseCommand, CommandError
from django.core.management import call_command
from django.db import transaction


class Command(BaseCommand):
    help = 'Setup test data: create users, materials, assignments, reports, and schedule'

    def add_arguments(self, parser):
        parser.add_argument('--all', action='store_true', help='Create all test data')
        parser.add_argument('--users', action='store_true', help='Create test users only')
        parser.add_argument('--materials', action='store_true', help='Create test materials only')
        parser.add_argument('--assignments', action='store_true', help='Create test assignments only')
        parser.add_argument('--reports', action='store_true', help='Create test reports only')
        parser.add_argument('--schedule', action='store_true', help='Create test schedule only')
        parser.add_argument('--verbose', action='store_true', help='Verbose output')
        parser.add_argument('--dry-run', action='store_true', help='Preview without creating')

    def handle(self, *args, **options):
        all_data = options.get('all', False)
        users = options.get('users', False) or all_data
        materials = options.get('materials', False) or all_data
        assignments = options.get('assignments', False) or all_data
        reports = options.get('reports', False) or all_data
        schedule = options.get('schedule', False) or all_data
        verbose = options.get('verbose', False)
        dry_run = options.get('dry_run', False)

        if dry_run:
            self.stdout.write(self.style.WARNING('DRY-RUN MODE: No data will be created'))
            self.stdout.write('')

        if not any([users, materials, assignments, reports, schedule]):
            raise CommandError('Specify at least one data type: --all, --users, --materials, --assignments, --reports, or --schedule')

        results = {
            'users': False,
            'materials': False,
            'assignments': False,
            'schedule': False,
            'reports': False,
        }

        try:
            with transaction.atomic():
                # Step 1: Create users (required for everything)
                if users:
                    try:
                        if verbose:
                            self.stdout.write('Creating test users...')
                        call_command('create_test_users_all', verbosity=2 if verbose else 1)
                        results['users'] = True
                        self.stdout.write(self.style.SUCCESS('✓ Created test users (9 users)'))
                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f'✗ Failed to create test users: {e}'))
                        if all_data:
                            raise

                # Step 2: Create materials (depends on users)
                if materials:
                    try:
                        if verbose:
                            self.stdout.write('Creating test materials...')
                        call_command('create_test_materials', verbosity=2 if verbose else 1)
                        results['materials'] = True
                        self.stdout.write(self.style.SUCCESS('✓ Created test materials (5 subjects, 10 materials)'))
                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f'✗ Failed to create test materials: {e}'))
                        if all_data:
                            raise

                # Step 3: Create assignments (depends on users)
                if assignments:
                    try:
                        if verbose:
                            self.stdout.write('Creating test assignments...')
                        call_command('create_test_assignments', verbosity=2 if verbose else 1)
                        results['assignments'] = True
                        self.stdout.write(self.style.SUCCESS('✓ Created test assignments (5 assignments, 10 questions)'))
                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f'✗ Failed to create test assignments: {e}'))
                        if all_data:
                            raise

                # Step 4: Create schedule (depends on users)
                if schedule:
                    try:
                        if verbose:
                            self.stdout.write('Creating test schedule...')
                        call_command('create_test_schedule', verbosity=2 if verbose else 1)
                        results['schedule'] = True
                        self.stdout.write(self.style.SUCCESS('✓ Created test schedule (10 lessons)'))
                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f'✗ Failed to create test schedule: {e}'))
                        if all_data:
                            raise

                # Step 5: Create reports (depends on users and materials)
                if reports:
                    try:
                        if verbose:
                            self.stdout.write('Creating test reports...')
                        call_command('create_test_reports', verbosity=2 if verbose else 1)
                        results['reports'] = True
                        self.stdout.write(self.style.SUCCESS('✓ Created test reports (6 reports)'))
                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f'✗ Failed to create test reports: {e}'))
                        if all_data:
                            raise

                if dry_run:
                    raise CommandError('Dry-run: rolling back all changes')

        except CommandError as e:
            if 'Dry-run' in str(e):
                self.stdout.write(self.style.WARNING('All changes rolled back (dry-run mode)'))
            else:
                self.stdout.write(self.style.ERROR(f'Error: {e}'))
                raise

        # Summary
        self.stdout.write('')
        successful = sum(1 for v in results.values() if v)
        total = sum(1 for v in results.values() if v or v is not None)
        self.stdout.write(self.style.SUCCESS(f'Summary: {successful}/5 commands successful'))
