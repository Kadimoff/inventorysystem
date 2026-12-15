from __future__ import annotations

import hashlib
import json
from decimal import Decimal

import strawberry
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from graphql import GraphQLError
from strawberry.types import Info

from warehouse.api_services import (
    build_product_detail_payload,
    build_product_maps,
    build_product_payload,
    execute_movement_with_idempotency,
    parse_limit_offset,
)
from warehouse.api_request_logs import build_request_log_queryset, serialize_request_logs
from warehouse.models import ApiIdempotencyKey, ApiRequestLog, DeviceAssignment, Notification, Product, Student, Team
from warehouse.models import TeamRequest
from warehouse.permissions import (
    API_PERMISSION_DEFINITIONS,
    WEB_SECTION_DEFINITIONS,
    can_access_section,
    can_api_read_audit,
    can_api_read_handover,
    can_api_read_notifications,
    can_api_read_products,
    can_api_read_teams,
    can_api_write_handover,
    can_api_write_movements,
    can_api_write_notifications,
    can_force_negative_stock,
    has_permission_key,
    role_flags,
    web_permission_key,
)
from warehouse.audit import create_notification
from warehouse.services import apply_movement, get_or_create_location, to_decimal
from warehouse.team_requests import (
    TeamRequestError,
    approve_team_request as approve_team_request_service,
    create_team_request as create_team_request_service,
    normalize_student_names,
    reject_team_request as reject_team_request_service,
)


def _request_from_info(info: Info):
    context = info.context
    if isinstance(context, dict):
        return context.get('request')
    request = getattr(context, 'request', None)
    if request is not None:
        return request
    return context


def _auth_user(info: Info):
    request = _request_from_info(info)
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        raise GraphQLError('Bu emeliyyat ucun daxil olmaq teleb olunur.')
    return request, user


def _qty(value):
    normalized = to_decimal(value, Decimal('0')).quantize(Decimal('0.001'))
    text = f'{normalized:f}'.rstrip('0').rstrip('.')
    return text or '0'


def _has_any_api_access(user):
    return any([
        can_api_read_products(user),
        can_api_write_movements(user),
        can_api_read_teams(user),
        can_api_read_handover(user),
        can_api_write_handover(user),
        can_api_read_notifications(user),
        can_api_write_notifications(user),
        can_api_read_audit(user),
    ])


def _idempotency_hash(payload):
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


@strawberry.type
class ApiMeta:
    version: str
    framework: str = 'graphql'
    limit: int | None = None
    offset: int | None = None
    total: int | None = None
    request_id: str | None = None


@strawberry.type
class ApiError:
    code: str
    message: str


@strawberry.type
class ProductNode:
    id: int
    sku: str
    inventory_code: str
    tracking_mode: str
    name: str
    unit: str
    price_azn: str
    stock_on_hand: str
    in_use: str
    defect: str
    registered_total: str


@strawberry.type
class ProductListResult:
    meta: ApiMeta
    items: list[ProductNode]


@strawberry.type
class ProductBalanceNode:
    location: str
    quantity: str


@strawberry.type
class ProductAssignmentNode:
    team: str
    quantity: str
    status: str


@strawberry.type
class ProductDetailNode:
    id: int
    sku: str
    inventory_code: str
    tracking_mode: str
    name: str
    unit: str
    price_azn: str
    stock_on_hand: str
    in_use: str
    defect: str
    registered_total: str
    balances: list[ProductBalanceNode]
    assignments: list[ProductAssignmentNode]


@strawberry.type
class ProductDetailResult:
    meta: ApiMeta
    item: ProductDetailNode


@strawberry.type
class CapabilityNode:
    key: str
    label: str
    allowed: bool


@strawberry.type
class CapabilityRoleNode:
    is_admin: bool
    is_operator: bool
    is_student: bool


@strawberry.type
class CapabilitiesResult:
    roles: CapabilityRoleNode
    api_permissions: list[CapabilityNode]
    web_sections: list[CapabilityNode]


@strawberry.type
class TeamNode:
    id: int
    name: str
    category: str
    description: str
    startup_names: str
    score_percent: int
    is_active: bool


@strawberry.type
class TeamListResult:
    meta: ApiMeta
    items: list[TeamNode]


@strawberry.type
class TeamCreateItem:
    id: int
    name: str
    startup_names: str
    description: str
    student_names: list[str]


@strawberry.type
class TeamCreateMutationResult:
    ok: bool
    http_status: int
    item: TeamCreateItem | None = None
    error: ApiError | None = None


@strawberry.type
class TeamRequestNode:
    id: int
    name: str
    startup_names: str
    description: str
    student_names: list[str]
    status: str
    requested_by: str
    reviewed_by: str
    review_note: str
    approved_team_id: int | None
    approved_team_name: str
    created_at: str
    reviewed_at: str | None


@strawberry.type
class TeamRequestListResult:
    meta: ApiMeta
    items: list[TeamRequestNode]


@strawberry.type
class TeamRequestMutationResult:
    ok: bool
    http_status: int
    item: TeamRequestNode | None = None
    error: ApiError | None = None


@strawberry.type
class HandoverAssignmentNode:
    id: int
    team_id: int
    team_name: str
    product_id: int | None
    product_name: str
    sku: str
    location: str
    quantity: str
    status: str
    note: str
    assigned_at: str
    returned_at: str | None


@strawberry.type
class HandoverAssignmentsResult:
    meta: ApiMeta
    items: list[HandoverAssignmentNode]


@strawberry.type
class NotificationNode:
    id: int
    message: str
    level: str
    is_read: bool
    product_id: int | None
    product_name: str
    created_at: str


@strawberry.type
class NotificationListResult:
    meta: ApiMeta
    items: list[NotificationNode]


@strawberry.type
class ApiRequestLogNode:
    id: int
    framework: str
    endpoint: str
    method: str
    request_id: str
    status_code: int
    duration_ms: int
    ip_address: str
    username: str
    created_at: str


@strawberry.type
class ApiRequestLogListResult:
    meta: ApiMeta
    items: list[ApiRequestLogNode]


@strawberry.type
class MovementItem:
    movement_id: int
    product_id: int
    location: str
    movement_type: str
    quantity: str
    balance_after: str
    created_at: str


@strawberry.type
class MovementMutationResult:
    ok: bool
    http_status: int
    meta: ApiMeta | None = None
    item: MovementItem | None = None
    error: ApiError | None = None


@strawberry.type
class MutationAck:
    ok: bool
    http_status: int
    count: int = 0
    error: ApiError | None = None


@strawberry.type
class HandoverReturnItem:
    assignment_id: int
    status: str
    quantity: str
    returned_qty: str
    returned_at: str | None


@strawberry.type
class HandoverReturnMutationResult:
    ok: bool
    http_status: int
    item: HandoverReturnItem | None = None
    error: ApiError | None = None


@strawberry.type
class HandoverCreateItem:
    assignment_id: int
    team_id: int
    team_name: str
    product_id: int
    product_name: str
    quantity: str
    status: str


@strawberry.type
class HandoverCreateMutationResult:
    ok: bool
    http_status: int
    items: list[HandoverCreateItem]
    error: ApiError | None = None


@strawberry.input
class MovementCreateInput:
    request_id: str
    product_id: int
    location: str = 'Əsas Anbar'
    movement_type: str = 'OUT'
    quantity: str | None = None
    delta: str | None = None
    note: str = ''


@strawberry.input
class NotificationsMarkReadInput:
    ids: list[int] | None = None


@strawberry.input
class HandoverReturnInput:
    assignment_id: int
    return_qty: str | None = None


@strawberry.input
class HandoverCreateItemInput:
    product_id: int
    quantity: str
    note: str = ''


@strawberry.input
class HandoverCreateInput:
    team_id: int
    request_id: str | None = None
    location: str = 'Əsas Anbar'
    note: str = ''
    items: list[HandoverCreateItemInput]


@strawberry.input
class TeamCreateInput:
    name: str
    startup_names: str = ''
    description: str = ''
    student_names: list[str] = strawberry.field(default_factory=list)


@strawberry.input
class TeamRequestCreateInput:
    name: str
    startup_names: str = ''
    description: str = ''
    student_names: list[str] = strawberry.field(default_factory=list)


@strawberry.input
class TeamRequestReviewInput:
    request_id: int
    decision: str
    review_note: str = ''


def _product_from_payload(payload) -> ProductNode:
    return ProductNode(
        id=payload['id'],
        sku=payload['sku'],
        inventory_code=payload['inventory_code'],
        tracking_mode=payload['tracking_mode'],
        name=payload['name'],
        unit=payload.get('unit') or '',
        price_azn=payload['price_azn'],
        stock_on_hand=payload['stock_on_hand'],
        in_use=payload['in_use'],
        defect=payload['defect'],
        registered_total=payload['registered_total'],
    )


def _product_detail_from_payload(payload) -> ProductDetailNode:
    return ProductDetailNode(
        id=payload['id'],
        sku=payload['sku'],
        inventory_code=payload['inventory_code'],
        tracking_mode=payload['tracking_mode'],
        name=payload['name'],
        unit=payload.get('unit') or '',
        price_azn=payload['price_azn'],
        stock_on_hand=payload['stock_on_hand'],
        in_use=payload['in_use'],
        defect=payload['defect'],
        registered_total=payload['registered_total'],
        balances=[
            ProductBalanceNode(location=row['location'], quantity=row['quantity'])
            for row in payload.get('balances', [])
        ],
        assignments=[
            ProductAssignmentNode(
                team=row['team'],
                quantity=row['quantity'],
                status=row['status'],
            )
            for row in payload.get('assignments', [])
        ],
    )


def _handover_item_to_payload(item: HandoverCreateItem) -> dict:
    return {
        'assignment_id': item.assignment_id,
        'team_id': item.team_id,
        'team_name': item.team_name,
        'product_id': item.product_id,
        'product_name': item.product_name,
        'quantity': item.quantity,
        'status': item.status,
    }


def _handover_items_from_payload(rows) -> list[HandoverCreateItem]:
    items = []
    for row in rows or []:
        items.append(
            HandoverCreateItem(
                assignment_id=int(row.get('assignment_id')),
                team_id=int(row.get('team_id')),
                team_name=str(row.get('team_name') or ''),
                product_id=int(row.get('product_id')),
                product_name=str(row.get('product_name') or ''),
                quantity=str(row.get('quantity') or '0'),
                status=str(row.get('status') or DeviceAssignment.Status.ACTIVE),
            )
        )
    return items


def _team_request_to_node(team_request: TeamRequest) -> TeamRequestNode:
    return TeamRequestNode(
        id=team_request.id,
        name=team_request.name,
        startup_names=team_request.startup_names or '',
        description=team_request.description or '',
        student_names=normalize_student_names(team_request.student_names),
        status=team_request.status,
        requested_by=team_request.requested_by.username if team_request.requested_by else '',
        reviewed_by=team_request.reviewed_by.username if team_request.reviewed_by else '',
        review_note=team_request.review_note or '',
        approved_team_id=team_request.approved_team_id,
        approved_team_name=team_request.approved_team.name if team_request.approved_team else '',
        created_at=team_request.created_at.isoformat() if team_request.created_at else '',
        reviewed_at=team_request.reviewed_at.isoformat() if team_request.reviewed_at else None,
    )


@strawberry.type
class Query:
    @strawberry.field
    def health(self, info: Info) -> ApiMeta:
        _, user = _auth_user(info)
        if not _has_any_api_access(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')
        return ApiMeta(version='v1')

    @strawberry.field
    def capabilities(self, info: Info) -> CapabilitiesResult:
        _, user = _auth_user(info)
        flags = role_flags(user)
        api_permissions = [
            CapabilityNode(
                key=key,
                label=label,
                allowed=has_permission_key(user, key),
            )
            for key, label in API_PERMISSION_DEFINITIONS
        ]
        web_sections = [
            CapabilityNode(
                key=web_permission_key(section),
                label=label,
                allowed=can_access_section(user, section),
            )
            for section, label in WEB_SECTION_DEFINITIONS
        ]
        return CapabilitiesResult(
            roles=CapabilityRoleNode(
                is_admin=bool(flags.get('is_admin', False)),
                is_operator=bool(flags.get('is_operator', False)),
                is_student=bool(flags.get('is_student', False)),
            ),
            api_permissions=api_permissions,
            web_sections=web_sections,
        )

    @strawberry.field
    def products(
        self,
        info: Info,
        q: str = '',
        limit: int = 50,
        offset: int = 0,
    ) -> ProductListResult:
        _, user = _auth_user(info)
        if not can_api_read_products(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')

        limit, offset = parse_limit_offset(limit, offset)
        query = (q or '').strip()
        qs = Product.objects.all().order_by('name')
        if query:
            qs = qs.filter(Q(name__icontains=query) | Q(sku__icontains=query))

        total = qs.count()
        products_qs = list(qs[offset: offset + limit])
        stock_map, in_use_map, defect_map = build_product_maps()
        items = [
            _product_from_payload(
                build_product_payload(product, stock_map, in_use_map, defect_map)
            )
            for product in products_qs
        ]
        return ProductListResult(
            meta=ApiMeta(version='v1', limit=limit, offset=offset, total=total),
            items=items,
        )

    @strawberry.field
    def product(self, info: Info, id: int) -> ProductDetailResult:
        _, user = _auth_user(info)
        if not can_api_read_products(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')
        product = Product.objects.filter(pk=id).first()
        if not product:
            raise GraphQLError('Mehsul tapilmadi.')
        payload = build_product_detail_payload(product)
        return ProductDetailResult(
            meta=ApiMeta(version='v1'),
            item=_product_detail_from_payload(payload),
        )

    @strawberry.field
    def teams(
        self,
        info: Info,
        q: str = '',
        limit: int = 50,
        offset: int = 0,
    ) -> TeamListResult:
        _, user = _auth_user(info)
        if not can_api_read_teams(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')

        limit, offset = parse_limit_offset(limit, offset)
        query = (q or '').strip()
        qs = Team.objects.select_related('category').order_by('name')
        if query:
            qs = qs.filter(Q(name__icontains=query) | Q(startup_names__icontains=query))
        total = qs.count()
        rows = list(qs[offset: offset + limit])
        items = [
            TeamNode(
                id=team.id,
                name=team.name,
                category=team.category.name if team.category else '',
                description=team.description or '',
                startup_names=team.startup_names or '',
                score_percent=team.score_percent or 0,
                is_active=team.is_active,
            )
            for team in rows
        ]
        return TeamListResult(
            meta=ApiMeta(version='v1', limit=limit, offset=offset, total=total),
            items=items,
        )

    @strawberry.field
    def team_requests(
        self,
        info: Info,
        status: str = 'PENDING',
        mine_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> TeamRequestListResult:
        _, user = _auth_user(info)
        if not can_api_read_teams(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')

        limit, offset = parse_limit_offset(limit, offset)
        status_value = (status or 'PENDING').strip().upper()
        status_map = {
            'ALL': None,
            'PENDING': TeamRequest.Status.PENDING,
            'APPROVED': TeamRequest.Status.APPROVED,
            'REJECTED': TeamRequest.Status.REJECTED,
        }
        if status_value not in status_map:
            raise GraphQLError('status dəyəri yanlışdır.')

        qs = TeamRequest.objects.select_related('requested_by', 'reviewed_by', 'approved_team').order_by('-created_at')
        is_admin = bool(role_flags(user).get('is_admin', False))
        if is_admin:
            if mine_only:
                qs = qs.filter(requested_by=user)
        else:
            qs = qs.filter(requested_by=user)

        status_filter = status_map[status_value]
        if status_filter:
            qs = qs.filter(status=status_filter)

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        items = [_team_request_to_node(row) for row in rows]
        return TeamRequestListResult(
            meta=ApiMeta(version='v1', limit=limit, offset=offset, total=total),
            items=items,
        )

    @strawberry.field
    def handover_assignments(
        self,
        info: Info,
        status: str = 'ALL',
        team_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> HandoverAssignmentsResult:
        _, user = _auth_user(info)
        if not can_api_read_handover(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')

        limit, offset = parse_limit_offset(limit, offset)
        status_value = (status or 'ALL').strip().upper()
        status_map = {
            'ALL': None,
            'ACTIVE': DeviceAssignment.Status.ACTIVE,
            'PARTIAL': DeviceAssignment.Status.PARTIAL,
            'RETURNED': DeviceAssignment.Status.RETURNED,
            'DAMAGED': DeviceAssignment.Status.DAMAGED,
        }
        if status_value not in status_map:
            raise GraphQLError('status dəyəri yanlışdır.')

        qs = DeviceAssignment.objects.select_related('team', 'location', 'product').order_by('-assigned_at')
        if team_id is not None:
            qs = qs.filter(team_id=team_id)
        status_filter = status_map[status_value]
        if status_filter:
            qs = qs.filter(status=status_filter)

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        items = [
            HandoverAssignmentNode(
                id=assignment.id,
                team_id=assignment.team_id,
                team_name=assignment.team.name if assignment.team else '-',
                product_id=assignment.product_id,
                product_name=assignment.product_name or '',
                sku=assignment.sku or '',
                location=assignment.location.name if assignment.location else 'Əsas Anbar',
                quantity=_qty(assignment.quantity),
                status=assignment.status,
                note=assignment.note or '',
                assigned_at=assignment.assigned_at.isoformat() if assignment.assigned_at else '',
                returned_at=assignment.returned_at.isoformat() if assignment.returned_at else None,
            )
            for assignment in rows
        ]
        return HandoverAssignmentsResult(
            meta=ApiMeta(version='v1', limit=limit, offset=offset, total=total),
            items=items,
        )

    @strawberry.field
    def notifications(
        self,
        info: Info,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> NotificationListResult:
        _, user = _auth_user(info)
        if not can_api_read_notifications(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')

        limit, offset = parse_limit_offset(limit, offset)
        qs = Notification.objects.select_related('product').order_by('-created_at')
        if unread_only:
            qs = qs.filter(is_read=False)
        total = qs.count()
        rows = list(qs[offset: offset + limit])
        items = [
            NotificationNode(
                id=notification.id,
                message=notification.message,
                level=notification.level,
                is_read=notification.is_read,
                product_id=notification.product_id,
                product_name=notification.product.name if notification.product else '',
                created_at=notification.created_at.isoformat(),
            )
            for notification in rows
        ]
        return NotificationListResult(
            meta=ApiMeta(version='v1', limit=limit, offset=offset, total=total),
            items=items,
        )

    @strawberry.field
    def api_request_logs(
        self,
        info: Info,
        request_id: str = '',
        framework: str = '',
        endpoint: str = '',
        status_code: int | None = None,
        created_from: str = '',
        created_to: str = '',
        order: str = 'desc',
        limit: int = 50,
        offset: int = 0,
    ) -> ApiRequestLogListResult:
        _, user = _auth_user(info)
        if not can_api_read_audit(user):
            raise GraphQLError('Bu emeliyyat ucun icaze yoxdur.')

        limit, offset = parse_limit_offset(limit, offset)
        try:
            qs = build_request_log_queryset(
                request_id=request_id,
                framework=framework,
                endpoint=endpoint,
                status_code=status_code,
                created_from=created_from,
                created_to=created_to,
                order=order,
            )
        except ValueError as exc:
            raise GraphQLError(str(exc))

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        items = [
            ApiRequestLogNode(
                id=row['id'],
                framework=row['framework'],
                endpoint=row['endpoint'],
                method=row['method'],
                request_id=row['request_id'],
                status_code=row['status_code'],
                duration_ms=row['duration_ms'],
                ip_address=row['ip_address'],
                username=row['username'],
                created_at=row['created_at'],
            )
            for row in serialize_request_logs(rows)
        ]
        return ApiRequestLogListResult(
            meta=ApiMeta(version='v1', limit=limit, offset=offset, total=total),
            items=items,
        )


@strawberry.type
class Mutation:
    @strawberry.mutation
    def create_team_request(
        self,
        info: Info,
        input: TeamRequestCreateInput,
    ) -> TeamRequestMutationResult:
        _, user = _auth_user(info)
        if not can_api_read_teams(user):
            return TeamRequestMutationResult(
                ok=False,
                http_status=403,
                error=ApiError(
                    code='permission_denied',
                    message='Bu emeliyyat ucun icaze yoxdur.',
                ),
            )

        try:
            team_request = create_team_request_service(
                name=input.name,
                startup_names=input.startup_names,
                description=input.description,
                student_names=input.student_names,
                requested_by=user,
            )
        except TeamRequestError as exc:
            return TeamRequestMutationResult(
                ok=False,
                http_status=400,
                error=ApiError(
                    code='validation_error',
                    message=str(exc),
                ),
            )

        return TeamRequestMutationResult(
            ok=True,
            http_status=201,
            item=_team_request_to_node(team_request),
        )

    @strawberry.mutation
    def review_team_request(
        self,
        info: Info,
        input: TeamRequestReviewInput,
    ) -> TeamRequestMutationResult:
        _, user = _auth_user(info)
        if not bool(role_flags(user).get('is_admin', False)):
            return TeamRequestMutationResult(
                ok=False,
                http_status=403,
                error=ApiError(
                    code='permission_denied',
                    message='Bu emeliyyat ucun icaze yoxdur.',
                ),
            )

        team_request = TeamRequest.objects.select_related('requested_by', 'reviewed_by', 'approved_team').filter(
            pk=input.request_id
        ).first()
        if not team_request:
            return TeamRequestMutationResult(
                ok=False,
                http_status=404,
                error=ApiError(code='not_found', message='Sorğu tapılmadı.'),
            )

        decision = (input.decision or '').strip().upper()
        review_note = (input.review_note or '').strip()
        if decision not in {'APPROVE', 'REJECT'}:
            return TeamRequestMutationResult(
                ok=False,
                http_status=400,
                error=ApiError(code='validation_error', message='decision dəyəri yanlışdır.'),
            )

        try:
            if decision == 'APPROVE':
                team_request, _ = approve_team_request_service(
                    team_request=team_request,
                    reviewed_by=user,
                    review_note=review_note,
                )
            else:
                team_request = reject_team_request_service(
                    team_request=team_request,
                    reviewed_by=user,
                    review_note=review_note,
                )
        except TeamRequestError as exc:
            return TeamRequestMutationResult(
                ok=False,
                http_status=400,
                error=ApiError(code='validation_error', message=str(exc)),
            )

        team_request = TeamRequest.objects.select_related('requested_by', 'reviewed_by', 'approved_team').get(
            pk=team_request.pk
        )
        return TeamRequestMutationResult(
            ok=True,
            http_status=200,
            item=_team_request_to_node(team_request),
        )

    @strawberry.mutation
    def create_team(
        self,
        info: Info,
        input: TeamCreateInput,
    ) -> TeamCreateMutationResult:
        _, user = _auth_user(info)
        if not bool(role_flags(user).get('is_admin', False)):
            return TeamCreateMutationResult(
                ok=False,
                http_status=403,
                error=ApiError(
                    code='permission_denied',
                    message='Bu emeliyyat ucun icaze yoxdur.',
                ),
            )

        team_name = (input.name or '').strip()
        if not team_name:
            return TeamCreateMutationResult(
                ok=False,
                http_status=400,
                error=ApiError(code='validation_error', message='Komanda adı boş ola bilməz.'),
            )

        startup_names = (input.startup_names or '').strip()
        description = (input.description or '').strip()
        normalized_student_names = normalize_student_names(input.student_names)

        if Team.objects.filter(name__iexact=team_name).exists():
            return TeamCreateMutationResult(
                ok=False,
                http_status=409,
                error=ApiError(
                    code='validation_error',
                    message='Bu adda komanda artıq mövcuddur.',
                ),
            )

        try:
            with transaction.atomic():
                team = Team.objects.create(
                    name=team_name,
                    startup_names=startup_names,
                    description=description,
                )
                for full_name in normalized_student_names:
                    student = Student.objects.filter(full_name__iexact=full_name).order_by('id').first()
                    if student:
                        if student.team_id != team.id:
                            student.team = team
                            student.save(update_fields=['team'])
                    else:
                        Student.objects.create(
                            full_name=full_name,
                            team=team,
                            is_active=True,
                        )
        except IntegrityError:
            return TeamCreateMutationResult(
                ok=False,
                http_status=409,
                error=ApiError(
                    code='validation_error',
                    message='Bu adda komanda artıq mövcuddur.',
                ),
            )

        return TeamCreateMutationResult(
            ok=True,
            http_status=201,
            item=TeamCreateItem(
                id=team.id,
                name=team.name,
                startup_names=team.startup_names or '',
                description=team.description or '',
                student_names=normalized_student_names,
            ),
        )

    @strawberry.mutation
    def create_movement(
        self,
        info: Info,
        input: MovementCreateInput,
    ) -> MovementMutationResult:
        request, user = _auth_user(info)
        if not can_api_write_movements(user):
            return MovementMutationResult(
                ok=False,
                http_status=403,
                error=ApiError(
                    code='permission_denied',
                    message='Bu emeliyyat ucun icaze yoxdur.',
                ),
            )

        request_id = (input.request_id or '').strip()
        if not request_id:
            request_id = (request.headers.get('X-Request-ID') or '').strip()
        payload = {
            'request_id': request_id,
            'product_id': input.product_id,
            'location': input.location,
            'movement_type': input.movement_type,
            'quantity': input.quantity,
            'delta': input.delta,
            'note': input.note,
        }
        ok, status_code, body = execute_movement_with_idempotency(
            payload=payload,
            user=user,
            endpoint='api.v1.graphql.movements.create',
        )
        if not ok:
            return MovementMutationResult(
                ok=False,
                http_status=status_code,
                error=ApiError(
                    code=body.get('code', 'validation_error'),
                    message=body.get('message', 'Xeta'),
                ),
            )

        item = body.get('item') or {}
        meta = body.get('meta') or {}
        return MovementMutationResult(
            ok=True,
            http_status=status_code,
            meta=ApiMeta(
                version=meta.get('version', 'v1'),
                request_id=meta.get('request_id'),
            ),
            item=MovementItem(
                movement_id=item.get('movement_id'),
                product_id=item.get('product_id'),
                location=item.get('location'),
                movement_type=item.get('movement_type'),
                quantity=item.get('quantity'),
                balance_after=item.get('balance_after'),
                created_at=item.get('created_at'),
            ),
        )

    @strawberry.mutation
    def mark_notifications_read(
        self,
        info: Info,
        input: NotificationsMarkReadInput | None = None,
    ) -> MutationAck:
        _, user = _auth_user(info)
        if not can_api_write_notifications(user):
            return MutationAck(
                ok=False,
                http_status=403,
                error=ApiError(
                    code='permission_denied',
                    message='Bu emeliyyat ucun icaze yoxdur.',
                ),
            )

        ids = []
        if input and input.ids:
            ids = [int(v) for v in input.ids if v is not None]
        if ids:
            count = Notification.objects.filter(id__in=ids).update(is_read=True)
        else:
            count = Notification.objects.filter(is_read=False).update(is_read=True)
        return MutationAck(ok=True, http_status=200, count=count)

    @strawberry.mutation
    def handover_return(
        self,
        info: Info,
        input: HandoverReturnInput,
    ) -> HandoverReturnMutationResult:
        _, user = _auth_user(info)
        if not can_api_write_handover(user):
            return HandoverReturnMutationResult(
                ok=False,
                http_status=403,
                error=ApiError(
                    code='permission_denied',
                    message='Bu emeliyyat ucun icaze yoxdur.',
                ),
            )

        assignment = DeviceAssignment.objects.select_related('location').filter(pk=input.assignment_id).first()
        if not assignment:
            return HandoverReturnMutationResult(
                ok=False,
                http_status=404,
                error=ApiError(code='not_found', message='Təhvil qeydi tapılmadı.'),
            )
        if assignment.status == DeviceAssignment.Status.RETURNED:
            return HandoverReturnMutationResult(
                ok=True,
                http_status=200,
                item=HandoverReturnItem(
                    assignment_id=assignment.id,
                    status=assignment.status,
                    quantity=_qty(assignment.quantity),
                    returned_qty='0',
                    returned_at=assignment.returned_at.isoformat() if assignment.returned_at else None,
                ),
            )

        product = Product.objects.filter(pk=assignment.product_id).first()
        if not product:
            return HandoverReturnMutationResult(
                ok=False,
                http_status=404,
                error=ApiError(code='not_found', message='Məhsul tapılmadı.'),
            )

        raw_return_qty = (input.return_qty or '').strip() if input.return_qty is not None else ''
        return_qty = None
        if raw_return_qty:
            return_qty = to_decimal(raw_return_qty, None)
            if return_qty is None:
                return HandoverReturnMutationResult(
                    ok=False,
                    http_status=400,
                    error=ApiError(code='validation_error', message='return_qty yanlışdır.'),
                )

        try:
            with transaction.atomic():
                original_qty = to_decimal(assignment.quantity, Decimal('0'))
                qty_to_return = return_qty if return_qty is not None else original_qty
                qty_to_return = to_decimal(qty_to_return, Decimal('0'))
                if qty_to_return <= 0:
                    raise ValueError('Qayıdan miqdar 0-dan böyük olmalıdır.')
                if qty_to_return != qty_to_return.to_integral_value():
                    raise ValueError('Qayıdan miqdar tam ədəd olmalıdır.')
                if qty_to_return > original_qty:
                    raise ValueError('Qayıdan miqdar təhvil miqdarından çox ola bilməz.')

                remaining = original_qty - qty_to_return
                if remaining <= 0:
                    assignment.returned_at = timezone.now()
                    assignment.status = DeviceAssignment.Status.RETURNED
                    assignment.quantity = original_qty
                else:
                    assignment.returned_at = None
                    assignment.status = DeviceAssignment.Status.PARTIAL
                    assignment.quantity = remaining
                assignment.save(update_fields=['returned_at', 'status', 'quantity'])

                if qty_to_return != 0:
                    location = assignment.location or get_or_create_location('Əsas Anbar')
                    apply_movement(
                        product=product,
                        location=location,
                        delta=abs(qty_to_return),
                        movement_type='IN',
                        user=user,
                        note='Geri qaytarıldı',
                        allow_negative=can_force_negative_stock(user),
                    )
        except Exception as exc:
            return HandoverReturnMutationResult(
                ok=False,
                http_status=400,
                error=ApiError(code='validation_error', message=str(exc)),
            )

        return HandoverReturnMutationResult(
            ok=True,
            http_status=200,
            item=HandoverReturnItem(
                assignment_id=assignment.id,
                status=assignment.status,
                quantity=_qty(assignment.quantity),
                returned_qty=_qty(qty_to_return),
                returned_at=assignment.returned_at.isoformat() if assignment.returned_at else None,
            ),
        )

    @strawberry.mutation
    def create_handover(
        self,
        info: Info,
        input: HandoverCreateInput,
    ) -> HandoverCreateMutationResult:
        request, user = _auth_user(info)
        if not can_api_write_handover(user):
            return HandoverCreateMutationResult(
                ok=False,
                http_status=403,
                items=[],
                error=ApiError(
                    code='permission_denied',
                    message='Bu emeliyyat ucun icaze yoxdur.',
                ),
            )

        if not input.items:
            return HandoverCreateMutationResult(
                ok=False,
                http_status=400,
                items=[],
                error=ApiError(code='validation_error', message='Ən az bir məhsul daxil edilməlidir.'),
            )

        normalized_items = []
        for row in input.items:
            quantity = to_decimal(row.quantity, None)
            if quantity is None or quantity <= 0:
                return HandoverCreateMutationResult(
                    ok=False,
                    http_status=400,
                    items=[],
                    error=ApiError(
                        code='validation_error',
                        message=f'Məhsul #{row.product_id} üçün miqdar 0-dan böyük olmalıdır.',
                    ),
                )
            if quantity != quantity.to_integral_value():
                return HandoverCreateMutationResult(
                    ok=False,
                    http_status=400,
                    items=[],
                    error=ApiError(
                        code='validation_error',
                        message=f'Məhsul #{row.product_id} üçün miqdar tam ədəd olmalıdır.',
                    ),
                )
            normalized_items.append(
                {
                    'product_id': int(row.product_id),
                    'quantity': quantity,
                    'note': (row.note or '').strip(),
                }
            )

        team = Team.objects.filter(pk=input.team_id, is_active=True).first()
        if not team:
            return HandoverCreateMutationResult(
                ok=False,
                http_status=404,
                items=[],
                error=ApiError(code='not_found', message='Aktiv komanda tapılmadı.'),
            )
        location = get_or_create_location((input.location or 'Əsas Anbar').strip())
        header_note = (input.note or '').strip()
        request_id = (input.request_id or '').strip()
        if not request_id:
            request_id = (request.headers.get('X-Request-ID') or '').strip()
        endpoint = 'api.v1.graphql.handover.create'
        request_hash = None
        if request_id:
            request_payload = {
                'team_id': int(team.id),
                'location': location.name,
                'note': header_note,
                'items': [
                    {
                        'product_id': int(row['product_id']),
                        'quantity': _qty(row['quantity']),
                        'note': row['note'],
                    }
                    for row in normalized_items
                ],
            }
            request_hash = _idempotency_hash(request_payload)
            existing = ApiIdempotencyKey.objects.filter(key=request_id, endpoint=endpoint).first()
            if existing:
                if existing.request_hash != request_hash:
                    return HandoverCreateMutationResult(
                        ok=False,
                        http_status=409,
                        items=[],
                        error=ApiError(
                            code='idempotency_conflict',
                            message='Bu request_id başqa payload ilə artıq istifadə olunub.',
                        ),
                    )
                cached_items = _handover_items_from_payload((existing.response_body or {}).get('items') or [])
                return HandoverCreateMutationResult(
                    ok=True,
                    http_status=existing.response_status,
                    items=cached_items,
                )

        created_items = []

        try:
            with transaction.atomic():
                for row in normalized_items:
                    product = Product.objects.filter(pk=row['product_id']).first()
                    if not product:
                        raise ValueError(f'Məhsul tapılmadı: {row["product_id"]}')

                    quantity = row['quantity']
                    note = row['note'] or header_note
                    assignment = DeviceAssignment.objects.create(
                        team=team,
                        product=product,
                        product_name=product.name,
                        sku=product.sku,
                        location=location,
                        quantity=quantity,
                        note=note,
                        created_by=user,
                        status=DeviceAssignment.Status.ACTIVE,
                    )

                    apply_movement(
                        product=product,
                        location=location,
                        delta=-abs(quantity),
                        movement_type='OUT',
                        user=user,
                        note='Təhvil verildi',
                        allow_negative=can_force_negative_stock(user),
                    )
                    create_notification(
                        f'Komandaya təhvil verildi: {product.name} -> {team.name} ({quantity})',
                        level='INFO',
                        product=product,
                    )
                    created_items.append(
                        HandoverCreateItem(
                            assignment_id=assignment.id,
                            team_id=team.id,
                            team_name=team.name,
                            product_id=product.id,
                            product_name=product.name,
                            quantity=_qty(quantity),
                            status=assignment.status,
                        )
                    )
        except Exception as exc:
            return HandoverCreateMutationResult(
                ok=False,
                http_status=400,
                items=[],
                error=ApiError(code='validation_error', message=str(exc)),
            )

        if request_id and request_hash:
            response_payload = {
                'ok': True,
                'items': [_handover_item_to_payload(item) for item in created_items],
            }
            try:
                ApiIdempotencyKey.objects.create(
                    key=request_id,
                    endpoint=endpoint,
                    request_hash=request_hash,
                    response_status=200,
                    response_body=response_payload,
                    created_by=user,
                )
            except IntegrityError:
                existing = ApiIdempotencyKey.objects.filter(key=request_id, endpoint=endpoint).first()
                if existing and existing.request_hash == request_hash:
                    return HandoverCreateMutationResult(
                        ok=True,
                        http_status=existing.response_status,
                        items=_handover_items_from_payload((existing.response_body or {}).get('items') or []),
                    )
                return HandoverCreateMutationResult(
                    ok=False,
                    http_status=409,
                    items=[],
                    error=ApiError(
                        code='idempotency_conflict',
                        message='Bu request_id başqa payload ilə artıq istifadə olunub.',
                    ),
                )

        return HandoverCreateMutationResult(
            ok=True,
            http_status=200,
            items=created_items,
        )


schema = strawberry.Schema(query=Query, mutation=Mutation)
