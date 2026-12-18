from django import forms
from .models import (
    Product,
    Category,
    Team,
    TeamCategory,
    Student,
    StudentRole,
    Skill,
    StudentSkill,
    TeamMembership,
    Idea,
    DeviceAssignment,
    ProductDeletionLog,
    Location,
    Supplier,
    Purchase,
    NewsItem,
    NewsCategory,
    IncubationProgram,
    ProgramApplication,
)
from django.db.models import Q


def _location_choices():
    names = list(Location.objects.order_by('name').values_list('name', flat=True))
    if 'Əsas Anbar' not in names:
        names = ['Əsas Anbar'] + names
    return [(name, name) for name in names]


class ImportForm(forms.Form):
    file = forms.FileField(widget=forms.ClearableFileInput(attrs={'accept': '.xlsx,.csv'}))
    default_location = forms.ChoiceField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['default_location'].choices = _location_choices()
        self.fields['default_location'].initial = 'Əsas Anbar'


class ProductForm(forms.ModelForm):
    UNIT_CHOICES = [
        ('', 'Seçin'),
        ('ədəd', 'ədəd'),
        ('m', 'm'),
        ('kg', 'kg'),
        ('l', 'l'),
        ('set', 'set'),
        ('cihaz', 'cihaz'),
    ]

    category = forms.ModelChoiceField(queryset=Category.objects.all(), required=False, label='Kateqoriya')
    unit = forms.ChoiceField(required=False, label='Ölçü vahidi', choices=UNIT_CHOICES)
    location = forms.ChoiceField(required=False, label='Anbar')
    quantity = forms.DecimalField(
        required=False,
        max_digits=12,
        decimal_places=3,
        label='Stok miqdarı (opsional)',
        help_text='Boş buraxsanız stok dəyişməyəcək.',
    )

    class Meta:
        model = Product
        fields = [
            'sku', 'name', 'description', 'category', 'tracking_mode', 'unit', 'price', 'min_stock', 'image',
            'reservable', 'training_required', 'usage_instructions', 'is_active',
        ]
        labels = {
            'reservable': 'Rezervasiya kataloqunda göstər',
            'training_required': 'İstifadədən əvvəl təlim tələb olunur',
            'usage_instructions': 'İstifadə qaydası',
        }
        widgets = {
            'usage_instructions': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Rezervasiya formunda müraciətçiyə göstərilir.'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['location'].choices = _location_choices()
        self.fields['location'].initial = 'Əsas Anbar'
        current_unit = (getattr(self.instance, 'unit', None) or '').strip()
        posted_unit = (self.data.get('unit') or '').strip() if hasattr(self, 'data') else ''
        selected_unit = posted_unit or current_unit
        if selected_unit and selected_unit not in dict(self.fields['unit'].choices):
            self.fields['unit'].choices = [*self.fields['unit'].choices, (selected_unit, selected_unit)]


class ProductSearchForm(forms.Form):
    q = forms.CharField(
        required=False,
        label='Axtarış',
        widget=forms.TextInput(attrs={'class': 'search-input', 'placeholder': 'SKU və ya ad...'}),
    )


class ProductDeleteForm(forms.Form):
    reason = forms.ChoiceField(choices=ProductDeletionLog.Reason.choices, label='Səbəb')
    team = forms.ModelChoiceField(queryset=Team.objects.filter(is_active=True), required=False, label='Komanda')
    note = forms.CharField(required=False, widget=forms.Textarea, label='Qeyd')

    def clean(self):
        cleaned = super().clean()
        reason = cleaned.get('reason')
        team = cleaned.get('team')
        note = cleaned.get('note')
        if reason == ProductDeletionLog.Reason.STARTUP_TEAM and not team:
            self.add_error('team', 'Komanda seçilməlidir.')
        if reason == ProductDeletionLog.Reason.OTHER and not note:
            self.add_error('note', 'Qeyd daxil edin.')
        return cleaned


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = [
            'name', 'startup_names', 'tagline', 'description', 'logo', 'category', 'industry',
            'development_stage', 'contact_email', 'website', 'founded_at', 'color_hex',
            'score_percent', 'is_active',
        ]
        widgets = {
            'color_hex': forms.TextInput(attrs={'type': 'color'}),
            'founded_at': forms.DateInput(attrs={'type': 'date'}),
        }


class StudentForm(forms.ModelForm):
    skills_text = forms.CharField(
        required=False,
        label='Bacarıqlar (vergül ilə)',
        widget=forms.Textarea(attrs={'placeholder': 'Məs: Python, 3D Printing, CAD'}),
    )
    skill_level = forms.ChoiceField(
        choices=StudentSkill.Level.choices,
        required=False,
        label='Bacarıq səviyyəsi',
    )
    roles = forms.ModelMultipleChoiceField(
        queryset=StudentRole.objects.all(),
        required=False,
        label='Rollar',
        widget=forms.SelectMultiple(attrs={'size': 4}),
    )
    teams = forms.ModelMultipleChoiceField(
        queryset=Team.objects.filter(is_active=True), required=False, label='Startuplar',
        widget=forms.SelectMultiple(attrs={'size': 5}),
    )
    primary_team = forms.ModelChoiceField(
        queryset=Team.objects.filter(is_active=True), required=False, label='Əsas startup',
    )

    class Meta:
        model = Student
        fields = [
            'full_name', 'father_name', 'student_card_number', 'group_number', 'faculty',
            'specialty', 'email', 'phone', 'roles', 'photo', 'notes', 'is_active',
        ]

    def __init__(self, *args, allow_account_status=False, **kwargs):
        super().__init__(*args, **kwargs)
        if allow_account_status and self.instance.pk:
            # Not a model field of this form: the view applies a change through
            # registrations.set_student_account_status (RR sync, notice, audit).
            self.fields['account_status'] = forms.ChoiceField(
                choices=Student.AccountStatus.choices,
                initial=self.instance.account_status,
                label='Portal hesabının statusu',
                show_hidden_initial=True,
            )
        current_ids = list(self.instance.team_memberships.values_list('team_id', flat=True)) if self.instance.pk else []
        qs = Team.objects.filter(Q(is_active=True) | Q(id__in=current_ids)).distinct()
        self.fields['teams'].queryset = qs
        self.fields['primary_team'].queryset = qs
        self.fields['roles'].queryset = StudentRole.objects.all()
        if self.instance.pk:
            self.fields['teams'].initial = current_ids or ([self.instance.team_id] if self.instance.team_id else [])
            primary = self.instance.team_memberships.filter(is_primary=True, is_active=True).first()
            self.fields['primary_team'].initial = primary.team_id if primary else self.instance.team_id

    def clean(self):
        cleaned = super().clean()
        teams = cleaned.get('teams')
        primary = cleaned.get('primary_team')
        if primary and teams is not None and primary not in teams:
            self.add_error('primary_team', 'Əsas startup seçilmiş startuplardan biri olmalıdır.')
        return cleaned

    def save(self, commit=True):
        student = super().save(commit=commit)
        if not commit:
            return student
        teams = list(self.cleaned_data.get('teams') or [])
        primary = self.cleaned_data.get('primary_team')
        role = (self.cleaned_data.get('roles') or StudentRole.objects.none()).first()
        selected_ids = {team.id for team in teams}
        student.team_memberships.exclude(team_id__in=selected_ids).update(is_active=False, is_primary=False)
        for team in teams:
            TeamMembership.objects.update_or_create(
                student=student,
                team=team,
                defaults={'is_active': True, 'is_primary': bool(primary and team.id == primary.id), 'role': role},
            )
        student.team = primary or (teams[0] if teams else None)
        student.save(update_fields=['team'])
        return student


class IdeaForm(forms.ModelForm):
    class Meta:
        model = Idea
        fields = [
            'title', 'problem', 'solution', 'target_audience', 'value_proposition',
            'description', 'tags', 'team', 'owner', 'priority', 'score', 'status',
        ]
        widgets = {
            'tags': forms.TextInput(attrs={'placeholder': 'məs: AI, robot, hardware'}),
        }

    def clean_score(self):
        score = self.cleaned_data['score']
        if score > 100:
            raise forms.ValidationError('Bal 0–100 aralığında olmalıdır.')
        return score


class IncubationProgramForm(forms.ModelForm):
    class Meta:
        model = IncubationProgram
        fields = [
            'name', 'summary', 'description', 'cover', 'start_date', 'end_date',
            'application_deadline', 'status', 'max_students', 'max_teams', 'eligibility',
            'format', 'location',
        ]
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'application_deadline': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        }


class ProgramApplicationForm(forms.ModelForm):
    class Meta:
        model = ProgramApplication
        fields = ['team', 'motivation']
        widgets = {'motivation': forms.Textarea(attrs={'rows': 5})}


class HandoverHeaderForm(forms.Form):
    team = forms.ModelChoiceField(queryset=Team.objects.filter(is_active=True), label='Komanda')
    location = forms.ChoiceField(required=False, label='Anbar')
    note = forms.CharField(required=False, widget=forms.Textarea, label='Qeyd (opsional)')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['location'].choices = _location_choices()
        self.fields['location'].initial = 'Əsas Anbar'


class DeviceAssignmentItemForm(forms.Form):
    product = forms.ModelChoiceField(
        queryset=Product.objects.all(),
        required=False,
        label='Məhsul',
        widget=forms.Select(attrs={'class': 'product-select'}),
    )
    quantity = forms.DecimalField(
        required=False,
        max_digits=12,
        decimal_places=0,
        label='Miqdar',
        widget=forms.NumberInput(attrs={'class': 'qty-input', 'step': '1', 'min': '1'}),
    )
    note = forms.CharField(required=False, label='Qeyd')

    def clean(self):
        cleaned = super().clean()
        product = cleaned.get('product')
        quantity = cleaned.get('quantity')

        if product and (quantity is None):
            self.add_error('quantity', 'Miqdar daxil edin.')
        if quantity is not None and not product:
            self.add_error('product', 'Məhsul seçin.')
        if quantity is not None and quantity <= 0:
            self.add_error('quantity', 'Miqdar 0-dan böyük olmalıdır.')
        if quantity is not None and quantity != quantity.to_integral_value():
            self.add_error('quantity', 'Miqdar tam ədəd olmalıdır.')
        return cleaned


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ['name', 'contact_person', 'email', 'phone', 'address', 'notes']


class PurchaseForm(forms.ModelForm):
    receive_now = forms.BooleanField(required=False, label='Dərhal qəbul et')

    class Meta:
        model = Purchase
        fields = ['supplier', 'product', 'quantity', 'unit_price', 'status', 'note']


class NewsItemForm(forms.ModelForm):
    category_name = forms.CharField(
        required=False,
        label='Yeni kateqoriya (opsional)',
        widget=forms.TextInput(attrs={'placeholder': 'Məs: Startup, Xəbər'}),
    )

    class Meta:
        model = NewsItem
        fields = [
            'title',
            'summary',
            'content',
            'category',
            'side',
            'priority',
            'event_date',
            'event_location',
            'event_status',
            'cover',
            'seo_title',
            'seo_description',
            'seo_keywords',
            'is_published',
        ]
        widgets = {
            'event_date': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = NewsCategory.objects.all().order_by('name')
        for key in ['summary', 'content', 'category', 'side', 'priority', 'event_date', 'event_location', 'event_status',
                    'cover', 'seo_title', 'seo_description', 'seo_keywords', 'is_published', 'category_name']:
            if key in self.fields:
                self.fields[key].required = False
