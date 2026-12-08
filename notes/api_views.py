import logging
from django.db import transaction
from django.db.models import Q
from django.middleware.csrf import get_token
from rest_framework import viewsets, permissions
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from .models import Note
from .serializers import NoteSerializer

logger = logging.getLogger(__name__)


def remove_unused_image(storage, name):
    try:
        if not Note.objects.filter(image=name).exists():
            storage.delete(name)
    except Exception:
        logger.exception('Could not remove unused journal image')


class NoteViewSet(viewsets.ModelViewSet):
    serializer_class = NoteSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        qs = Note.objects.filter(user=self.request.user)
        if self.action != 'list':
            return qs
        category = self.request.query_params.get('category', '')
        q = self.request.query_params.get('q', '').strip()
        garden_plant = self.request.query_params.get('garden_plant', '').strip()
        if category in Note.Category.values:
            qs = qs.filter(category=category)
        if garden_plant.isdigit():
            qs = qs.filter(garden_plant_id=int(garden_plant))
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(plant_name__icontains=q) | Q(location__icontains=q))
        return qs

    @action(detail=False, methods=['get'], url_path='csrf')
    def csrf(self, request):
        response = Response({'csrfToken': get_token(request._request)})
        response['Cache-Control'] = 'no-store'
        return response

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        old = serializer.instance.image
        name, storage = old.name, old.storage
        note = serializer.save()
        if name and name != note.image.name:
            transaction.on_commit(lambda: remove_unused_image(storage, name))

    def perform_destroy(self, instance):
        name, storage = instance.image.name, instance.image.storage
        instance.delete()
        if name:
            transaction.on_commit(lambda: remove_unused_image(storage, name))
