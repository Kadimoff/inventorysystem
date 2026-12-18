from django.contrib import admin, messages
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
    Survey,
    SurveyQuestion,
    SurveyResponse,
    SurveyAnswer,
    RegistrationOtpChallenge,
    InventoryNumberSequence,
    PasswordResetChallenge,
    StudentApplicationSequence,
    StudentApplication,
    StudentApplicationEvent,
)
from . import registrations as registration_service
from . import student_applications as application_service


def _review_selected(modeladmin, request, queryset, *, status, apply):
    changed = 0
    for obj in queryset.order_by('pk'):
        if apply(obj, status=status, actor=request.user, request=request):
            changed += 1
    skipped = queryset.count() - changed
    text = f'{changed} qeyd yeniləndi.'
    if skipped:
        text += f' {skipped} qeyd artıq bu statusda idi.'
    modeladmin.message_user(request, text, messages.SUCCESS if changed else messages.INFO)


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
    list_display = ('title', 'eyebrow', 'is_active', 'updated_at', 'updated_by')
    list_filter = ('is_active',)
    search_fields = ('title', 'eyebrow', 'summary', 'content')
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
    raw_id_fields = ('student',)


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ('name', 'startup_names', 'category', 'score_percent', 'is_active', 'color_hex', 'created_at')
    search_fields = ('name',)
    inlines = [TeamMembershipInline]


@admin.register(TeamMembership)
class TeamMembershipAdmin(admin.ModelAdmin):
    list_display = ('student', 'team', 'role', 'is_primary', 'is_active', 'joined_at', 'left_at')
    list_filter = ('role', 'is_primary', 'is_active')
    search_fields = ('student__full_name', 'team__name', 'role__name')
    list_select_related = ('student', 'team', 'role')
    raw_id_fields = ('student', 'team')
    ordering = ('-is_primary', 'student__full_name')


@admin.register(TeamCategory)
class TeamCategoryAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'team', 'email', 'phone', 'account_status', 'is_active')
    search_fields = ('full_name', 'email', 'phone')
    list_filter = ('account_status', 'team', 'is_active')
    inlines = [StudentSkillInline, TeamMembershipInline]
    actions = ['approve_selected', 'reject_selected']

    @admin.action(description='Seçilənləri təsdiqlə')
    def approve_selected(self, request, queryset):
        _review_selected(
            self, request, queryset, status=Student.AccountStatus.APPROVED,
            apply=registration_service.set_student_account_status,
        )

    @admin.action(description='Seçilənləri rədd et')
    def reject_selected(self, request, queryset):
        _review_selected(
            self, request, queryset, status=Student.AccountStatus.REJECTED,
            apply=registration_service.set_student_account_status,
        )

    def save_model(self, request, obj, form, change):
        # An account status edit goes through the registration service (RR sync,
        # notification, audit); everything else is saved as usual.
        new_status = obj.account_status
        if change and 'account_status' in form.changed_data:
            obj.account_status = Student.objects.filter(pk=obj.pk).values_list('account_status', flat=True).first()
            super().save_model(request, obj, form, change)
            registration_service.set_student_account_status(
                obj, status=new_status, actor=request.user, request=request,
            )
            return
        super().save_model(request, obj, form, change)


@admin.register(StudentRole)
class StudentRoleAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


class IdeaStageHistoryInline(admin.TabularInline):
    model = IdeaStageHistory
    extra = 0
    can_delete = False
    fields = ('changed_at', 'from_status', 'to_status', 'changed_by')
    readonly_fields = ('changed_at', 'from_status', 'to_status', 'changed_by')
    ordering = ('-changed_at',)

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Idea)
class IdeaAdmin(admin.ModelAdmin):
    list_display = ('title', 'team', 'status', 'tags', 'created_at')
    list_filter = ('status', 'team')
    search_fields = ('title', 'tags')
    inlines = [IdeaStageHistoryInline]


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
    readonly_fields = ('reviewed_by', 'reviewed_at', 'created_at')
    actions = ['approve_selected', 'reject_selected']

    @admin.action(description='Seçilənləri təsdiqlə')
    def approve_selected(self, request, queryset):
        _review_selected(
            self, request, queryset, status=RegistrationRequest.Status.APPROVED,
            apply=registration_service.review_registration,
        )

    @admin.action(description='Seçilənləri rədd et')
    def reject_selected(self, request, queryset):
        _review_selected(
            self, request, queryset, status=RegistrationRequest.Status.REJECTED,
            apply=registration_service.review_registration,
        )

    def save_model(self, request, obj, form, change):
        # A status / review note edit goes through the registration service so the
        # linked Student.account_status, the notification and the audit follow.
        if change and {'status', 'review_note'} & set(form.changed_data):
            new_status, note = obj.status, obj.review_note
            # lock order Student → RegistrationRequest, as in the service
            registration_service.lock_linked_student(obj)
            previous = RegistrationRequest.objects.filter(pk=obj.pk).values('status', 'review_note').first() or {}
            obj.status = previous.get('status', new_status)
            obj.review_note = previous.get('review_note', '')
            super().save_model(request, obj, form, change)
            registration_service.review_registration(
                obj, status=new_status, actor=request.user, note=note, request=request,
            )
            return
        super().save_model(request, obj, form, change)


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
    raw_id_fields = ('product',)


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


@admin.register(StudentApplicationEvent)
class StudentApplicationEventAdmin(admin.ModelAdmin):
    list_display = ('application', 'status_from', 'status_to', 'actor', 'created_at')
    list_filter = ('status_to',)
    search_fields = ('application__reference', 'application__title', 'note', 'actor__username')
    list_select_related = ('application', 'actor')
    readonly_fields = ('application', 'status_from', 'status_to', 'note', 'actor', 'visible_to_student', 'created_at')
    date_hierarchy = 'created_at'
    ordering = ('-created_at', '-id')

    def has_add_permission(self, request):
        return False


class ProgramApplicationInline(admin.TabularInline):
    model = ProgramApplication
    extra = 0
    show_change_link = True
    fields = ('student', 'team', 'status', 'submitted_at', 'reviewed_at')
    readonly_fields = ('student', 'team', 'status', 'submitted_at', 'reviewed_at')


class ProgramEnrollmentInline(admin.TabularInline):
    model = ProgramEnrollment
    extra = 0
    raw_id_fields = ('team',)
    readonly_fields = ('enrolled_at',)


@admin.register(IncubationProgram)
class IncubationProgramAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'application_deadline', 'start_date', 'end_date')
    list_filter = ('status',)
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    date_hierarchy = 'application_deadline'
    raw_id_fields = ('created_by',)
    readonly_fields = ('created_at', 'updated_at')
    ordering = ('-created_at',)
    inlines = [ProgramApplicationInline, ProgramEnrollmentInline]


@admin.register(ProgramApplication)
class ProgramApplicationAdmin(admin.ModelAdmin):
    list_display = ('program', 'student', 'team', 'status', 'submitted_at', 'reviewed_at')
    list_filter = ('status', 'program')
    search_fields = ('student__full_name', 'student__email', 'student__student_card_number', 'program__name')
    list_select_related = ('program', 'student', 'team')
    raw_id_fields = ('program', 'student', 'team', 'reviewed_by')
    date_hierarchy = 'submitted_at'
    readonly_fields = ('applied_at', 'submitted_at', 'draft_updated_at', 'reviewed_at')
    ordering = ('-applied_at',)


@admin.register(ProgramEnrollment)
class ProgramEnrollmentAdmin(admin.ModelAdmin):
    list_display = ('program', 'team', 'status', 'enrolled_at')
    list_filter = ('status', 'program')
    search_fields = ('team__name', 'program__name', 'team__students__full_name', 'team__memberships__student__full_name')
    list_select_related = ('program', 'team')
    raw_id_fields = ('program', 'team')
    readonly_fields = ('enrolled_at',)
    ordering = ('-enrolled_at',)


class SurveyQuestionInline(admin.TabularInline):
    model = SurveyQuestion
    extra = 0
    ordering = ('order', 'id')


@admin.register(Survey)
class SurveyAdmin(admin.ModelAdmin):
    list_display = ('title', 'program', 'status', 'deadline', 'created_at')
    list_filter = ('status',)
    search_fields = ('title', 'description', 'program__name')
    list_select_related = ('program',)
    raw_id_fields = ('program', 'created_by')
    readonly_fields = ('created_at',)
    ordering = ('-created_at',)
    inlines = [SurveyQuestionInline]


class SurveyAnswerInline(admin.TabularInline):
    model = SurveyAnswer
    extra = 0
    can_delete = False
    readonly_fields = ('question', 'answer_text', 'answer_json')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SurveyResponse)
class SurveyResponseAdmin(admin.ModelAdmin):
    list_display = ('survey', 'respondent', 'respondent_student', 'submitted_at')
    list_filter = ('survey',)
    search_fields = ('survey__title', 'respondent__username', 'respondent_student__full_name')
    list_select_related = ('survey', 'respondent', 'respondent_student')
    raw_id_fields = ('survey', 'respondent', 'respondent_student')
    readonly_fields = ('survey', 'respondent', 'respondent_student', 'submitted_at')
    date_hierarchy = 'submitted_at'
    ordering = ('-submitted_at',)
    inlines = [SurveyAnswerInline]

    def has_add_permission(self, request):
        return False


@admin.register(RegistrationOtpChallenge)
class RegistrationOtpChallengeAdmin(admin.ModelAdmin):
    list_display = ('email', 'student_card_number', 'attempts', 'is_used', 'expires_at', 'verified_at', 'created_at')
    list_filter = ('is_used',)
    search_fields = ('email', 'student_card_number', 'first_name', 'last_name')
    exclude = ('otp_hash',)
    readonly_fields = (
        'first_name', 'last_name', 'father_name', 'email', 'student_card_number',
        'phone', 'faculty', 'specialty', 'group_number', 'attempts', 'is_used',
        'expires_at', 'verified_at', 'ip_address', 'created_at',
    )
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(InventoryNumberSequence)
class InventoryNumberSequenceAdmin(admin.ModelAdmin):
    list_display = ('id', 'next_value')
    readonly_fields = ('next_value',)
    ordering = ('id',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StudentApplicationSequence)
class StudentApplicationSequenceAdmin(admin.ModelAdmin):
    list_display = ('year', 'last_value')
    readonly_fields = ('year', 'last_value')
    ordering = ('-year',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
