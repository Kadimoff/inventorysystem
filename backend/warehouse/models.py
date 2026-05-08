from decimal import Decimal
from django.conf import settings
from django.utils import timezone
from django.utils.text import slugify
from django.db import models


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
    title = models.CharField(max_length=180)
    summary = models.CharField(max_length=320, blank=True)
    content = models.TextField(blank=True)
    media = models.ImageField(upload_to='home/', blank=True, null=True)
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
    sku = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name='products')
    unit = models.CharField(max_length=32, blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    min_stock = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal('0.000'))
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    barcode_token = models.CharField(max_length=32, unique=True, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.sku} - {self.name}"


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
    class AvailabilityStatus(models.TextChoices):
        OPEN = 'open', 'Açıq'
        PART_TIME = 'part_time', 'Part-time'
        NOT_AVAILABLE = 'not_available', 'Mövcud deyil'

    class ProfileVisibility(models.TextChoices):
        PUBLIC = 'public', 'Public'
        COMMUNITY = 'community', 'Community'
        PRIVATE = 'private', 'Private'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='student_profile')
    full_name = models.CharField(max_length=160)
    father_name = models.CharField(max_length=160, blank=True)
    student_card_number = models.CharField(max_length=64, blank=True, default='', db_index=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    faculty = models.CharField(max_length=160, blank=True)
    bio = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    looking_for_role = models.CharField(max_length=120, blank=True)
    availability_status = models.CharField(
        max_length=20,
        choices=AvailabilityStatus.choices,
        default=AvailabilityStatus.OPEN,
    )
    github_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    website_url = models.URLField(blank=True)
    interest_tags = models.CharField(max_length=255, blank=True)
    profile_embedding = models.JSONField(default=list, blank=True)
    profile_embedding_updated_at = models.DateTimeField(null=True, blank=True)
    profile_visibility = models.CharField(
        max_length=20,
        choices=ProfileVisibility.choices,
        default=ProfileVisibility.COMMUNITY,
    )
    is_verified_profile = models.BooleanField(default=False)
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


class MatrixDirectConversation(models.Model):
    user_low = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='matrix_dm_low_conversations',
    )
    user_high = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='matrix_dm_high_conversations',
    )
    matrix_room_id = models.CharField(max_length=255, unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='matrix_direct_conversations_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['user_low', 'user_high'], name='uniq_matrix_direct_conversation_pair'),
        ]
        indexes = [
            models.Index(fields=['user_low', 'user_high']),
        ]

    def __str__(self):
        return f"{self.user_low_id}:{self.user_high_id}:{self.matrix_room_id}"


class CommunityPost(models.Model):
    class Topic(models.TextChoices):
        GENERAL = 'general', 'Ümumi'
        AI = 'ai', 'Süni İntellekt'
        FRONTEND = 'frontend', 'Frontend'
        STARTUP = 'startup', 'Startup'
        DATA = 'data', 'Data'
        HARDWARE = 'hardware', 'Hardware'

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='community_posts',
    )
    author_student = models.ForeignKey(
        Student,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='community_posts',
    )
    channel = models.ForeignKey(
        'CommunityChannel',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='posts',
    )
    topic_key = models.CharField(
        max_length=32,
        choices=Topic.choices,
        default=Topic.GENERAL,
        db_index=True,
    )
    content = models.TextField()
    image = models.ImageField(upload_to='community/', blank=True, null=True)
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='replies',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['parent', 'created_at']),
            models.Index(fields=['author', 'created_at']),
            models.Index(fields=['topic_key', 'created_at']),
        ]

    def __str__(self):
        return f"{self.author} @ {self.created_at:%Y-%m-%d %H:%M}"


class CommunityChannel(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.CharField(max_length=255, blank=True)
    access_code_hash = models.CharField(max_length=128, blank=True, default='')
    access_code_plain = models.CharField(max_length=64, blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='community_channels_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class MatrixWorkspaceRoom(models.Model):
    class Kind(models.TextChoices):
        ROOM = 'room', 'Otaq'
        CHANNEL = 'channel', 'Kanal'

    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.CHANNEL, db_index=True)
    matrix_room_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=120)
    topic = models.CharField(max_length=255, blank=True, default='')
    is_private = models.BooleanField(default=True)
    access_code_hash = models.CharField(max_length=128, blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='matrix_workspace_rooms_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['kind', 'is_active', 'created_at']),
            models.Index(fields=['created_by', 'created_at']),
        ]

    def __str__(self):
        return f"{self.kind}:{self.name}"


class MatrixWorkspaceMembership(models.Model):
    class Role(models.TextChoices):
        OWNER = 'owner', 'Owner'
        MODERATOR = 'moderator', 'Moderator'
        MEMBER = 'member', 'Member'

    workspace = models.ForeignKey(
        MatrixWorkspaceRoom,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='matrix_workspace_memberships',
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['workspace', 'user'], name='uniq_matrix_workspace_membership'),
        ]
        indexes = [
            models.Index(fields=['workspace', 'role', 'is_active']),
            models.Index(fields=['user', 'role', 'is_active']),
        ]

    def __str__(self):
        return f"{self.workspace_id}:{self.user_id}:{self.role}"


class MatrixWorkspaceArchiveEntry(models.Model):
    workspace = models.ForeignKey(
        MatrixWorkspaceRoom,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='archive_entries',
    )
    matrix_room_id = models.CharField(max_length=255, db_index=True)
    kind = models.CharField(max_length=20, default=MatrixWorkspaceRoom.Kind.ROOM)
    name = models.CharField(max_length=120)
    topic = models.CharField(max_length=255, blank=True, default='')
    is_private = models.BooleanField(default=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='matrix_workspace_archive_entries',
    )
    reason = models.CharField(max_length=300, blank=True, default='')
    deleted_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-deleted_at']
        indexes = [
            models.Index(fields=['deleted_at']),
            models.Index(fields=['matrix_room_id', 'deleted_at']),
        ]

    def __str__(self):
        return f"{self.matrix_room_id}:{self.deleted_at.isoformat() if self.deleted_at else ''}"


class CommunityMentionNotification(models.Model):
    mentioned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='community_mention_notifications',
    )
    mentioned_student = models.ForeignKey(
        Student,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='community_mention_notifications',
    )
    source_post = models.ForeignKey(
        CommunityPost,
        on_delete=models.CASCADE,
        related_name='mention_notifications',
    )
    source_author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='community_mention_notifications_sent',
    )
    source_author_student = models.ForeignKey(
        Student,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='community_mention_notifications_sent',
    )
    channel = models.ForeignKey(
        CommunityChannel,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='mention_notifications',
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['mentioned_user', 'source_post'],
                name='unique_community_mention_user_post',
            ),
        ]
        indexes = [
            models.Index(fields=['mentioned_user', 'is_read', 'created_at']),
            models.Index(fields=['source_post', 'created_at']),
            models.Index(fields=['channel', 'created_at']),
        ]

    def __str__(self):
        return f"@{self.mentioned_user} in post {self.source_post_id}"


class CommunityDirectMessage(models.Model):
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_direct_messages',
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_direct_messages',
    )
    sender_student = models.ForeignKey(
        Student,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='sent_direct_messages',
    )
    recipient_student = models.ForeignKey(
        Student,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='received_direct_messages',
    )
    content = models.TextField(blank=True)
    image = models.ImageField(upload_to='community/direct/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['sender', 'recipient', 'created_at']),
            models.Index(fields=['recipient', 'created_at']),
        ]

    def __str__(self):
        return f"{self.sender} -> {self.recipient} @ {self.created_at:%Y-%m-%d %H:%M}"


class CommunityPostReaction(models.Model):
    post = models.ForeignKey(CommunityPost, on_delete=models.CASCADE, related_name='reactions')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='post_reactions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('post', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user} liked post #{self.post_id}"


class CommunityPostSave(models.Model):
    post = models.ForeignKey(CommunityPost, on_delete=models.CASCADE, related_name='saves')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_community_posts')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('post', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user} saved post #{self.post_id}"


class Idea(models.Model):
    class Status(models.TextChoices):
        NEW = 'NEW', 'Yeni'
        IN_PROGRESS = 'IN_PROGRESS', 'İcrada'
        ON_HOLD = 'ON_HOLD', 'Gözləmədə'
        DONE = 'DONE', 'Bitdi'

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    tags = models.CharField(max_length=255, blank=True)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='ideas')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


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
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name='notifications')
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_read', 'created_at']),
            models.Index(fields=['product', 'created_at']),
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


class StudentSubmission(models.Model):
    class SubmissionType(models.TextChoices):
        NEWS = 'news', 'Xəbər'
        EVENT = 'event', 'Tədbir'
        RESOURCE = 'resource', 'Resurs'
        HELP = 'help', 'Kömək'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Gözləyir'
        APPROVED = 'approved', 'Təsdiqləndi'
        REJECTED = 'rejected', 'Rədd edildi'

    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_submissions',
    )
    submitted_student = models.ForeignKey(
        Student,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='submissions',
    )
    submission_type = models.CharField(max_length=16, choices=SubmissionType.choices, default=SubmissionType.NEWS)
    title = models.CharField(max_length=220)
    summary = models.CharField(max_length=320, blank=True)
    content = models.TextField(blank=True)
    category_name = models.CharField(max_length=120, blank=True)
    cover = models.ImageField(upload_to='submissions/', blank=True, null=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    moderation_note = models.TextField(blank=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='moderated_submissions',
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['submitted_by', 'status', 'created_at']),
            models.Index(fields=['submission_type', 'status', 'created_at']),
        ]

    def __str__(self):
        return self.title


class CommunityReport(models.Model):
    class Category(models.TextChoices):
        SPAM = 'spam', 'Spam'
        HARASSMENT = 'harassment', 'Təhqir'
        ILLEGAL = 'illegal', 'Qanunsuz məzmun'
        OFFTOPIC = 'offtopic', 'Mövzudan kənar'
        OTHER = 'other', 'Digər'

    class Status(models.TextChoices):
        OPEN = 'open', 'Açıq'
        RESOLVED = 'resolved', 'Həll edildi'
        IGNORED = 'ignored', 'Nəzərə alınmadı'

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='community_reports',
    )
    post = models.ForeignKey(
        CommunityPost,
        on_delete=models.CASCADE,
        related_name='reports',
    )
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    reason_text = models.CharField(max_length=320, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='resolved_community_reports',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['reporter', 'post'], name='unique_reporter_post_report'),
        ]
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['post', 'created_at']),
            models.Index(fields=['reporter', 'created_at']),
        ]

    def __str__(self):
        return f"Report#{self.id} -> Post#{self.post_id}"


class ModerationQueueItem(models.Model):
    class TargetType(models.TextChoices):
        STUDENT_SUBMISSION = 'student_submission', 'Student Submission'
        COMMUNITY_REPORT = 'community_report', 'Community Report'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Gözləyir'
        APPROVED = 'approved', 'Təsdiqləndi'
        REJECTED = 'rejected', 'Rədd edildi'

    target_type = models.CharField(max_length=30, choices=TargetType.choices)
    target_id = models.PositiveBigIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    priority = models.PositiveSmallIntegerField(default=50)
    reason_code = models.CharField(max_length=40, blank=True)
    reason_text = models.TextField(blank=True)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='moderation_queue_reported',
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='moderation_queue_assigned',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority', 'created_at']
        indexes = [
            models.Index(fields=['status', 'priority', 'created_at']),
            models.Index(fields=['target_type', 'target_id']),
            models.Index(fields=['assignee', 'status', 'created_at']),
        ]

    def __str__(self):
        return f"{self.target_type}#{self.target_id} ({self.status})"


class ModerationActionLog(models.Model):
    queue_item = models.ForeignKey(
        ModerationQueueItem,
        on_delete=models.CASCADE,
        related_name='actions',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='moderation_actions',
    )
    action = models.CharField(max_length=40)
    from_status = models.CharField(max_length=16, blank=True)
    to_status = models.CharField(max_length=16, blank=True)
    reason_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['queue_item', 'created_at']),
            models.Index(fields=['actor', 'created_at']),
            models.Index(fields=['action', 'created_at']),
        ]

    def __str__(self):
        return f"{self.action} -> {self.queue_item_id}"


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
