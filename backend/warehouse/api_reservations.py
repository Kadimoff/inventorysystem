"""API v2 endpoints for space/equipment reservations (SRS faza 1).

Public: centers, their catalog, the email code for people without an account,
the reservation form and the personal tracking link. A logged-in, approved
student sends the same form without the email code.
"""

from django.db import transaction
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.authentication import JWTAuthentication

from . import reservations
from . import student_applications as application_service
from .api_errors import error_response
from .client_ip import client_ip
from .models import Center, ReservationDetails, Student
from rest_framework.response import Response


def _ok(data=None, *, status=200):
    return Response({'data': data}, status=status)


def _error(exc):
    return error_response(exc.code, exc.message, status=exc.status, fields=exc.fields or None)


def _approved_student(user):
    if not user or not user.is_authenticated or user.is_staff or user.is_superuser:
        return None
    try:
        student = user.student_profile
    except Student.DoesNotExist:
        return None
    return student if student.account_status == Student.AccountStatus.APPROVED else None


def _choices(choices):
    return [{'value': value, 'label': label} for value, label in choices]


def _center_payload(center):
    return {
        'slug': center.slug,
        'name': center.name,
        'short_name': center.short_name,
        'description': center.description,
        'address': center.address,
        'room': center.room,
        'contact_email': center.contact_email,
        'contact_phone': center.contact_phone,
        'working_hours': center.working_hours,
    }


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def centers(request):
    return _ok({
        'centers': [_center_payload(center) for center in reservations.active_centers()],
        'options': {
            'modes': _choices(ReservationDetails.Mode.choices),
            'purposes': _choices(ReservationDetails.Purpose.choices),
            'participant_categories': _choices(ReservationDetails.ParticipantCategory.choices),
            'experience': _choices(ReservationDetails.Experience.choices),
            'support_needs': _choices(ReservationDetails.Support.choices),
            'consent_version': reservations.consent_version(),
        },
    })


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def center_resources(request, slug):
    center = Center.objects.filter(slug=slug, is_active=True).select_related('location').first()
    if not center:
        return error_response('not_found', 'Məkan tapılmadı.', status=404)
    return _ok({'center': _center_payload(center), **reservations.catalog(center)})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def email_code_request(request):
    try:
        challenge, otp, sent = reservations.request_email_code(
            request.data.get('email') if isinstance(request.data, dict) else '',
            ip_address=client_ip(request),
        )
    except reservations.ReservationError as exc:
        return _error(exc)
    from django.conf import settings

    if not sent and not settings.DEBUG:
        challenge.delete()
        return error_response('email_send_failed', 'Təsdiq kodu göndərilmədi. Bir az sonra yenidən cəhd edin.', status=503)
    payload = {'challenge_id': challenge.pk, 'expires_at': challenge.expires_at.isoformat()}
    if settings.DEBUG:
        payload['debug_otp'] = otp
    return _ok(payload, status=201)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def email_code_verify(request):
    data = request.data if isinstance(request.data, dict) else {}
    try:
        token = reservations.verify_email_code(data.get('challenge_id'), data.get('otp'))
    except reservations.ReservationError as exc:
        return _error(exc)
    return _ok({'verification_token': token, 'expires_in': reservations.verification_max_age()})


@api_view(['POST'])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def create(request):
    data = request.data if isinstance(request.data, dict) else None
    student = _approved_student(request.user)
    try:
        application, raw_token = reservations.create_reservation(
            data,
            student=student,
            user=request.user if student else None,
            verification_token=(data or {}).get('verification_token'),
            request=request,
        )
    except reservations.ReservationError as exc:
        return _error(exc)
    return _ok({
        'id': application.pk,
        'reference': application.reference,
        'status': application.status,
        'status_label': application_service.status_label(application.status),
        'next_step': reservations.next_step(application),
        'tracking_token': raw_token,
        'portal': bool(student),
    }, status=201)


def _tracked(token, *, for_update=False):
    application, expired = reservations.application_for_token(token, for_update=for_update)
    if expired:
        return None, error_response(
            'tracking_expired', 'İzləmə linkinin müddəti bitib. Saytdan yeni link istəyin.', status=410,
        )
    if not application:
        return None, error_response('not_found', 'Müraciət tapılmadı.', status=404)
    return application, None


@api_view(['GET', 'PATCH'])
@authentication_classes([])
@permission_classes([AllowAny])
def track(request, token):
    if request.method == 'PATCH':
        with transaction.atomic():
            application, error = _tracked(token, for_update=True)
            if error:
                return error
            try:
                reservations.applicant_update(application, request.data, request=request)
            except reservations.ReservationError as exc:
                return _error(exc)
    application, error = _tracked(token)
    if error:
        return error
    return _ok(reservations.serialize_tracking(application))


def _transition(request, token, action):
    with transaction.atomic():
        application, error = _tracked(token, for_update=True)
        if error:
            return error
        try:
            if action == 'submit':
                application_service.student_submit(application, actor=None, request=request)
            else:
                note = str((request.data or {}).get('note', '') if isinstance(request.data, dict) else '').strip()[:1000]
                application_service.student_withdraw(application, actor=None, note=note, request=request)
        except application_service.ApplicationTransitionError as exc:
            return error_response('invalid_transition', str(exc), status=409)
    application, error = _tracked(token)
    return error or _ok(reservations.serialize_tracking(application))


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def track_submit(request, token):
    return _transition(request, token, 'submit')


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def track_withdraw(request, token):
    return _transition(request, token, 'withdraw')


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def track_resend(request):
    data = request.data if isinstance(request.data, dict) else {}
    reservations.resend_tracking_link(data.get('email'), data.get('reference'))
    # The same answer whether or not the pair exists: the endpoint must not reveal applications.
    return _ok({'sent': True}, status=202)

