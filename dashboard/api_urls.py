from django.urls import path
from .api_views import get_greentrack, get_detail

app_name = "api"

urlpatterns = [
    path("dashboard/", get_greentrack, name="get_greentrack"),
    path("dashboard/<str:greentrack_id>/", get_detail, name="get_detail"),
]