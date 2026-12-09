from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .api_views import GardenPlantViewSet, PlantViewSet, species_detail

router = DefaultRouter()
router.register("garden", GardenPlantViewSet, basename="garden-plant-api")
router.register("", PlantViewSet, basename="plant-api")

urlpatterns = [
    path("species/<int:species_id>/", species_detail, name="plant-species-detail"),
    path("", include(router.urls)),
]
