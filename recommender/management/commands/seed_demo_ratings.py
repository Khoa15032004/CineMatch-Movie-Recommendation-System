"""Create reproducible demo users and ratings without modifying real users.

Usage: python manage.py seed_demo_ratings
Remove: python manage.py seed_demo_ratings --delete
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from recommender.models import Movie, MovieRating

PREFIX = 'demo_phase5_'
# Stable patterns with overlap and some distinct preferences; ratings 1..5.
PATTERNS = [
    [5, 5, 4, 4, 2, 1, 5, 4],
    [5, 4, 5, 4, 2, 1, 4, 5],
    [4, 5, 5, 4, 1, 2, 5, 4],
    [5, 4, 4, 5, 1, 2, 4, 5],
    [4, 5, 4, 5, 2, 1, 5, 4],
    [1, 2, 4, 5, 5, 5, 4, 4],
    [2, 1, 5, 4, 5, 4, 5, 4],
    [1, 2, 4, 5, 4, 5, 4, 5],
    [2, 1, 5, 5, 4, 5, 4, 4],
    [1, 2, 5, 4, 5, 5, 4, 4],
]


class Command(BaseCommand):
    help = 'Create 10 demo-only users and ratings using existing local Movie records.'

    def add_arguments(self, parser):
        parser.add_argument('--delete', action='store_true', help='Delete only demo users created by this command')

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        if options['delete']:
            qs = User.objects.filter(username__startswith=PREFIX)
            count = qs.count()
            qs.delete()  # Also cascades their MovieRating rows.
            self.stdout.write(self.style.SUCCESS(f'Deleted {count} demo users.'))
            return

        movie_ids = list(Movie.objects.order_by('tmdb_id').values_list('tmdb_id', flat=True))
        if len(movie_ids) < 8:
            raise CommandError('Need at least 8 Movie records. Sync local TMDB metadata first.')
        movie_ids = movie_ids[:8]
        created_users = 0
        for index, pattern in enumerate(PATTERNS, start=1):
            username = f'{PREFIX}{index:02d}'
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_unusable_password()
                user.is_staff = False
                user.is_superuser = False
                user.save()
                created_users += 1
            # Only update users explicitly named by the demo prefix.
            for mid, score in zip(movie_ids, pattern):
                MovieRating.objects.update_or_create(
                    user=user, tmdb_id=mid, defaults={'rating': score}
                )
        self.stdout.write(self.style.SUCCESS(
            f'Created {created_users} demo users; ensured {len(PATTERNS) * len(movie_ids)} demo ratings.'
        ))
        self.stdout.write('Demo users have unusable passwords and cannot log in.')
        self.stdout.write('Run: python manage.py seed_demo_ratings --delete to remove demo data.')
