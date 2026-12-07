from django.urls import path
from .api_views import get_greentrack

app_name = "dashboard"

urlpatterns = [
    path("", get_greentrack, name="get_greentrack")
]