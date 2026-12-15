from django.contrib import admin
from .models import (
    Category,
    NewsCategory,
    NewsItem,
    HomeSpotlight,
    MediaAsset,
    Product,
    Location,
    InventoryBalance,
    StockMovement,
    Team,
    TeamCategory,
    Student,
    StudentRole,
    Skill,
    StudentSkill,
    Idea,
    DeviceAssignment,
    ProductDeletionLog,
    MovementArchive,
    AuditLog,
    Notification,
    ApiIdempotencyKey,
    ApiRequestLog,
    RegistrationRequest,
    LoginOtpChallenge,
    TeamRequest,
    ProductRequest,
    ProductRequestItem,
    RolePermissionRule,
    ImportMapping,
    Supplier,
    Purchase,
    TeamMembership,
    IdeaStageHistory,
    IncubationProgram,
    ProgramEnrollment,
    ProgramApplication,
    PasswordResetChallenge,
    StudentApplication,
    StudentApplicationEvent,
)
from . import student_applications as application_service


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent')
    search_fields = ('name',)


@admin.register(NewsCategory)
class NewsCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'color_hex', 'updated_at')
    search_fields = ('name', 'slug')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(NewsItem)
class NewsItemAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'content_type',
        'category',
        'side',
        'priority',
        'event_date',
        'is_published',
        'published_at',
        'updated_at',
    )
    list_filter = ('content_type', 'is_published', 'side', 'category')
    search_fields = (
        'title', 'summary', 'content', 'slug', 'seo_title', 'seo_description',
        'seo_keywords', 'event_location', 'event_status',
    )
    readonly_fields = ('created_at', 'updated_at')


@admin.register(HomeSpotlight)
class HomeSpotlightAdmin(admin.ModelAdmin):
    list_display = ('title', 'is_active', 'updated_at', 'updated_by')
    list_filter = ('is_active',)
    search_fields = ('title', 'summary', 'content')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'media_type', 'is_active', 'uploaded_by', 'created_at')
    list_filter = ('media_type', 'is_active')
    search_fields = ('title', 'alt_text', 'caption')
    readonly_fields = ('created_at', 'updated_at')


class InventoryBalanceInline(admin.TabularInline):
    model = InventoryBalance
    extra = 0
    readonly_fields = ('updated_at',)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('inventory_number', 'sku', 'name', 'tracking_mode', 'category', 'unit', 'price', 'min_stock', 'is_active', 'image')
    search_fields = ('=inventory_number', 'sku', 'name')
    list_filter = ('tracking_mode', 'category', 'is_active')
    readonly_fields = ('inventory_number',)
    inlines = [InventoryBalanceInline]


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(InventoryBalance)
class InventoryBalanceAdmin(admin.ModelAdmin):
    list_display = ('product', 'location', 'quantity', 'updated_at')
    search_fields = ('product__sku', 'product__name', 'location__name')
    list_filter = ('location',)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'product', 'location', 'movement_type', 'quantity', 'created_by')
    search_fields = ('product__sku', 'product__name', 'location__name')
    list_filter = ('movement_type', 'location')
    date_hierarchy = 'created_at'


class StudentSkillInline(admin.TabularInline):
    model = StudentSkill
    extra = 0


class TeamMembershipInline(admin.TabularInline):
    model = TeamMembership
    extra = 0


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ('name', 'startup_names', 'category', 'score_percent', 'is_active', 'color_hex', 'created_at')
    search_fields = ('name',)


@admin.register(TeamCategory)
class TeamCategoryAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'team', 'email', 'phone', 'is_active')
    search_fields = ('full_name', 'email', 'phone')
    list_filter = ('team', 'is_active')
    inlines = [StudentSkillInline, TeamMembershipInline]


@admin.register(StudentRole)
class StudentRoleAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(Idea)
class IdeaAdmin(admin.ModelAdmin):
    list_display = ('title', 'team', 'status', 'tags', 'created_at')
    list_filter = ('status', 'team')
    search_fields = ('title', 'tags')


@admin.register(DeviceAssignment)
class DeviceAssignmentAdmin(admin.ModelAdmin):
    list_display = ('product_name', 'team', 'quantity', 'status', 'assigned_at', 'returned_at')
    list_filter = ('team', 'status')
    search_fields = ('product_name', 'sku')


@admin.register(ProductDeletionLog)
class ProductDeletionLogAdmin(admin.ModelAdmin):
    list_display = ('product_name', 'reason', 'team', 'quantity_snapshot', 'deleted_at', 'deleted_by')
    list_filter = ('reason', 'team')
    search_fields = ('product_name', 'sku')


@admin.register(MovementArchive)
class MovementArchiveAdmin(admin.ModelAdmin):
    list_display = ('file_name', 'record_count', 'created_at', 'created_by')
    search_fields = ('file_name',)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'action', 'model_name', 'object_repr', 'created_by')
    search_fields = ('action', 'model_name', 'object_repr')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'recipient', 'notification_type', 'title', 'level', 'is_read')
    list_filter = ('notification_type', 'level', 'is_read')
    search_fields = ('title', 'message', 'recipient__username')


@admin.register(ApiIdempotencyKey)
class ApiIdempotencyKeyAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'endpoint', 'key', 'request_hash', 'response_status', 'created_by')
    list_filter = ('endpoint', 'response_status')
    search_fields = ('key', 'request_hash', 'endpoint')


@admin.register(ApiRequestLog)
class ApiRequestLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'framework', 'method', 'endpoint', 'status_code', 'duration_ms', 'user')
    list_filter = ('framework', 'status_code', 'method')
    search_fields = ('endpoint', 'request_id', 'user__username')
    readonly_fields = (
        'framework',
        'endpoint',
        'method',
        'request_id',
        'status_code',
        'duration_ms',
        'ip_address',
        'user',
        'meta',
        'created_at',
    )


@admin.register(RegistrationRequest)
class RegistrationRequestAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'first_name',
        'last_name',
        'email',
        'student_card_number',
        'status',
        'created_user',
        'reviewed_by',
    )
    list_filter = ('status',)
    search_fields = ('first_name', 'last_name', 'father_name', 'email', 'student_card_number', 'phone')


@admin.register(LoginOtpChallenge)
class LoginOtpChallengeAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'email', 'identifier', 'attempts', 'is_used', 'expires_at', 'verified_at')
    list_filter = ('is_used',)
    search_fields = ('user__username', 'email', 'identifier')
    readonly_fields = (
        'user',
        'identifier',
        'email',
        'otp_hash',
        'attempts',
        'is_used',
        'expires_at',
        'verified_at',
        'ip_address',
        'created_at',
    )


class ProductRequestItemInline(admin.TabularInline):
    model = ProductRequestItem
    extra = 0


@admin.register(ProductRequest)
class ProductRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'created_at', 'requested_by', 'team', 'requested_duration', 'status', 'reviewed_by')
    list_filter = ('status', 'requested_duration')
    search_fields = ('requested_by__username', 'review_note', 'note')
    inlines = [ProductRequestItemInline]


@admin.register(TeamRequest)
class TeamRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'created_at', 'name', 'requested_by', 'status', 'reviewed_by')
    list_filter = ('status',)
    search_fields = ('name', 'startup_names', 'requested_by__username')


@admin.register(PasswordResetChallenge)
class PasswordResetChallengeAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'expires_at', 'used_at', 'requested_ip')
    list_filter = ('created_at', 'expires_at', 'used_at')
    search_fields = ('user__username', 'user__email')
    readonly_fields = ('user', 'token_hash', 'expires_at', 'used_at', 'requested_ip', 'created_at')


@admin.register(RolePermissionRule)
class RolePermissionRuleAdmin(admin.ModelAdmin):
    list_display = ('role', 'permission_key', 'is_allowed', 'updated_by', 'updated_at')
    list_filter = ('role', 'is_allowed')
    search_fields = ('permission_key',)


@admin.register(ImportMapping)
class ImportMappingAdmin(admin.ModelAdmin):
    list_display = ('name', 'created_by', 'updated_at')
    search_fields = ('name',)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'contact_person', 'email', 'phone')
    search_fields = ('name',)


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ('supplier', 'product', 'quantity', 'unit_price', 'status', 'created_at')
    list_filter = ('status',)


class StudentApplicationEventInline(admin.TabularInline):
    model = StudentApplicationEvent
    extra = 0
    can_delete = False
    fields = ('created_at', 'status_from', 'status_to', 'note', 'actor', 'visible_to_student')
    readonly_fields = ('created_at', 'status_from', 'status_to', 'note', 'actor', 'visible_to_student')
    ordering = ('created_at', 'id')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(StudentApplication)
class StudentApplicationAdmin(admin.ModelAdmin):
    list_display = (
        'reference', 'title', 'student', 'category', 'status', 'priority', 'assigned_to',
        'submitted_at', 'created_at',
    )
    list_filter = ('status', 'category', 'priority')
    search_fields = (
        'reference', 'title', 'student__full_name', 'student__email', 'student__student_card_number',
        'contact_email',
    )
    list_select_related = ('student', 'assigned_to')
    raw_id_fields = ('student', 'team', 'assigned_to')
    readonly_fields = ('reference', 'attachment_name', 'submitted_at', 'reviewed_at', 'closed_at', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'
    inlines = [StudentApplicationEventInline]

    def save_model(self, request, obj, form, change):
        previous_status = None
        if change and 'status' in form.changed_data:
            previous_status = StudentApplication.objects.filter(pk=obj.pk).values_list('status', flat=True).first()
        super().save_model(request, obj, form, change)
        if previous_status and previous_status != obj.status:
            application_service.record_admin_status_change(
                obj, previous_status=previous_status, actor=request.user, request=request,
            )
