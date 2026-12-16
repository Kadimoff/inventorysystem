"""The PDF receipt of a submitted electronic application.

The student downloads it from the portal as proof of what they sent and when;
the office downloads the same document from the review screen. It carries only
what the student may see: no internal note, no priority, no assignee, and only
the timeline events marked visible to the student.
"""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils import timezone

from . import pdf_fonts
from . import student_applications as application_service

OFFICE_NAME = 'ASOIU Startap və Texnologiya Transferi Ofisi'


def can_issue(application):
    """A receipt exists once the application has been submitted."""
    return application.submitted_at is not None


def filename(application):
    return f'{application.reference}.pdf'


def _local(value):
    return timezone.localtime(value).strftime('%d.%m.%Y %H:%M') if value else '—'


def _text(value):
    """Plain text for a Paragraph: markup escaped, line breaks kept."""
    value = (value or '').strip()
    return escape(value).replace('\n', '<br/>') if value else '—'


def content(application):
    """What the receipt says, before layout: the student-visible facts only."""
    student = application.student
    attachment = ''
    if application.attachment:
        attachment = application.attachment_name or Path(application.attachment.name).name
    study = ' · '.join(part for part in (student.faculty, student.specialty, student.group_number) if part)
    contact = ' · '.join(part for part in (application.contact_email or student.email, application.contact_phone) if part)
    return {
        'title': application.title,
        'rows': [
            ('Referans', application.reference),
            ('Kateqoriya', application_service.category_label(application.category)),
            ('Cari status', application_service.status_label(application.status)),
            ('Göndərilib', _local(application.submitted_at)),
            ('Müraciətçi', student.full_name),
            ('Tələbə bileti', student.student_card_number),
            ('Təhsil', study),
            ('Əlaqə', contact),
            ('Komanda', application.team.name if application.team_id else ''),
            ('Əlavə fayl', attachment),
        ],
        'description': application.description,
        'expected_outcome': application.expected_outcome,
        'response_note': application.response_note,
        'timeline': [
            (_local(event.created_at), application_service.status_label(event.status_to), event.note)
            for event in application.events.order_by('created_at', 'id')
            if event.visible_to_student
        ],
    }


def render(application):
    """Return the receipt PDF as bytes."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    regular, bold = pdf_fonts.register()
    ink, muted, line, wash = (colors.HexColor(c) for c in ('#14221d', '#5b6a64', '#c9d3cf', '#eef4f1'))
    base = ParagraphStyle('base', fontName=regular, fontSize=9.5, leading=13.5, textColor=ink)
    small = ParagraphStyle('small', parent=base, fontSize=8, leading=11, textColor=muted)
    label = ParagraphStyle('label', parent=small, fontName=bold)
    heading = ParagraphStyle('heading', parent=base, fontName=bold, fontSize=11, leading=15, spaceBefore=10, spaceAfter=4)
    title = ParagraphStyle('title', parent=base, fontName=bold, fontSize=17, leading=22)

    facts = content(application)
    details = Table(
        [[Paragraph(escape(key), label), Paragraph(_text(value), base)] for key, value in facts['rows']],
        colWidths=[38 * mm, 140 * mm],
    )
    details.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LINEBELOW', (0, 0), (-1, -2), 0.4, line),
        ('BACKGROUND', (0, 0), (0, -1), wash),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 7),
    ]))

    story = [
        Paragraph(escape(OFFICE_NAME), small),
        Spacer(1, 2 * mm),
        Paragraph('Elektron müraciət qəbzi', title),
        Spacer(1, 1.5 * mm),
        Paragraph(_text(facts['title']), ParagraphStyle('subject', parent=base, fontSize=11, leading=15)),
        Spacer(1, 5 * mm),
        details,
        Paragraph('Təsvir', heading),
        Paragraph(_text(facts['description']), base),
        Paragraph('Gözlənilən nəticə', heading),
        Paragraph(_text(facts['expected_outcome']), base),
    ]
    if facts['response_note']:
        story += [Paragraph('Ofisin cavabı', heading), Paragraph(_text(facts['response_note']), base)]

    if facts['timeline']:
        timeline = Table(
            [[Paragraph('Tarix', label), Paragraph('Status', label), Paragraph('Qeyd', label)]]
            + [
                [Paragraph(when, small), Paragraph(escape(status), base), Paragraph(_text(note) if note else '', base)]
                for when, status, note in facts['timeline']
            ],
            colWidths=[32 * mm, 42 * mm, 104 * mm],
            repeatRows=1,
        )
        timeline.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LINEBELOW', (0, 0), (-1, -1), 0.4, line),
            ('BACKGROUND', (0, 0), (-1, 0), wash),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ]))
        story += [Paragraph('Tarixçə', heading), timeline]

    portal = getattr(settings, 'FRONTEND_PUBLIC_URL', '').rstrip('/')
    track = f' Cari vəziyyət: {portal}/portal/applications/{application.pk}' if portal else ''
    story += [
        Spacer(1, 8 * mm),
        Paragraph(
            escape(f'Bu qəbz {_local(timezone.now())} tarixində sistem tərəfindən yaradılıb.{track}'),
            small,
        ),
    ]

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f'{application.reference} — müraciət qəbzi', author=OFFICE_NAME, subject=application.title,
    )
    doc.build(story)
    return buffer.getvalue()
