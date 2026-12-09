import logging

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .forms import EditProfileForm, RegisterForm
from .serializers import UserSerializer
from django.contrib.auth.forms import PasswordResetForm

logger = logging.getLogger(__name__)


def user_data(user, request):
    # context request dibutuhkan supaya URL foto menjadi absolut.
    return UserSerializer(user, context={'request': request}).data


def error_response(form):
    return Response(
        {'status': 'error', 'errors': form.errors.get_json_data()},
        status=status.HTTP_400_BAD_REQUEST,
    )


def remove_stored_file(storage, name):
    """Hapus file dari storage. Kalau gagal cukup dicatat, request tidak ikut error."""
    try:
        storage.delete(name)
    except Exception:
        logger.exception('Could not remove stored file %s', name)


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

        # Catat foto lama SEBELUM form dibuat: ModelForm langsung menimpa
        # user.photo dengan file baru saat is_valid() dijalankan.
        old_photo = user.photo.name if user.photo else None
        storage = user.photo.storage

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

        remove_photo = str(request.data.get('remove_photo', '')).lower() in ('1', 'true')

        with transaction.atomic():
            user = form.save(commit=False)
            if remove_photo and 'photo' not in request.FILES:
                user.photo = None
            user.save()

            # Foto lama (diganti atau dihapus) dibersihkan dari storage
            # setelah perubahan di database benar-benar tersimpan.
            new_photo = user.photo.name if user.photo else None
            if old_photo and old_photo != new_photo:
                transaction.on_commit(lambda: remove_stored_file(storage, old_photo))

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

        # Django tidak menghapus file saat barisnya dihapus, jadi foto profil
        # dicatat dulu lalu dibersihkan setelah penghapusan tersimpan.
        photo_storage = user.photo.storage
        photo_name = user.photo.name if user.photo else None

        logout(request)
        with transaction.atomic():
            user.delete()  # data modul lain ikut terhapus sesuai on_delete di modelnya
            if photo_name:
                transaction.on_commit(
                    lambda: remove_stored_file(photo_storage, photo_name)
                )

        return Response({'status': 'success', 'message': 'Akun berhasil dihapus'})


class ForgotPasswordView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get('email', '')).strip()
        if not email:
            return Response(
                {'status': 'error', 'message': 'Email wajib diisi.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        form = PasswordResetForm({'email': email})
        if form.is_valid():
            form.save(
                request=request,
                use_https=request.is_secure(),
                email_template_name='authentication/password_reset_email.html',
                subject_template_name='authentication/password_reset_subject.txt',
            )

        # Selalu balas sukses walau emailnya gak terdaftar di database,
        # supaya orang luar gak bisa nebak-nebak email siapa aja yang punya akun.
        return Response({
            'status': 'success',
            'message': 'Kalau email terdaftar, link reset password sudah dikirim.',
        })