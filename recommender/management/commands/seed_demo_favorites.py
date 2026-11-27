from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from recommender.models import Movie, FavoriteMovie

class Command(BaseCommand):
    help = "Create separate synthetic favorites for offline testing only."

    @transaction.atomic
    def handle(self, *args, **options):
        movies = list(Movie.objects.order_by('tmdb_id')[:8])
        if len(movies) < 8:
            raise CommandError('Need 8 local Movie records.')
        User = get_user_model()
        for i in range(10):
            user, created = User.objects.get_or_create(username=f'demo_v522_fav_{i+1:02d}')
            if not created:
                continue
            user.set_unusable_password()
            user.save()
            for j in sorted({0, 1, 2+i%3, 5+i%3}):
                m = movies[j]
                FavoriteMovie.objects.create(user=user, tmdb_id=m.tmdb_id, movie_title=m.title, poster_path=m.poster_path or '')
        self.stdout.write('Synthetic favorites created; not real user evidence.')
