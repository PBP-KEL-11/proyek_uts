import requests
from django.db.models import Count, Max, ProtectedError, Q
from django.utils import timezone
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
        qs = (
            GardenPlant.objects.filter(user=self.request.user)
            .select_related("plant")
            .annotate(
                journal_count=Count("journal_entries"),
                last_journal_at=Max("journal_entries__created_at"),
            )
        )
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

        if species_id <= 0:
            return Response(
                {"detail": "species_id tidak valid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Tanaman yang sudah pernah ditambahkan tidak perlu memanggil Perenual
        # lagi, sehingga tetap bisa ditambahkan saat kuota/API eksternal down.
        plant = Plant.objects.filter(species_id=species_id).first()

        if plant is None:
            try:
                detail = get_species_detail(species_id)
            except (requests.RequestException, PerenualError) as e:
                return Response(
                    {
                        "detail": (
                            "Gagal mengambil data tanaman dari Perenual. "
                            f"{e}"
                        )
                    },
                    status=status.HTTP_502_BAD_GATEWAY,
                )

            if not detail.get("common_name"):
                return Response(
                    {"detail": "Data tanaman ini tidak tersedia."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

            image = detail.get("default_image") or {}

            scientific = detail.get("scientific_name") or []
            if isinstance(scientific, str):
                scientific = [scientific]

            sunlight = detail.get("sunlight") or []
            if isinstance(sunlight, str):
                sunlight = [sunlight]

            plant, _ = Plant.objects.update_or_create(
                species_id=species_id,
                defaults={
                    "common_name": str(detail.get("common_name", ""))[:200],
                    "scientific_name": str(
                        scientific[0] if scientific else ""
                    )[:200],
                    "thumbnail": str(
                        image.get("thumbnail")
                        or image.get("regular_url")
                        or ""
                    )[:500],
                    "watering": str(detail.get("watering") or "")[:50],
                    "watering_days": _parse_days(detail),
                    "sunlight": ", ".join(str(s) for s in sunlight)[:200],
                },
            )

        garden_plant, created = GardenPlant.objects.get_or_create(
            user=request.user, plant=plant
        )
        # Ambil ulang lewat queryset ter-anotasi agar journal_count akurat.
        garden_plant = self.get_queryset().get(pk=garden_plant.pk)

        return Response(
            {
                "status": "ok",
                "created": created,
                "plant": PlantSerializer(plant).data,
                "garden_plant": self.get_serializer(garden_plant).data,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="water")
    def water(self, request, pk=None):
        """Tandai tanaman sudah disiram sekarang.

        Dipakai Flutter: POST /api/plants/garden/<id>/water/
        """
        garden_plant = self.get_object()
        garden_plant.last_watered = timezone.now()
        garden_plant.save(update_fields=["last_watered"])
        serializer = self.get_serializer(garden_plant)
        return Response({"status": "ok", "plant": serializer.data})

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        """Ringkasan kebun untuk header layar Kebun.

        GET /api/plants/garden/summary/
        """
        plants = self.get_queryset()
        needs_water = sum(1 for plant in plants if plant.needs_water)
        journals = sum(getattr(plant, "journal_count", 0) for plant in plants)
        return Response(
            {
                "plants": plants.count(),
                "needs_water": needs_water,
                "journals": journals,
            }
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
