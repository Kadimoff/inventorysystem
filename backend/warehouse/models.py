import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django.utils.text import slugify
from django.db import models, transaction
from .storage import PrivateMediaStorage


private_media_storage = PrivateMediaStorage()


def student_application_upload_to(instance, filename):
    """Store application attachments under random names; the original name is kept on the row."""
    suffix = Path(filename or '').suffix.lower()[:10]
    return f'student-applications/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{suffix}'


class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='children')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class TeamCategory(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class NewsCategory(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    color_hex = models.CharField(max_length=7, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or 'category'
            slug_candidate = base_slug
            counter = 1
            while NewsCategory.objects.exclude(pk=self.pk).filter(slug=slug_candidate).exists():
                counter += 1
                slug_candidate = f'{base_slug}-{counter}'
            self.slug = slug_candidate
        super().save(*args, **kwargs)


class NewsItem(models.Model):
    class ContentType(models.TextChoices):
        NEWS = 'news', 'Xəbər'
        EVENT = 'event', 'Tədbir'
        ANNOUNCEMENT = 'announcement', 'Elan'

    class Side(models.TextChoices):
        LEFT = 'left', 'Sol'
        RIGHT = 'right', 'Sağ'

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    summary = models.CharField(max_length=300, blank=True)
    content = models.TextField(blank=True)
    category = models.ForeignKey(
        NewsCategory,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='news_items',
    )
    content_type = models.CharField(max_length=12, choices=ContentType.choices, default=ContentType.NEWS)
    side = models.CharField(max_length=10, choices=Side.choices, default=Side.LEFT)
    priority = models.IntegerField(default=0)
    event_date = models.DateTimeField(null=True, blank=True)
    event_location = models.CharField(max_length=180, blank=True)
    event_status = models.CharField(max_length=120, blank=True)
    cover = models.ImageField(upload_to='news/', blank=True, null=True)
    seo_title = models.CharField(max_length=200, blank=True)
    seo_description = models.CharField(max_length=320, blank=True)
    seo_keywords = models.CharField(max_length=300, blank=True)
    is_published = models.BooleanField(default=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='news_items_created',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='news_items_updated',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority', '-published_at', '-created_at']
        indexes = [
            models.Index(fields=['is_published', 'published_at']),
            models.Index(fields=['content_type', 'is_published', 'published_at']),
            models.Index(fields=['side', 'is_published', 'published_at']),
            models.Index(fields=['priority', 'published_at']),
            models.Index(fields=['slug']),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title) or 'news'
            slug_candidate = base_slug
            counter = 1
            while NewsItem.objects.exclude(pk=self.pk).filter(slug=slug_candidate).exists():
                counter += 1
                slug_candidate = f'{base_slug}-{counter}'
            self.slug = slug_candidate
        if self.is_published and not self.published_at:
            self.published_at = timezone.now()
        if not self.is_published:
            self.published_at = None
        super().save(*args, **kwargs)


class HomeSpotlight(models.Model):
    """The featured block under the portal's hero. Only one is shown: saving an active one
    switches the others off (see views_content.spotlight_form)."""
    eyebrow = models.CharField(max_length=60, blank=True)
    title = models.CharField(max_length=180)
    summary = models.CharField(max_length=320, blank=True)
    content = models.TextField(blank=True)
    media = models.ImageField(upload_to='home/', blank=True, null=True)
    # a site path ("/rezervasiya") or an https:// address; checked by HomeSpotlightForm
    link_url = models.CharField(max_length=300, blank=True)
    link_label = models.CharField(max_length=60, blank=True)
    is_active = models.BooleanField(default=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='home_spotlights_updated',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-created_at']

    def __str__(self):
        return self.title


class MediaAsset(models.Model):
    class MediaType(models.TextChoices):
        IMAGE = 'image', 'Şəkil'
        VIDEO = 'video', 'Video'
        FILE = 'file', 'Fayl'

    title = models.CharField(max_length=180, blank=True)
    alt_text = models.CharField(max_length=220, blank=True)
    caption = models.CharField(max_length=320, blank=True)
    media_type = models.CharField(max_length=12, choices=MediaType.choices, default=MediaType.IMAGE)
    file = models.FileField(upload_to='cms-media/')
    is_active = models.BooleanField(default=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='media_assets_uploaded',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['is_active', 'created_at']),
            models.Index(fields=['media_type', 'created_at']),
        ]

    def __str__(self):
        return self.title or f'Media #{self.id}'


class Product(models.Model):
    class TrackingMode(models.TextChoices):
        STOCK = 'stock', 'Stok məhsulu'
        DEVICE = 'device', 'Cihaz'

    sku = models.CharField(max_length=64, unique=True)
    inventory_number = models.PositiveBigIntegerField(unique=True, editable=False)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name='products')
    unit = models.CharField(max_length=32, blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    min_stock = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    barcode_token = models.CharField(max_length=32, unique=True, blank=True, null=True)
    tracking_mode = models.CharField(max_length=12, choices=TrackingMode.choices, default=TrackingMode.STOCK)
    # Reservation catalog: a DEVICE is booked by time, a STOCK item is requested by quantity.
    training_required = models.BooleanField(default=False)
    usage_instructions = models.TextField(blank=True)
    # Infrastructure (routers, storage, screens) stays in stock but out of the reservation catalog.
    reservable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.sku} - {self.name}"

    @property
    def inventory_code(self):
        return f'i-{self.inventory_number:05d}'

    def save(self, *args, **kwargs):
        if self.inventory_number:
            return super().save(*args, **kwargs)
        with transaction.atomic():
            sequence, _ = InventoryNumberSequence.objects.get_or_create(pk=1, defaults={'next_value': 1})
            sequence = InventoryNumberSequence.objects.select_for_update().get(pk=sequence.pk)
            self.inventory_number = sequence.next_value
            sequence.next_value += 1
            sequence.save(update_fields=['next_value'])
            return super().save(*args, **kwargs)


class InventoryNumberSequence(models.Model):
    """Monotonic product number allocator. Values are never recycled."""

    next_value = models.PositiveBigIntegerField(default=1)


class Location(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class InventoryBalance(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='balances')
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name='balances')
    quantity = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['product', 'location'], name='unique_balance_per_location')
        ]
        ordering = ['product__name']
        permissions = [
            ('force_negative_stock', 'Can force negative stock'),
        ]

    def __str__(self):
        return f"{self.product} @ {self.location} = {self.quantity}"


class StockMovement(models.Model):
    class MovementType(models.TextChoices):
        IN = 'IN', 'Mədaxil'
        OUT = 'OUT', 'Məxaric'
        ADJUST = 'ADJUST', 'Düzəliş'
        DEFECT = 'DEFECT', 'Defekt'
        DEFECT_RETURN = 'DEFECT_RETURN', 'Defektdən qaytarma'

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='movements')
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name='movements')
    movement_type = models.CharField(max_length=20, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='stock_movements')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['created_at']),
            models.Index(fields=['movement_type', 'created_at']),
            models.Index(fields=['product', 'location', 'created_at']),
        ]

    def __str__(self):
        return f"{self.product} {self.movement_type} {self.quantity}"


class Team(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    startup_names = models.CharField(max_length=255, blank=True)
    logo = models.ImageField(upload_to='teams/', blank=True, null=True)
    tagline = models.CharField(max_length=220, blank=True)
    industry = models.CharField(max_length=160, blank=True)
    development_stage = models.CharField(max_length=80, blank=True)
    contact_email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    founded_at = models.DateField(null=True, blank=True)
    category = models.ForeignKey(TeamCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name='teams')
    color_hex = models.CharField(max_length=7, blank=True, default='')
    is_active = models.BooleanField(default=True)
    score_percent = models.PositiveSmallIntegerField(
        default=0,
        choices=[
            (0, '0%'),
            (25, '25%'),
            (50, '50%'),
            (75, '75%'),
            (100, '100%'),
        ],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class TeamRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Gözləyir'
        APPROVED = 'approved', 'Təsdiqləndi'
        REJECTED = 'rejected', 'Rədd edildi'

    name = models.CharField(max_length=120)
    startup_names = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    student_names = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='team_requests',
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='reviewed_team_requests',
    )
    review_note = models.TextField(blank=True)
    approved_team = models.ForeignKey(
        Team,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='source_requests',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['requested_by', 'created_at']),
        ]

    def __str__(self):
        return f"{self.name} ({self.status})"


class ProductRequest(models.Model):
    class RequestedDuration(models.TextChoices):
        SHORT = 'short', 'Qısa müddət (1–4 həftə)'
        SEMESTER = 'semester', 'Tam semestr'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Gözləyir'
        APPROVED = 'approved', 'Təsdiqləndi'
        REJECTED = 'rejected', 'Rədd edildi'

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='product_requests',
    )
    team = models.ForeignKey(
        Team,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='product_requests',
    )
    requested_duration = models.CharField(
        max_length=20,
        choices=RequestedDuration.choices,
        default=RequestedDuration.SHORT,
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    note = models.TextField(blank=True)
    review_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='reviewed_product_requests',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['requested_by', 'created_at']),
        ]

    def __str__(self):
        return f"ProductRequest #{self.id} ({self.status})"


class ProductRequestItem(models.Model):
    request = models.ForeignKey(ProductRequest, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name='product_requests')
    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=64, blank=True)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['id']
        indexes = [
            models.Index(fields=['request', 'product']),
        ]

    def __str__(self):
        return f"{self.product_name} x {self.quantity}"


class RegistrationRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Gözləyir'
        APPROVED = 'approved', 'Təsdiqləndi'
        REJECTED = 'rejected', 'İmtina edildi'

    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    father_name = models.CharField(max_length=160, blank=True)
    email = models.EmailField(blank=True)
    student_card_number = models.CharField(max_length=64, db_index=True)
    phone = models.CharField(max_length=40, blank=True)
    faculty = models.CharField(max_length=160, blank=True)
    specialty = models.CharField(max_length=180, blank=True)
    group_number = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    note = models.TextField(blank=True)
    review_note = models.TextField(blank=True)
    created_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='registration_requests_created',
    )
    student = models.ForeignKey(
        'Student',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='registration_requests',
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='reviewed_registration_requests',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['student_card_number', 'created_at']),
        ]

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.student_card_number})"


class LoginOtpChallenge(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='login_otp_challenges',
    )
    identifier = models.CharField(max_length=160)
    email = models.EmailField()
    otp_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['email', 'created_at']),
            models.Index(fields=['is_used', 'expires_at']),
        ]

    def __str__(self):
        return f"{self.user} ({self.email})"


class RegistrationOtpChallenge(models.Model):
    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    father_name = models.CharField(max_length=160, blank=True)
    email = models.EmailField()
    student_card_number = models.CharField(max_length=64)
    phone = models.CharField(max_length=40, blank=True)
    faculty = models.CharField(max_length=160, blank=True)
    specialty = models.CharField(max_length=180, blank=True)
    group_number = models.CharField(max_length=80, blank=True)
    otp_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['email', 'created_at']),
            models.Index(fields=['student_card_number', 'created_at']),
            models.Index(fields=['is_used', 'expires_at']),
        ]

    def __str__(self):
        return f"{self.email} ({self.student_card_number})"


class Skill(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class StudentRole(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Student(models.Model):
    class AccountStatus(models.TextChoices):
        PENDING = 'pending', 'Gözləyir'
        APPROVED = 'approved', 'Təsdiqlənib'
        REJECTED = 'rejected', 'Rədd edilib'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='student_profile')
    full_name = models.CharField(max_length=160)
    father_name = models.CharField(max_length=160, blank=True)
    student_card_number = models.CharField(max_length=64, blank=True, default='', db_index=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    bio = models.TextField(blank=True)
    account_status = models.CharField(
        max_length=20,
        choices=AccountStatus.choices,
        default=AccountStatus.PENDING,
        db_index=True,
    )
    faculty = models.CharField(max_length=160, blank=True)
    group_number = models.CharField(max_length=80, blank=True)
    specialty = models.CharField(max_length=180, blank=True)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='students')
    roles = models.ManyToManyField(StudentRole, blank=True, related_name='students')
    notes = models.TextField(blank=True)
    photo = models.ImageField(upload_to='students/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['full_name']

    def __str__(self):
        return self.full_name

    @property
    def primary_team(self):
        membership = self.team_memberships.filter(is_active=True, is_primary=True).select_related('team').first()
        return membership.team if membership else self.team


class TeamMembership(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='team_memberships')
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='memberships')
    role = models.ForeignKey(StudentRole, null=True, blank=True, on_delete=models.SET_NULL, related_name='memberships')
    responsibilities = models.TextField(blank=True)
    is_primary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    joined_at = models.DateField(null=True, blank=True)
    left_at = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['-is_primary', 'student__full_name']
        constraints = [
            models.UniqueConstraint(fields=['student', 'team'], name='unique_student_team_membership'),
            models.UniqueConstraint(
                fields=['student'],
                condition=models.Q(is_primary=True, is_active=True),
                name='unique_active_primary_team_per_student',
            ),
        ]

    def __str__(self):
        return f'{self.student} → {self.team}'


class StudentSkill(models.Model):
    class Level(models.TextChoices):
        BEGINNER = 'BEGINNER', 'Başlanğıc'
        INTERMEDIATE = 'INTERMEDIATE', 'Orta'
        ADVANCED = 'ADVANCED', 'Yüksək'

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='skills')
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name='student_skills')
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.INTERMEDIATE)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['student', 'skill'], name='unique_student_skill')
        ]

    def __str__(self):
        return f"{self.student} - {self.skill} ({self.level})"


class Idea(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Qaralama'
        VALIDATION = 'VALIDATION', 'Validasiya'
        PROTOTYPE = 'PROTOTYPE', 'Prototip'
        PILOT = 'PILOT', 'Pilot'
        GROWTH = 'GROWTH', 'İnkişaf'
        ON_HOLD = 'ON_HOLD', 'Gözləmədə'
        COMPLETED = 'COMPLETED', 'Tamamlandı'

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    problem = models.TextField(blank=True)
    solution = models.TextField(blank=True)
    target_audience = models.TextField(blank=True)
    value_proposition = models.TextField(blank=True)
    tags = models.CharField(max_length=255, blank=True)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='ideas')
    owner = models.ForeignKey(Student, null=True, blank=True, on_delete=models.SET_NULL, related_name='owned_ideas')
    priority = models.PositiveSmallIntegerField(default=2, choices=[(1, 'Yüksək'), (2, 'Orta'), (3, 'Aşağı')])
    score = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class IdeaStageHistory(models.Model):
    idea = models.ForeignKey(Idea, on_delete=models.CASCADE, related_name='stage_history')
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, choices=Idea.Status.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']


class DeviceAssignment(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Aktiv'
        RETURNED = 'returned', 'Qaytarılıb'
        PARTIAL = 'partial', 'Qismən'
        DAMAGED = 'damaged', 'Zədəli'

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='assignments')
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name='assignments')
    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=64, blank=True)
    location = models.ForeignKey(Location, null=True, blank=True, on_delete=models.SET_NULL, related_name='assignments')
    quantity = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='device_assignments')
    assigned_at = models.DateTimeField(auto_now_add=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        ordering = ['-assigned_at']
        indexes = [
            models.Index(fields=['status', 'assigned_at']),
            models.Index(fields=['team', 'status', 'assigned_at']),
            models.Index(fields=['product', 'status']),
        ]

    def __str__(self):
        return f"{self.product_name} -> {self.team}"


class ProductDeletionLog(models.Model):
    class Reason(models.TextChoices):
        STARTUP_TEAM = 'STARTUP_TEAM', 'Startup komandasına verildi'
        OTHER = 'OTHER', 'Digər'

    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=64, blank=True)
    quantity_snapshot = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    reason = models.CharField(max_length=30, choices=Reason.choices)
    note = models.TextField(blank=True)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='deletion_logs')
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='product_deletions')
    deleted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-deleted_at']

    def __str__(self):
        return f"{self.product_name} ({self.reason})"


class MovementArchive(models.Model):
    file_name = models.CharField(max_length=255)
    file_path = models.CharField(max_length=500)
    record_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='movement_archives')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.file_name


class AuditLog(models.Model):
    action = models.CharField(max_length=120)
    model_name = models.CharField(max_length=120, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    object_repr = models.CharField(max_length=255, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_logs')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.action} {self.model_name} {self.object_id}"


class Notification(models.Model):
    class Level(models.TextChoices):
        INFO = 'INFO', 'Info'
        WARN = 'WARN', 'Diqqət!'
        ERROR = 'ERROR', 'Stok bitdi'

    message = models.CharField(max_length=255)
    title = models.CharField(max_length=160, blank=True)
    notification_type = models.CharField(max_length=60, blank=True, db_index=True)
    action_url = models.CharField(max_length=300, blank=True)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='portal_notifications',
    )
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name='notifications')
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_read', 'created_at']),
            models.Index(fields=['product', 'created_at']),
            models.Index(fields=['recipient', 'is_read', 'created_at']),
        ]

    def __str__(self):
        return self.message


class ApiIdempotencyKey(models.Model):
    key = models.CharField(max_length=64)
    endpoint = models.CharField(max_length=120)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField(default=200)
    response_body = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='api_idempotency_keys',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['key', 'endpoint'], name='unique_api_idempotency_key_per_endpoint'),
        ]
        indexes = [
            models.Index(fields=['endpoint', 'created_at']),
        ]

    def __str__(self):
        return f"{self.endpoint}::{self.key}"


class RolePermissionRule(models.Model):
    class Role(models.TextChoices):
        ADMIN = 'Admin', 'Admin'
        OPERATOR = 'Operator', 'Operator'
        STUDENT = 'Tələbə', 'Tələbə'
        VIEWER = 'Viewer', 'Viewer'

    role = models.CharField(max_length=30, choices=Role.choices)
    permission_key = models.CharField(max_length=80)
    is_allowed = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='role_permission_rules',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['role', 'permission_key']
        constraints = [
            models.UniqueConstraint(fields=['role', 'permission_key'], name='unique_role_permission_key'),
        ]

    def __str__(self):
        return f"{self.role}::{self.permission_key}"


class ApiRequestLog(models.Model):
    framework = models.CharField(max_length=20)
    endpoint = models.CharField(max_length=255)
    method = models.CharField(max_length=10)
    request_id = models.CharField(max_length=64, blank=True)
    status_code = models.PositiveSmallIntegerField(default=200)
    duration_ms = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='api_request_logs',
    )
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['framework', 'created_at']),
            models.Index(fields=['status_code', 'created_at']),
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['request_id']),
            models.Index(fields=['endpoint', 'created_at']),
        ]

    def __str__(self):
        return f"{self.method} {self.endpoint} ({self.status_code})"


class ImportMapping(models.Model):
    name = models.CharField(max_length=120)
    columns_signature = models.CharField(max_length=500)
    mapping = models.JSONField(default=dict)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='import_mappings')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return self.name


class Supplier(models.Model):
    name = models.CharField(max_length=160, unique=True)
    contact_person = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Purchase(models.Model):
    class Status(models.TextChoices):
        ORDERED = 'ORDERED', 'Sifariş'
        RECEIVED = 'RECEIVED', 'Qəbul'

    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name='purchases')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='purchases')
    quantity = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ORDERED)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.supplier} - {self.product}"


# ── Incubation Programs ──

class IncubationProgram(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Qaralama'
        ACTIVE = 'active', 'Aktiv'
        COMPLETED = 'completed', 'Tamamlanıb'
        ARCHIVED = 'archived', 'Arxivlənib'

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    description = models.TextField(blank=True)
    cover = models.ImageField(upload_to='programs/', blank=True, null=True)
    summary = models.CharField(max_length=320, blank=True)
    application_deadline = models.DateTimeField(null=True, blank=True)
    max_students = models.PositiveIntegerField(default=0, help_text='0 = limitsiz')
    eligibility = models.TextField(blank=True)
    format = models.CharField(max_length=80, blank=True)
    location = models.CharField(max_length=180, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    max_teams = models.PositiveIntegerField(default=0, help_text='0 = limitsiz')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='created_programs')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name) or 'program'
            base = self.slug
            n = 1
            while IncubationProgram.objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                self.slug = f'{base}-{n}'
                n += 1
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class ProgramEnrollment(models.Model):
    class Status(models.TextChoices):
        ENROLLED = 'enrolled', 'Qeydiyyatlı'
        ACTIVE = 'active', 'Aktiv'
        COMPLETED = 'completed', 'Tamamlayıb'
        DROPPED = 'dropped', 'Çıxıb'

    program = models.ForeignKey(IncubationProgram, on_delete=models.CASCADE, related_name='enrollments')
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='program_enrollments')
    enrolled_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ENROLLED)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-enrolled_at']
        constraints = [
            models.UniqueConstraint(fields=['program', 'team'], name='unique_program_team')
        ]

    def __str__(self):
        return f"{self.team} → {self.program}"


class ProgramApplication(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Qaralama'
        PENDING = 'pending', 'Gözləyir'
        APPROVED = 'approved', 'Təsdiqləndi'
        REJECTED = 'rejected', 'Rədd edildi'
        WAITLISTED = 'waitlisted', 'Gözləmə siyahısı'
        WITHDRAWN = 'withdrawn', 'Geri çəkilib'

    program = models.ForeignKey(IncubationProgram, on_delete=models.CASCADE, related_name='applications')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='program_applications')
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='program_applications')
    motivation = models.TextField(blank=True)
    executive_summary = models.TextField(blank=True)
    business_plan = models.FileField(
        upload_to='program-applications/business-plans/',
        storage=private_media_storage,
        blank=True,
        null=True,
    )
    pitch_deck = models.FileField(
        upload_to='program-applications/pitch-decks/',
        storage=private_media_storage,
        blank=True,
        null=True,
    )
    video_url = models.URLField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    admin_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='reviewed_program_applications')
    applied_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    draft_updated_at = models.DateTimeField(auto_now=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-applied_at']
        constraints = [
            models.UniqueConstraint(fields=['program', 'student'], name='unique_program_student_application')
        ]

    def __str__(self):
        return f'{self.student} → {self.program}'


# ── Electronic student applications (müraciətlər) ──

class StudentApplicationSequence(models.Model):
    """Per-year monotonic counter for StudentApplication references.

    Rows are locked with ``select_for_update`` while allocating, so concurrent
    submissions can never receive the same ``MRC-<year>-<seq>`` reference.
    """

    year = models.PositiveIntegerField(unique=True)
    last_value = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f'{self.year}: {self.last_value}'


class StudentApplication(models.Model):
    class Category(models.TextChoices):
        STARTUP_SUPPORT = 'startup_support', 'Startap dəstəyi'
        INCUBATION = 'incubation', 'İnkubasiya proqramı'
        IP_PATENT = 'ip_patent', 'Əqli mülkiyyət / patent'
        TECH_TRANSFER = 'tech_transfer', 'Texnologiya transferi'
        PROTOTYPE_LAB = 'prototype_lab', 'Prototip laboratoriyası'
        MENTORSHIP = 'mentorship', 'Mentorluq'
        FUNDING = 'funding', 'Maliyyələşmə / qrant'
        EVENT_PARTICIPATION = 'event_participation', 'Tədbirdə iştirak'
        DOCUMENT_REQUEST = 'document_request', 'Sənəd / arayış sorğusu'
        RESERVATION = 'reservation', 'Məkan və avadanlıq rezervasiyası'
        OTHER = 'other', 'Digər'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Qaralama'
        SUBMITTED = 'submitted', 'Göndərilib'
        IN_REVIEW = 'in_review', 'Baxılır'
        NEEDS_INFO = 'needs_info', 'Əlavə məlumat tələb olunur'
        APPROVED = 'approved', 'Təsdiqləndi'
        REJECTED = 'rejected', 'Rədd edildi'
        IN_PROGRESS = 'in_progress', 'İstifadədə'
        COMPLETED = 'completed', 'Tamamlandı'
        WITHDRAWN = 'withdrawn', 'Geri çəkildi'
        CANCELLED = 'cancelled', 'Ləğv edildi'
        NO_SHOW = 'no_show', 'Gəlmədi'

    class Priority(models.TextChoices):
        LOW = 'low', 'Aşağı'
        NORMAL = 'normal', 'Normal'
        HIGH = 'high', 'Yüksək'

    reference = models.CharField(max_length=20, unique=True, editable=False)
    # Empty for a reservation sent without an account (``ReservationDetails`` holds the applicant).
    student = models.ForeignKey(
        Student, null=True, blank=True, on_delete=models.CASCADE, related_name='student_applications',
    )
    team = models.ForeignKey(
        Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='student_applications',
    )
    category = models.CharField(max_length=32, choices=Category.choices, default=Category.OTHER)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    expected_outcome = models.TextField(blank=True)
    attachment = models.FileField(
        upload_to=student_application_upload_to,
        storage=private_media_storage,
        blank=True,
    )
    attachment_name = models.CharField(max_length=255, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_student_applications',
    )
    response_note = models.TextField(blank=True)
    internal_note = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['student', 'created_at']),
            models.Index(fields=['category', 'status']),
        ]

    def __str__(self):
        return f'{self.reference} · {self.title}'

    @staticmethod
    def allocate_reference(year=None):
        year = year or timezone.localdate().year
        with transaction.atomic():
            StudentApplicationSequence.objects.bulk_create(
                [StudentApplicationSequence(year=year, last_value=0)],
                ignore_conflicts=True,
            )
            sequence = StudentApplicationSequence.objects.select_for_update().get(year=year)
            sequence.last_value += 1
            sequence.save(update_fields=['last_value'])
            return f'MRC-{year}-{sequence.last_value:05d}'

    def save(self, *args, **kwargs):
        if self.reference:
            return super().save(*args, **kwargs)
        with transaction.atomic():
            self.reference = self.allocate_reference()
            return super().save(*args, **kwargs)


class Center(models.Model):
    """An innovation space people apply to (SRS 4.1); its stock is an inventory ``Location``."""

    name = models.CharField(max_length=160, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    short_name = models.CharField(max_length=60, blank=True)
    description = models.TextField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    room = models.CharField(max_length=120, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    working_hours = models.TextField(blank=True)
    image = models.ImageField(upload_to='centers/', blank=True, null=True)
    location = models.OneToOneField(
        Location, null=True, blank=True, on_delete=models.SET_NULL, related_name='center',
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name


class WorkArea(models.Model):
    class Kind(models.TextChoices):
        TEAM_DESK = 'team_desk', 'Komanda masası'
        MEETING = 'meeting', 'İclas zonası'
        WORKSHOP = 'workshop', 'Emalatxana / iş zonası'
        OTHER = 'other', 'Digər'

    center = models.ForeignKey(Center, on_delete=models.CASCADE, related_name='work_areas')
    name = models.CharField(max_length=160)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TEAM_DESK)
    capacity = models.PositiveSmallIntegerField(default=1)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['center', 'name']
        constraints = [
            models.UniqueConstraint(fields=['center', 'name'], name='unique_work_area_name_per_center'),
            models.CheckConstraint(check=models.Q(capacity__gte=1), name='work_area_capacity_positive'),
        ]

    def __str__(self):
        return f'{self.name} ({self.center})'


class ReservationDetails(models.Model):
    """The space/equipment request behind a ``reservation`` application (SRS 3)."""

    class Mode(models.TextChoices):
        INDIVIDUAL = 'individual', 'Fərdi'
        TEAM = 'team', 'Komanda'

    class Purpose(models.TextChoices):
        EQUIPMENT = 'equipment', 'Avadanlıqdan istifadə'
        TEAM_WORK = 'team_work', 'Komanda işi'
        PROTOTYPE = 'prototype', 'Prototip hazırlamaq'
        PROJECT = 'project', 'Layihə üzərində iş'
        SUPPORT = 'support', 'Mentor / texniki dəstək'

    class ParticipantCategory(models.TextChoices):
        STUDENT = 'student', 'Tələbə'
        STAFF = 'staff', 'Əməkdaş'
        OTHER = 'other', 'Digər'

    class Experience(models.TextChoices):
        NONE = 'none', 'Yoxdur'
        BASIC = 'basic', 'İlkin'
        EXPERIENCED = 'experienced', 'Təcrübəli'

    class Support(models.TextChoices):
        NONE = 'none', 'Lazım deyil'
        BRIEFING = 'briefing', 'İlkin təlimat'
        SPECIALIST = 'specialist', 'Mütəxəssis dəstəyi'

    application = models.OneToOneField(StudentApplication, on_delete=models.CASCADE, related_name='reservation')
    center = models.ForeignKey(Center, on_delete=models.PROTECT, related_name='reservations')
    mode = models.CharField(max_length=12, choices=Mode.choices, default=Mode.INDIVIDUAL)
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    participant_category = models.CharField(max_length=12, choices=ParticipantCategory.choices)
    full_name = models.CharField(max_length=200)
    email = models.EmailField()
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone = models.CharField(max_length=40)
    affiliation = models.CharField(max_length=200, blank=True)
    faculty = models.CharField(max_length=160, blank=True)
    program = models.CharField(max_length=180, blank=True)
    course = models.PositiveSmallIntegerField(null=True, blank=True)
    group_number = models.CharField(max_length=80, blank=True)
    team_name = models.CharField(max_length=160, blank=True)
    team_size = models.PositiveSmallIntegerField(null=True, blank=True)
    objective = models.TextField(blank=True)
    project_link = models.URLField(max_length=500, blank=True)
    other_needs = models.TextField(blank=True)
    experience = models.CharField(max_length=12, choices=Experience.choices, default=Experience.NONE)
    support_need = models.CharField(max_length=12, choices=Support.choices, default=Support.NONE)
    consent_version = models.CharField(max_length=20)
    rules_accepted_at = models.DateTimeField()
    privacy_accepted_at = models.DateTimeField()
    approved_start_at = models.DateTimeField(null=True, blank=True)
    approved_end_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=['center', 'mode'])]
        constraints = [
            models.CheckConstraint(
                check=models.Q(approved_start_at__isnull=True) | models.Q(approved_end_at__gt=models.F('approved_start_at')),
                name='reservation_approved_interval_valid',
            ),
        ]

    def __str__(self):
        return f'{self.application_id} · {self.center}'


class ReservationMember(models.Model):
    details = models.ForeignKey(ReservationDetails, on_delete=models.CASCADE, related_name='members')
    full_name = models.CharField(max_length=200)
    contact = models.CharField(max_length=200, blank=True)
    is_leader = models.BooleanField(default=False)

    class Meta:
        ordering = ['-is_leader', 'id']


class ReservationItem(models.Model):
    """One requested resource: an inventory product (device or consumable) or a work area."""

    details = models.ForeignKey(ReservationDetails, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.PROTECT, related_name='reservation_items')
    work_area = models.ForeignKey(WorkArea, null=True, blank=True, on_delete=models.PROTECT, related_name='reservation_items')
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['id']
        constraints = [
            models.CheckConstraint(
                check=(models.Q(product__isnull=False, work_area__isnull=True)
                       | models.Q(product__isnull=True, work_area__isnull=False)),
                name='reservation_item_one_resource',
            ),
            models.CheckConstraint(check=models.Q(quantity__gte=1), name='reservation_item_quantity_positive'),
        ]


class RequestedSlot(models.Model):
    class Kind(models.TextChoices):
        PREFERRED = 'preferred', 'Üstün tutulan'
        ALTERNATIVE = 'alternative', 'Alternativ'
        EXTRA = 'extra', 'Əlavə interval'

    details = models.ForeignKey(ReservationDetails, on_delete=models.CASCADE, related_name='slots')
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.PREFERRED)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()

    class Meta:
        ordering = ['start_at', 'id']
        constraints = [
            models.CheckConstraint(check=models.Q(end_at__gt=models.F('start_at')), name='requested_slot_valid'),
        ]


class ApplicationEmailChallenge(models.Model):
    """Email proof for a reservation sent without an account (SRS 2: e-poçtun doğrulanması)."""

    email = models.EmailField()
    otp_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['email', 'created_at'])]


class ApplicationTrackingToken(models.Model):
    """Personal, expiring link to one application; only the SHA-256 of the token is kept."""

    application = models.ForeignKey(StudentApplication, on_delete=models.CASCADE, related_name='tracking_tokens')
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class StudentApplicationEvent(models.Model):
    application = models.ForeignKey(StudentApplication, on_delete=models.CASCADE, related_name='events')
    status_from = models.CharField(max_length=20, blank=True)
    status_to = models.CharField(max_length=20)
    note = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='student_application_events',
    )
    visible_to_student = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [
            models.Index(fields=['application', 'created_at']),
        ]

    def __str__(self):
        return f'{self.application_id}: {self.status_from or "—"} → {self.status_to}'

    @property
    def status_to_label(self):
        return StudentApplication.Status(self.status_to).label if self.status_to in StudentApplication.Status.values else self.status_to

    @property
    def status_from_label(self):
        if not self.status_from:
            return ''
        return StudentApplication.Status(self.status_from).label if self.status_from in StudentApplication.Status.values else self.status_from


class PasswordResetChallenge(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='password_reset_challenges',
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    requested_ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['expires_at', 'used_at']),
        ]

    def __str__(self):
        return f'{self.user} ({self.created_at:%Y-%m-%d %H:%M})'


# ── Survey System ──

class Survey(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Qaralama'
        ACTIVE = 'active', 'Aktiv'
        CLOSED = 'closed', 'Bağlı'

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    program = models.ForeignKey(IncubationProgram, null=True, blank=True, on_delete=models.SET_NULL, related_name='surveys')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    deadline = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='created_surveys')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class SurveyQuestion(models.Model):
    class QuestionType(models.TextChoices):
        TEXT = 'text', 'Mətn'
        TEXTAREA = 'textarea', 'Uzun mətn'
        RADIO = 'radio', 'Tək seçim'
        CHECKBOX = 'checkbox', 'Çoxlu seçim'
        NUMBER = 'number', 'Rəqəm'
        RATING = 'rating', 'Reytinq (1-5)'

    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name='questions')
    question_text = models.CharField(max_length=500)
    question_type = models.CharField(max_length=20, choices=QuestionType.choices, default=QuestionType.TEXT)
    choices_json = models.JSONField(default=list, blank=True)
    is_required = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.survey.title} - {self.question_text[:50]}"


class SurveyResponse(models.Model):
    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name='responses')
    respondent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='survey_responses')
    respondent_student = models.ForeignKey('Student', null=True, blank=True, on_delete=models.SET_NULL)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-submitted_at']
        constraints = [
            models.UniqueConstraint(fields=['survey', 'respondent'], name='unique_survey_response')
        ]

    def __str__(self):
        return f"{self.respondent} → {self.survey}"


class SurveyAnswer(models.Model):
    response = models.ForeignKey(SurveyResponse, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(SurveyQuestion, on_delete=models.CASCADE, related_name='answers')
    answer_text = models.TextField(blank=True)
    answer_json = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"Answer to {self.question_id}"
