from django.utils import timezone
from django.utils.html import strip_tags
from PIL import Image
from rest_framework import serializers
from .forms import MAX_IMAGE_MB, shrink_image
from .models import Note


class NoteSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source='get_category_display', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)
    planting_method_label = serializers.CharField(source='get_planting_method_display', read_only=True)
    image = serializers.ImageField(required=False, allow_null=False)

    class Meta:
        model = Note
        fields = ['id', 'garden_plant', 'plant_name', 'title', 'category',
                  'category_label', 'status', 'status_label', 'planting_method',
                  'planting_method_label', 'planted_date', 'location', 'content',
                  'image', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']
        extra_kwargs = {
            'plant_name': {'required': False, 'allow_blank': True},
            'title': {'required': True, 'allow_blank': False},
            'location': {'required': False, 'allow_blank': True},
            'content': {'required': True, 'allow_blank': False},
            'category': {'required': False},
            'status': {'required': False},
            'planting_method': {'required': False},
            'planted_date': {'required': False},
        }

    def validate_garden_plant(self, value):
        if value and value.user_id != self.context['request'].user.pk:
            raise serializers.ValidationError('Tanaman ini bukan milikmu.')
        return value

    @staticmethod
    def _strip(value):
        return strip_tags(value or '').strip()

    def validate_plant_name(self, value):
        return self._strip(value)

    def validate_title(self, value):
        value = self._strip(value)
        if not value:
            raise serializers.ValidationError('Judul catatan wajib diisi.')
        return value

    def validate_location(self, value):
        return self._strip(value)

    def validate_content(self, value):
        value = self._strip(value)
        if not value:
            raise serializers.ValidationError('Isi catatan wajib diisi.')
        return value

    def validate_image(self, image):
        if image.size > MAX_IMAGE_MB * 1024 * 1024:
            raise serializers.ValidationError('Ukuran foto maksimal 2 MB.')
        try:
            with Image.open(image) as decoded:
                if decoded.format not in ('JPEG', 'PNG'):
                    raise serializers.ValidationError('Format harus JPG atau PNG.')
                decoded.verify()
        except serializers.ValidationError:
            raise
        except Exception as exc:
            raise serializers.ValidationError('File bukan gambar valid.') from exc
        image.seek(0)
        return shrink_image(image)

    def validate(self, attrs):
        garden_plant = attrs.get('garden_plant')
        if garden_plant is None and self.instance is not None:
            garden_plant = self.instance.garden_plant

        creating = self.instance is None

        if creating:
            # Default ramah untuk catatan cepat dari halaman Kebun.
            if not attrs.get('category'):
                attrs['category'] = Note.Category.LAINNYA
            if not attrs.get('status'):
                attrs['status'] = (
                    Note.Status.GROWING if garden_plant else Note.Status.PLANNED
                )
            if not attrs.get('planting_method'):
                attrs['planting_method'] = Note.Method.DIRECT_SOW
            if not attrs.get('planted_date'):
                attrs['planted_date'] = (
                    garden_plant.added_at.date()
                    if garden_plant else timezone.localdate()
                )

        if garden_plant is not None:
            # Catatan yang menempel ke tanaman mewarisi nama tanamannya.
            if (creating or 'plant_name' in attrs) and not attrs.get('plant_name'):
                attrs['plant_name'] = (
                    garden_plant.nickname or garden_plant.plant.common_name
                )
            if creating and not attrs.get('location'):
                attrs['location'] = ''
        else:
            if creating and not attrs.get('plant_name'):
                raise serializers.ValidationError(
                    {'plant_name': 'Nama tanaman wajib diisi.'}
                )
            if 'plant_name' in attrs and not attrs['plant_name']:
                raise serializers.ValidationError(
                    {'plant_name': 'Nama tanaman wajib diisi.'}
                )
            if creating and not attrs.get('location'):
                raise serializers.ValidationError(
                    {'location': 'Lokasi tanaman wajib diisi.'}
                )

        return attrs
