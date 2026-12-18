"""Innovation spaces (centers) and their bookable work areas, managed by the office (SRS 4.1, 6)."""

from django import forms
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .audit import log_action
from .models import Center, InventoryBalance, Location, Product, WorkArea
from .views_applications import section_required

SECTION = 'applications'


class CenterForm(forms.ModelForm):
    class Meta:
        model = Center
        fields = [
            'name', 'short_name', 'slug', 'location', 'description', 'address', 'room',
            'contact_email', 'contact_phone', 'working_hours', 'sort_order', 'is_active',
        ]
        labels = {
            'name': 'Ad', 'short_name': 'Qısa ad', 'slug': 'Link adı (slug)', 'location': 'İnventar anbarı',
            'description': 'Təsvir', 'address': 'Ünvan', 'room': 'Otaq / mərtəbə', 'contact_email': 'Əlaqə email',
            'contact_phone': 'Əlaqə telefonu', 'working_hours': 'İş saatları', 'sort_order': 'Sıra',
            'is_active': 'Müraciət qəbul edir',
        }
        help_texts = {
            'slug': 'Portal linkində istifadə olunur, məsələn aziinnovation.com/centers/prototip-lab.',
            'location': 'Rezervasiya kataloqu bu anbarın qalığından qurulur.',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'working_hours': forms.Textarea(attrs={'rows': 2, 'placeholder': 'B.e.–Cümə 10:00–18:00'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['location'].queryset = Location.objects.order_by('name')
        if self.instance.pk:
            # links to the space are already out (mail, posters): the slug stays put
            self.fields['slug'].disabled = True


class WorkAreaForm(forms.ModelForm):
    class Meta:
        model = WorkArea
        fields = ['name', 'kind', 'capacity', 'description', 'is_active']
        labels = {'name': 'Ad', 'kind': 'Növ', 'capacity': 'Tutum (nəfər)', 'description': 'Qeyd', 'is_active': 'Aktiv'}

    def __init__(self, *args, center=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.center = center

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        duplicate = WorkArea.objects.filter(center=self.center, name__iexact=name).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError('Bu məkanda eyni adlı zona artıq var.')
        return name


def _stock_summary(center):
    if not center.location_id:
        return {'devices': 0, 'consumables': 0}
    rows = InventoryBalance.objects.filter(
        location_id=center.location_id, quantity__gt=0, product__is_active=True, product__reservable=True,
    )
    return rows.aggregate(
        devices=Count('product', filter=Q(product__tracking_mode=Product.TrackingMode.DEVICE), distinct=True),
        consumables=Count('product', filter=Q(product__tracking_mode=Product.TrackingMode.STOCK), distinct=True),
    )


@section_required(SECTION)
def centers_list(request):
    centers = list(Center.objects.select_related('location').prefetch_related('work_areas'))
    rows = [
        {
            'center': center,
            'areas': sorted(center.work_areas.all(), key=lambda area: (not area.is_active, area.name)),
            'stock': _stock_summary(center),
            'form': WorkAreaForm(center=center, prefix=f'new-{center.pk}', initial={'capacity': 4}),
        }
        for center in centers
    ]
    return render(request, 'warehouse/centers_list.html', {
        'active_page': 'centers',
        'rows': rows,
        'status': request.GET.get('status') or '',
        'kinds': WorkArea.Kind.choices,
    })


@section_required(SECTION)
def center_form(request, pk=None):
    center = get_object_or_404(Center, pk=pk) if pk else None
    form = CenterForm(request.POST or None, instance=center)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()
        log_action(request.user, 'center.update' if center else 'center.create', saved, changes={'fields': form.changed_data})
        return redirect(f'/centers/?status={"updated" if center else "created"}')
    return render(request, 'warehouse/center_form.html', {'active_page': 'centers', 'form': form, 'center': center})


@section_required(SECTION)
@require_POST
def work_area_save(request, center_pk, pk=None):
    center = get_object_or_404(Center, pk=center_pk)
    area = get_object_or_404(WorkArea, pk=pk, center=center) if pk else None
    prefix = f'area-{area.pk}' if area else f'new-{center.pk}'
    form = WorkAreaForm(request.POST, instance=area, center=center, prefix=prefix)
    if not form.is_valid():
        errors = '; '.join(str(message) for messages in form.errors.values() for message in messages)
        return redirect('/centers/?' + _status('invalid', errors))
    saved = form.save(commit=False)
    saved.center = center
    saved.save()
    log_action(request.user, 'work_area.update' if area else 'work_area.create', saved, changes={'fields': form.changed_data})
    return redirect(f'/centers/?status={"area_updated" if area else "area_created"}#center-{center.pk}')


def _status(code, detail):
    from urllib.parse import urlencode

    return urlencode({'status': code, 'detail': detail[:200]})
