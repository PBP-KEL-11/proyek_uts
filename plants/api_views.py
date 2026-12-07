import requests
from django.db.models import ProtectedError, Q
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from main.api_auth import CsrfExemptSessionAuthentication

from .models import GardenPlant, Plant
from .serializers import GardenPlantSerializer, PlantSerializer
from .services import PerenualError, get_species_detail, get_species_list
from .views import _parse_days


class PlantViewSet(viewsets.ModelViewSet):
    serializer_class = PlantSerializer
    authentication_classes = [CsrfExemptSessionAuthentication]
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        qs = Plant.objects.all()
        q = self.request.query_params.get("q")
        watering = self.request.query_params.get("watering")
        sunlight = self.request.query_params.get("sunlight")

        if q:
            qs = qs.filter(
                Q(common_name__icontains=q) | Q(scientific_name__icontains=q)
            )
        if watering:
            qs = qs.filter(watering__iexact=watering)
        if sunlight:
            qs = qs.filter(sunlight__icontains=sunlight)
        return qs

    def list(self, request, *args, **kwargs):
        """Ambil katalog tanaman langsung dari Perenual (bukan DB lokal).

        Mendukung query param yang sama dengan halaman web /plants/species/:
        ?q=, ?watering=, ?sunlight=, ?indoor=, ?page=
        """
        try:
            page = int(request.query_params.get("page", 1))
        except (TypeError, ValueError):
            page = 1

        filters = {
            "q": request.query_params.get("q", "").strip(),
            "watering": request.query_params.get("watering", ""),
            "sunlight": request.query_params.get("sunlight", ""),
            "indoor": request.query_params.get("indoor", ""),
            "edible": request.query_params.get("edible", ""),
            "poisonous": request.query_params.get("poisonous", ""),
        }

        try:
            data = get_species_list(page=page, **filters)
        except PerenualError as e:
            return Response(
                {"detail": str(e)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        results = data.get("data", [])
        return Response(
            {
                "count": data.get("total", len(results)),
                "next": None,
                "previous": None,
                "results": results,
            }
        )

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError("Tanaman ini masih dipakai di kebun pengguna.")


class GardenPlantViewSet(viewsets.ModelViewSet):
    serializer_class = GardenPlantSerializer
    authentication_classes = [CsrfExemptSessionAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = GardenPlant.objects.filter(user=self.request.user).select_related("plant")
        q = self.request.query_params.get("q")
        if q:
            qs = qs.filter(
                Q(plant__common_name__icontains=q) | Q(nickname__icontains=q)
            )
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["post"], url_path="add")
    def add(self, request):
        """Tambah tanaman ke kebun langsung dari species_id Perenual.

        Dipakai Flutter: POST /api/plants/garden/add/ {"species_id": 719}
        """
        try:
            species_id = int(request.data.get("species_id"))
        except (TypeError, ValueError):
            return Response(
                {"detail": "species_id wajib berupa angka."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            detail = get_species_detail(species_id)
        except requests.RequestException:
            return Response(
                {"detail": "Gagal mengambil data tanaman dari Perenual."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if not detail.get("common_name"):
            return Response(
                {"detail": "Data tanaman ini tidak tersedia."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        image = detail.get("default_image") or {}
        plant, _ = Plant.objects.update_or_create(
            species_id=species_id,
            defaults={
                "common_name": detail.get("common_name", ""),
                "scientific_name": (detail.get("scientific_name") or [""])[0],
                "thumbnail": image.get("thumbnail") or image.get("regular_url") or "",
                "watering": detail.get("watering") or "",
                "watering_days": _parse_days(detail),
                "sunlight": ", ".join(detail.get("sunlight") or []),
            },
        )
        _, created = GardenPlant.objects.get_or_create(user=request.user, plant=plant)

        return Response(
            {
                "status": "ok",
                "created": created,
                "plant": PlantSerializer(plant).data,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def species_detail(request, species_id):
    """Detail lengkap satu spesies langsung dari Perenual.

    Dipakai Flutter saat kartu tanaman ditekan: GET /api/plants/species/<id>/
    """
    try:
        data = get_species_detail(species_id)
    except requests.RequestException:
        return Response(
            {"detail": "Gagal mengambil detail tanaman dari Perenual."},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    if not data.get("common_name"):
        return Response(
            {"detail": "Data tanaman ini tidak tersedia."},
            status=status.HTTP_404_NOT_FOUND,
        )

    return Response(data)
