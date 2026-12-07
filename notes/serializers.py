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
        extra_kwargs = {name: {'required': True, 'allow_blank': False}
                        for name in ('plant_name', 'title', 'location', 'content')}
        extra_kwargs.update({name: {'required': True}
                             for name in ('category', 'status', 'planting_method', 'planted_date')})

    def validate_garden_plant(self, value):
        if value and value.user_id != self.context['request'].user.pk:
            raise serializers.ValidationError('Tanaman ini bukan milikmu.')
        return value

    def _clean_text(self, value):
        value = strip_tags(value).strip()
        if not value:
            raise serializers.ValidationError('Wajib diisi.')
        return value

    validate_plant_name = _clean_text
    validate_title = _clean_text
    validate_location = _clean_text
    validate_content = _clean_text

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
        if 'image' not in attrs and not (self.instance and self.instance.image):
            raise serializers.ValidationError({'image': 'Foto tanaman wajib diisi.'})
        return attrs
