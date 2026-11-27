from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET
from .models import Movie, FavoriteMovie

@require_GET
def main(request):
    return redirect('recommender:tmdb_browse')

@require_GET
def health_check(request):
    return JsonResponse({'status': 'healthy', 'source': 'TMDB', 'scope': 'application liveness only'})

@staff_member_required
@require_GET
def admin_dashboard(request):
    return render(request, 'recommender/admin_dashboard.html', {
        'database_movie_count': Movie.objects.count(),
        'user_count': get_user_model().objects.count(),
        'favorite_count': FavoriteMovie.objects.count(),
    })

def handler404(request, exception=None):
    return render(request, 'recommender/error.html', {'error_title':'Không tìm thấy trang','error_message':'Trang này không tồn tại.'}, status=404)

def handler500(request):
    return render(request, 'recommender/error.html', {'error_title':'Có lỗi xảy ra','error_message':'Vui lòng thử lại sau.'}, status=500)
