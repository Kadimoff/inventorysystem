from django import forms
from .models import (
    Product,
    Team,
    TeamCategory,
    Student,
    StudentRole,
    Skill,
    StudentSkill,
    Idea,
    DeviceAssignment,
    ProductDeletionLog,
    Location,
    Supplier,
    Purchase,
    NewsItem,
    NewsCategory,
)
from django.db.models import Q


def _location_choices():
    names = list(Location.objects.order_by('name').values_list('name', flat=True))
    if 'Əsas Anbar' not in names:
        names = ['Əsas Anbar'] + names
    return [(name, name) for name in names]


class ImportForm(forms.Form):
    file = forms.FileField(widget=forms.ClearableFileInput(attrs={'accept': '.xlsx,.xls,.csv'}))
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
    ]

    category_name = forms.CharField(required=False, label='Kateqoriya')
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
        fields = ['sku', 'name', 'description', 'unit', 'price', 'min_stock', 'image', 'is_active']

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
        fields = ['name', 'startup_names', 'description', 'category', 'color_hex', 'score_percent', 'is_active']
        widgets = {
            'color_hex': forms.TextInput(attrs={'type': 'color'}),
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

    class Meta:
        model = Student
        fields = ['full_name', 'email', 'phone', 'faculty', 'team', 'roles', 'photo', 'notes', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current_team_id = getattr(self.instance, 'team_id', None)
        if current_team_id:
            qs = Team.objects.filter(Q(is_active=True) | Q(id=current_team_id))
        else:
            qs = Team.objects.filter(is_active=True)
        self.fields['team'].queryset = qs
        self.fields['roles'].queryset = StudentRole.objects.all()


class IdeaForm(forms.ModelForm):
    class Meta:
        model = Idea
        fields = ['title', 'description', 'tags', 'team', 'status']
        widgets = {
            'tags': forms.TextInput(attrs={'placeholder': 'məs: AI, robot, hardware'}),
        }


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
