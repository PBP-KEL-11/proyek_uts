from django.urls import path

from . import api_views

app_name = 'authentication_api'

urlpatterns = [
    path('register/', api_views.RegisterView.as_view(), name='register'),
    path('login/', api_views.LoginView.as_view(), name='login'),
    path('logout/', api_views.LogoutView.as_view(), name='logout'),
    path('me/', api_views.MeView.as_view(), name='me'),
    path('csrf/', api_views.CsrfView.as_view(), name='csrf'),
    path('delete-account/', api_views.DeleteAccountView.as_view(), name='delete-account'),
    path('forgot-password/', api_views.ForgotPasswordView.as_view(), name='forgot-password'),
]
