"""Only use if the shared authentication API is still missing. Android/session."""
from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache

@never_cache
@require_GET
def csrf(request):
    return JsonResponse({'csrfToken': get_token(request)})

@never_cache
@require_POST
@csrf_protect
def login_mobile(request):
    user = authenticate(request, username=request.POST.get('username', ''), password=request.POST.get('password', ''))
    if user is None:
        return JsonResponse({'status': False, 'message': 'Username atau password salah.'}, status=401)
    login(request, user)
    get_token(request)
    return JsonResponse({'status': True, 'user': {'id': str(user.pk), 'username': user.username,
        'email': user.email, 'first_name': user.first_name, 'last_name': user.last_name, 'role': user.role}})

@never_cache
@require_POST
@csrf_protect
def logout_mobile(request):
    logout(request)
    return JsonResponse({'status': True, 'message': 'Logout berhasil.'})
