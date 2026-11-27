from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest, JsonResponse
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from .forms import SignUpForm
from .models import FavoriteMovie, SearchHistory, MovieInteraction
from . import tmdb_service as tmdb
from django.urls import reverse
from django.contrib import messages


@require_http_methods(['GET', 'POST'])
def signup(request):
    if request.user.is_authenticated:
        return redirect('recommender:main')
    form = SignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect('recommender:main')
    return render(request, 'recommender/signup.html', {'form': form})


@login_required
@require_http_methods(['GET'])
def favorites(request):
    return render(request, 'recommender/favorites.html', {'favorites': FavoriteMovie.objects.filter(user=request.user)})


@login_required
@require_http_methods(['GET'])
def history(request):
    return render(request, 'recommender/history.html', {'history': SearchHistory.objects.filter(user=request.user)[:100]})


@login_required
@require_POST
def clear_history(request):
    SearchHistory.objects.filter(user=request.user).delete()
    return redirect('recommender:history')


@login_required
@require_POST
def toggle_tmdb_favorite(request, tmdb_id):
    ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    desired = request.POST.get('desired')
    if ajax and desired not in ('0', '1'):
        return JsonResponse({'ok': False, 'error': 'Yêu cầu không hợp lệ.'}, status=400)
    favorites = FavoriteMovie.objects.filter(user=request.user, tmdb_id=tmdb_id)
    want = desired == '1' if ajax else not favorites.exists()
    try:
        with transaction.atomic():
            if not want:
                deleted, _ = favorites.delete()
                if deleted:
                    MovieInteraction.objects.create(user=request.user, tmdb_id=tmdb_id, action='unfavorite')
            elif not favorites.exists():
                movie = tmdb.get_movie_details(tmdb_id)
                from django.core.cache import cache
                cache.set(f"preference_metadata:v52:{tmdb_id}", movie, 86400*7)
                _, created = FavoriteMovie.objects.get_or_create(user=request.user, tmdb_id=tmdb_id, defaults={
                    'movie_title': (movie.get('title') or f'Phim #{tmdb_id}')[:255],
                    'poster_path': (movie.get('poster_path') or '')[:255],
                })
                if created:
                    MovieInteraction.objects.create(user=request.user, tmdb_id=tmdb_id, action='favorite')
    except (tmdb.TMDBError, IntegrityError):
        error = 'Không thể lưu thay đổi. Vui lòng thử lại.'
        if ajax:
            return JsonResponse({'ok': False, 'error': error}, status=409)
        messages.error(request, error)
    if ajax:
        return JsonResponse({'ok': True, 'is_favorite': favorites.exists()})
    return redirect('recommender:tmdb_detail', tmdb_id=tmdb_id)


@login_required
@require_http_methods(['GET'])
def interactions(request):
    return render(request, 'recommender/interactions.html', {
        'interactions': MovieInteraction.objects.filter(user=request.user).exclude(action='rating')[:100],
    })


@login_required
@require_POST
def remove_favorite(request, pk):
    from django.db import transaction
    from django.http import JsonResponse
    with transaction.atomic():
        item = FavoriteMovie.objects.select_for_update().filter(user=request.user, pk=pk).first()
        if item:
            mid = item.tmdb_id
            item.delete()
            if mid:
                MovieInteraction.objects.create(user=request.user, tmdb_id=mid, action='unfavorite')
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'count': FavoriteMovie.objects.filter(user=request.user).count()})
    return redirect('recommender:favorites')
