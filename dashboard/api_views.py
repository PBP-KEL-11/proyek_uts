from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.response import Response
from rest_framework import permissions
from main.api_auth import CsrfExemptSessionAuthentication
from .models import GreenTrack
from .serializers import GreentrackSerializer
        
@api_view(["GET", "POST"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([permissions.IsAuthenticated])
def get_greentrack(request):
    if request.method == "GET":
        greentracks = GreenTrack.objects.all()
        serializer = GreentrackSerializer(greentracks, many=True, context={"request":request})
        return Response(serializer.data)

    serializer = GreentrackSerializer(data = request.data, context={"request":request})
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data, status=status.HTTP_201_CREATED)

@api_view(["GET", "PUT", "PATCH", "DELETE"])
@authentication_classes([CsrfExemptSessionAuthentication])
@permission_classes([permissions.IsAuthenticated])
def get_detail(request, greentrack_id):
    greentrack = get_object_or_404(GreenTrack, pk=greentrack_id)
    if request.method == "GET":
        serializer = GreentrackSerializer(greentrack, context={"request":request})
        return Response(serializer.data)
    if request.method == "DELETE":
        greentrack.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    
    serializer = GreentrackSerializer(data = request.data,partial=request.method=="PATCH", context={"request":request})
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)