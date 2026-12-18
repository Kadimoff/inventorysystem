"""Home-page spotlight (the featured block under the portal hero), edited from Kontent mərkəzi."""

from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .audit import log_action
from .models import HomeSpotlight
from .views import superuser_required_403

MAX_IMAGE_BYTES = 5 * 1024 * 1024
LIST_URL = '/content-admin/?tab=spotlight'


class HomeSpotlightForm(forms.ModelForm):
    class Meta:
        model = HomeSpotlight
        fields = ['eyebrow', 'title', 'summary', 'content', 'media', 'link_label', 'link_url', 'is_active']
        labels = {
            'eyebrow': 'Etiket', 'title': 'Başlıq', 'summary': 'Qısa mətn', 'content': 'Əlavə mətn',
            'media': 'Şəkil', 'link_label': 'Düymənin yazısı', 'link_url': 'Düymənin linki',
            'is_active': 'Ana səhifədə göstər',
        }
        help_texts = {
            'eyebrow': 'Başlığın üstündəki qısa söz, məsələn TEKNOFEST.',
            'summary': 'Bir-iki cümlə, 320 simvola qədər.',
            'media': 'JPG, PNG və ya WebP, 5 MB-a qədər. Şəkil kəsilmədən göstərilir, afişa da ola bilər.',
            'link_url': 'Saytdakı səhifə (/rezervasiya) və ya https:// ilə başlayan ünvan.',
            'is_active': 'Seçilsə, digər spotlight-lar ana səhifədən çıxır.',
        }
        widgets = {
            'content': forms.Textarea(attrs={'rows': 4}),
            'summary': forms.Textarea(attrs={'rows': 2, 'maxlength': 320}),
        }

    def clean_link_url(self):
        url = (self.cleaned_data.get('link_url') or '').strip()
        if not url:
            return ''
        if url.startswith('/') and not url.startswith('//'):
            return url
        if url.lower().startswith('https://') and len(url) > len('https://'):
            return url
        raise forms.ValidationError('Link / ilə (saytdakı səhifə) və ya https:// ilə başlamalıdır.')

    def clean_media(self):
        media = self.cleaned_data.get('media')
        if media and getattr(media, 'size', 0) > MAX_IMAGE_BYTES:
            raise forms.ValidationError('Şəkil 5 MB-dan böyük ola bilməz.')
        return media

    def clean(self):
        data = super().clean()
        if data.get('link_label') and not data.get('link_url'):
            self.add_error('link_url', 'Düymənin yazısı var, linki yoxdur.')
        return data


@login_required
@superuser_required_403
def spotlight_form(request, pk=None):
    spotlight = get_object_or_404(HomeSpotlight, pk=pk) if pk else None
    form = HomeSpotlightForm(request.POST or None, request.FILES or None, instance=spotlight)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            item = form.save(commit=False)
            item.updated_by = request.user
            item.save()
            if item.is_active:
                HomeSpotlight.objects.filter(is_active=True).exclude(pk=item.pk).update(is_active=False)
        log_action(request.user, 'spotlight.edit' if spotlight else 'spotlight.create', item,
                   changes={'title': item.title, 'is_active': item.is_active}, request=request)
        return redirect(f"{LIST_URL}&status={'updated' if spotlight else 'created'}")
    return render(request, 'warehouse/spotlight_form.html', {
        'active_page': 'content_admin',
        'form': form,
        'spotlight': spotlight,
    })


@login_required
@superuser_required_403
@require_POST
def spotlight_delete(request, pk):
    spotlight = get_object_or_404(HomeSpotlight, pk=pk)
    title = spotlight.title
    spotlight.delete()
    log_action(request.user, 'spotlight.delete', None, changes={'title': title}, request=request)
    return redirect(f'{LIST_URL}&status=deleted')
