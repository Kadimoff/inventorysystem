from django.http import HttpResponse
from django.db.models import Q
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .api_bootstrap import build_bootstrap_payload
from .api_services import (
    build_product_detail_payload,
    build_product_maps,
    build_product_payload,
    can_api_read,
    can_api_write,
    execute_movement_with_idempotency,
    parse_limit_offset,
)
from .api_request_logs import (
    build_request_log_queryset,
    render_request_logs_csv,
    serialize_request_logs,
)
from .drf_serializers import MovementCreateSerializer
from .models import Product
from .permissions import can_api_read_audit


def _api_error(message, http_status=status.HTTP_400_BAD_REQUEST, code='validation_error'):
    return Response({'ok': False, 'error': {'code': code, 'message': message}}, status=http_status)


class RoleGuard:
    @staticmethod
    def can_read(user):
        return can_api_read(user)

    @staticmethod
    def can_write(user):
        return can_api_write(user)

    @staticmethod
    def can_read_audit(user):
        return can_api_read_audit(user)


class HealthAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not RoleGuard.can_read(request.user):
            return _api_error('Bu əməliyyat üçün icazə yoxdur.', http_status=403, code='permission_denied')
        return Response({'ok': True, 'meta': {'version': 'v1', 'framework': 'drf'}}, status=200)


class BootstrapAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        payload = build_bootstrap_payload(request=request, user=request.user, framework='drf')
        return Response({'ok': True, **payload}, status=200)


class ProductListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not RoleGuard.can_read(request.user):
            return _api_error('Bu əməliyyat üçün icazə yoxdur.', http_status=403, code='permission_denied')

        q = (request.query_params.get('q') or '').strip()
        limit, offset = parse_limit_offset(request.query_params.get('limit'), request.query_params.get('offset'))

        qs = Product.objects.all().order_by('name')
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q))
        total = qs.count()
        products_qs = list(qs[offset: offset + limit])
        stock_map, in_use_map, defect_map = build_product_maps()
        items = [build_product_payload(p, stock_map, in_use_map, defect_map) for p in products_qs]
        return Response({
            'ok': True,
            'meta': {'version': 'v1', 'framework': 'drf', 'limit': limit, 'offset': offset, 'total': total},
            'items': items,
        })


class ProductDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        if not RoleGuard.can_read(request.user):
            return _api_error('Bu əməliyyat üçün icazə yoxdur.', http_status=403, code='permission_denied')

        product = get_object_or_404(Product, pk=pk)
        item = build_product_detail_payload(product)
        return Response({
            'ok': True,
            'meta': {'version': 'v1', 'framework': 'drf'},
            'item': item,
        })


class MovementCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not RoleGuard.can_write(request.user):
            return _api_error('Bu əməliyyat üçün icazə yoxdur.', http_status=403, code='permission_denied')

        serializer = MovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=False)
        if serializer.errors:
            return Response({'ok': False, 'error': {'code': 'validation_error', 'message': serializer.errors}}, status=400)
        data = serializer.validated_data

        ok, status_code, body = execute_movement_with_idempotency(
            payload=data,
            user=request.user,
            endpoint='api.v1.drf.movements.create',
        )
        if ok:
            body = dict(body)
            meta = dict(body.get('meta') or {})
            meta['framework'] = 'drf'
            body['meta'] = meta
            return Response(body, status=status_code)
        return _api_error(body.get('message', 'Xəta'), http_status=status_code, code=body.get('code', 'validation_error'))


class ApiRequestLogListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not RoleGuard.can_read_audit(request.user):
            return _api_error('Bu əməliyyat üçün icazə yoxdur.', http_status=403, code='permission_denied')

        limit, offset = parse_limit_offset(request.query_params.get('limit'), request.query_params.get('offset'))
        try:
            qs = build_request_log_queryset(
                request_id=request.query_params.get('request_id'),
                framework=request.query_params.get('framework'),
                endpoint=request.query_params.get('endpoint'),
                status_code=request.query_params.get('status_code'),
                created_from=request.query_params.get('created_from'),
                created_to=request.query_params.get('created_to'),
                order=request.query_params.get('order'),
            )
        except ValueError as exc:
            return _api_error(str(exc), http_status=400, code='validation_error')

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        export_format = (request.query_params.get('export') or request.query_params.get('format') or '').strip().lower()
        if export_format == 'csv':
            csv_text = render_request_logs_csv(rows)
            response = HttpResponse(csv_text, content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = 'attachment; filename="api_request_logs_drf.csv"'
            return response

        items = serialize_request_logs(rows)
        return Response({
            'ok': True,
            'meta': {'version': 'v1', 'framework': 'drf', 'limit': limit, 'offset': offset, 'total': total},
            'items': items,
        })
