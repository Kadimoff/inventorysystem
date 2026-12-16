"""PDF receipt of an electronic application: the student's own, once submitted;
the office gets the same document; it never carries the office's internal data."""

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.utils import timezone

from warehouse import application_receipts, pdf_fonts
from warehouse.models import StudentApplication, StudentApplicationEvent
from warehouse.permissions import ROLE_OPERATOR

from .test_student_applications import PrivateStorageMixin, bearer, make_student


@override_settings(API_RATE_LIMIT_PER_MINUTE=0, API_RATE_LIMIT_ADMIN_PER_MINUTE=0)
class ApplicationReceiptTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.student = make_student('receipt')
        self.other = make_student('stranger')
        self.officer = User.objects.create_user('officer', password='x')
        self.officer.groups.add(Group.objects.get_or_create(name=ROLE_OPERATOR)[0])
        self.app = StudentApplication.objects.create(
            student=self.student, title='Ağıllı ölçü cihazı', category='other',
            description='Əsas fikir: <b>sensor</b> & data\nikinci sətir',
            expected_outcome='Prototip', status=StudentApplication.Status.IN_REVIEW,
            submitted_at=timezone.now(), internal_note='GİZLİ ofis qeydi', response_note='Baxılır',
            priority=StudentApplication.Priority.HIGH, assigned_to=self.officer,
        )
        StudentApplicationEvent.objects.create(
            application=self.app, status_to='submitted', actor=self.student.user, note='Göndərildi',
        )
        StudentApplicationEvent.objects.create(
            application=self.app, status_to='in_review', actor=self.officer,
            note='daxili müzakirə', visible_to_student=False,
        )
        self.url = f'/api/v2/me/applications/{self.app.pk}/receipt/'

    def assertPdf(self, response, reference):
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn(f'filename="{reference}.pdf"', response['Content-Disposition'])
        body = b''.join(response.streaming_content) if response.streaming else response.content
        self.assertTrue(body.startswith(b'%PDF-'))
        # Noto Sans is embedded (Helvetica has no "ə")
        self.assertIn(b'NotoSans', body)
        return body

    def test_student_downloads_own_receipt(self):
        self.assertPdf(self.client.get(self.url, **bearer(self.student.user)), self.app.reference)

    def test_other_students_and_anonymous_get_nothing(self):
        self.assertEqual(self.client.get(self.url, **bearer(self.other.user)).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_draft_has_no_receipt(self):
        draft = StudentApplication.objects.create(student=self.student, title='Qaralama', category='other')
        response = self.client.get(f'/api/v2/me/applications/{draft.pk}/receipt/', **bearer(self.student.user))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error']['code'], 'not_submitted')

    def test_office_downloads_the_same_receipt(self):
        self.client.force_login(self.officer)
        self.assertPdf(self.client.get(f'/applications/{self.app.pk}/receipt/'), self.app.reference)
        detail = self.client.get(f'/applications/{self.app.pk}/')
        self.assertContains(detail, f'href="/applications/{self.app.pk}/receipt/"')

    def test_students_cannot_use_the_office_route(self):
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.get(f'/applications/{self.app.pk}/receipt/').status_code, 403)

    def test_receipt_carries_only_what_the_student_may_see(self):
        facts = application_receipts.content(self.app)
        flat = repr(facts)
        self.assertIn('Ağıllı ölçü cihazı', flat)
        self.assertIn(self.app.reference, flat)
        self.assertEqual([status for _when, status, _note in facts['timeline']], ['Göndərilib'])
        for secret in ('GİZLİ ofis qeydi', 'daxili müzakirə', 'officer', 'Yüksək'):
            self.assertNotIn(secret, flat)

    def test_markup_in_student_text_does_not_break_the_pdf(self):
        self.assertTrue(application_receipts.render(self.app).startswith(b'%PDF-'))

    def test_font_writes_azerbaijani(self):
        from reportlab.pdfbase import pdfmetrics

        regular, bold = pdf_fonts.register()
        for name in (regular, bold):
            glyphs = pdfmetrics.getFont(name).face.charToGlyph
            self.assertTrue(all(ord(ch) in glyphs for ch in 'əƏğĞşŞçÇöÖüÜıİ'), name)
