from django.urls import path
from .api_views import get_greentrack, get_detail

app_name = "dashboard"

urlpatterns = [
    path("", get_greentrack, name="get_greentrack"),
    path("<str:greentrack_id>", get_detail, name="get_detail" ),
]