"""The inbox shows how long an electronic application has waited for the office,
filters the ones waiting too long and the ones assigned to the viewer, and the
TTO dashboard's SLA counts open those same lists."""

import csv
import io
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from warehouse.models import Student, StudentApplication


class InboxWaitingTests(TestCase):
    def setUp(self):
        self.me = User.objects.create_superuser('tto-me', 'me@example.test', 'x')
        self.colleague = User.objects.create_superuser('tto-colleague', 'col@example.test', 'x')
        self.client.force_login(self.me)
        self.student = Student.objects.create(full_name='Gözləyən Tələbə')
        now = timezone.now()
        S = StudentApplication.Status

        def app(title, status, days, assigned=None):
            row = StudentApplication.objects.create(
                student=self.student, title=title, category='other', status=status, assigned_to=assigned,
            )
            if days is not None:
                StudentApplication.objects.filter(pk=row.pk).update(submitted_at=now - timedelta(days=days, hours=1))
            return row

        self.fresh = app('Təzə', S.SUBMITTED, 1, assigned=self.me)
        self.four = app('Dörd gün', S.IN_REVIEW, 4, assigned=self.colleague)
        self.ten = app('On gün', S.SUBMITTED, 10)
        self.ten_needs_info = app('On gün, tələbədən cavab gözləyir', S.NEEDS_INFO, 10, assigned=self.me)
        self.ten_closed = app('On gün, bağlı', S.APPROVED, 10, assigned=self.me)

    def titles(self, query):
        response = self.client.get(f'/applications/?tab=electronic&{query}')
        self.assertEqual(response.status_code, 200)
        return {row['title'] for row in response.context['rows']}

    def test_rows_show_days_waiting_only_while_the_office_owes_an_answer(self):
        response = self.client.get('/applications/?tab=electronic')
        days = {row['title']: row['waiting_days'] for row in response.context['rows']}
        self.assertEqual(days['Təzə'], 1)
        self.assertEqual(days['Dörd gün'], 4)
        self.assertEqual(days['On gün'], 10)
        self.assertIsNone(days['On gün, tələbədən cavab gözləyir'])
        self.assertIsNone(days['On gün, bağlı'])
        self.assertContains(response, '10 gün')

    def test_waiting_filter(self):
        self.assertEqual(self.titles('waiting=3'), {'Dörd gün', 'On gün'})
        self.assertEqual(self.titles('waiting=7'), {'On gün'})
        self.assertEqual(len(self.titles('waiting=bogus')), 5)

    def test_assignee_filter(self):
        self.assertEqual(
            self.titles('assignee=me'),
            {'Təzə', 'On gün, tələbədən cavab gözləyir', 'On gün, bağlı'},
        )
        self.assertEqual(self.titles('assignee=none'), {'On gün'})
        self.assertEqual(self.titles('assignee=me&waiting=3'), set())

    def test_queue_chips_count_and_keep_other_filters(self):
        response = self.client.get('/applications/?tab=electronic&q=gün')
        chips = {chip['value']: chip for chip in response.context['queue_chips']}
        self.assertEqual(chips['waiting=3']['count'], 2)
        self.assertEqual(chips['waiting=7']['count'], 1)
        self.assertEqual(chips['assignee=me']['count'], 2)
        self.assertEqual(chips['assignee=none']['count'], 1)
        self.assertIn('q=g%C3%BCn', chips['waiting=7']['url'])

    def test_filters_are_electronic_only(self):
        response = self.client.get('/applications/?tab=program&waiting=7&assignee=me')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['queue_chips'], [])

    def test_csv_export_applies_the_same_filters(self):
        response = self.client.get('/applications/export/csv/?waiting=7')
        body = b''.join(response.streaming_content) if response.streaming else response.content
        rows = list(csv.reader(io.StringIO(body.decode('utf-8-sig'))))
        self.assertEqual([row[2] for row in rows[1:]], ['On gün'])

    def test_dashboard_sla_counts_link_to_the_filtered_inbox(self):
        response = self.client.get('/tto/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.context['sla_over_3_days'], response.context['sla_over_7_days']), (2, 1))
        self.assertContains(response, 'href="/applications/?tab=electronic&amp;waiting=3"')
        self.assertContains(response, 'href="/applications/?tab=electronic&amp;waiting=7"')
