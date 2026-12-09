from django.contrib.auth import authenticate, login, logout
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework.authentication import SessionAuthentication
from .forms import EditProfileForm, RegisterForm
from .serializers import UserSerializer
from django.middleware.csrf import get_token


def user_data(user, request):
    # context request dibutuhkan supaya URL foto menjadi absolut.
    return UserSerializer(user, context={'request': request}).data


def error_response(form):
    return Response(
        {'status': 'error', 'errors': form.errors.get_json_data()},
        status=status.HTTP_400_BAD_REQUEST,
    )


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        form = RegisterForm(request.data)
        if not form.is_valid():
            return error_response(form)

        user = form.save()
        # Langsung login setelah daftar, supaya cookie session langsung terpasang.
        login(request, user)
        return Response(
            {
                'status': 'success',
                'message': 'Akun berhasil dibuat',
                'user': user_data(user, request),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        user = authenticate(
            request,
            username=request.data.get('username'),
            password=request.data.get('password'),
        )
        if user is None or not user.is_active:
            return Response(
                {'status': 'error', 'message': 'Username atau password salah'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # memasang cookie sessionid di response (Set-Cookie).
        login(request, user)
        return Response(
            {
                'status': 'success',
                'message': 'Login berhasil',
                'user': user_data(user, request),
            }
        )


class LogoutView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)  # hapus session di server + minta browser hapus cookie
        return Response({'status': 'success', 'message': 'Logout berhasil'})


class MeView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request):
        return Response(user_data(request.user, request))

    def patch(self, request):
        user = request.user
        data = {
            'username': user.username,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
        }
        data.update({k: v for k, v in request.data.items() if k != 'photo'})

        form = EditProfileForm(data, request.FILES, instance=user)
        if not form.is_valid():
            return error_response(form)

        user = form.save()

        remove_photo = str(request.data.get('remove_photo', '')).lower() in ('1', 'true')
        if remove_photo and 'photo' not in request.FILES:
            if user.photo:
                user.photo.delete(save=False)  # hapus file fisik di storage
            user.photo = None

        user.save()

        return Response(
            {
                'status': 'success',
                'message': 'Profil berhasil diperbarui',
                'user': user_data(user, request),
            }
        )

class CsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({'csrfToken': get_token(request)})

class DeleteAccountView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        user = request.user
        logout(request)
        user.delete()
        return Response({'status': 'success', 'message': 'Akun berhasil dihapus'})