from io import BytesIO
from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase, APIClient
from .models import Note


def photo():
    buf = BytesIO()
    Image.new('RGB', (32, 32), 'green').save(buf, 'PNG')
    return SimpleUploadedFile('plant.png', buf.getvalue(), content_type='image/png')


class NotesAPITest(APITestCase):
    def setUp(self):
        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        setting = override_settings(MEDIA_ROOT=self.media.name)
        setting.enable()
        self.addCleanup(setting.disable)
        User = get_user_model()
        self.user = User.objects.create_user(username='journal_user', email='journal@example.test', password='test1234!')
        self.other = User.objects.create_user(username='other_user', email='other@example.test', password='test1234!')
        self.client.force_authenticate(self.user)
        self.url = '/api/notes/'

    def payload(self):
        return {'plant_name':'Cabai Rawit','title':'Daun pertama','category':'sayur',
                'status':'growing','planting_method':'direct_sow','planted_date':'2026-10-14',
                'location':'Balkon','content':'Daun sehat','image':photo()}

    def create_note(self):
        response = self.client.post(self.url, self.payload(), format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['id']

    def test_crud(self):
        pk = self.create_note()
        detail = f'{self.url}{pk}/'
        self.assertEqual(self.client.get(detail).data['title'], 'Daun pertama')
        updated = self.client.patch(detail, {'status':'harvesting'}, format='json')
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data['status'], 'harvesting')
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertFalse(Note.objects.filter(pk=pk).exists())

    def test_search_and_owner(self):
        pk = self.create_note()
        other = Note.objects.create(user=self.other, plant_name='Cabai Rawit', title='Rahasia', location='Balkon')
        for q in ['Cabai', 'Balkon', 'Daun']:
            result = self.client.get(self.url, {'q':q, 'category':'sayur'}).data
            rows = result.get('results', []) if isinstance(result, dict) else result
            self.assertEqual([n['id'] for n in rows], [pk])
        url = f'{self.url}{other.pk}/'
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {'title':'X'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_validation(self):
        payload = self.payload(); payload.pop('image')
        self.assertEqual(self.client.post(self.url, payload, format='json').status_code, 400)
        payload = self.payload(); payload['status'] = 'invalid'
        self.assertEqual(self.client.post(self.url, payload, format='multipart').status_code, 400)
        payload = self.payload(); payload['content'] = '<b></b>'
        self.assertEqual(self.client.post(self.url, payload, format='multipart').status_code, 400)

    def test_real_session_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertIn(client.get(self.url).status_code, (401,403))
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, self.payload(), format='multipart').status_code, 403)
        csrf = client.get(self.url+'csrf/').data['csrfToken']
        response = client.post(self.url, self.payload(), format='multipart', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 201, response.data)
