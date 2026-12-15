"""Operator panel: announcements ("Elanlar").

Announcements are ``NewsItem`` rows with ``content_type='announcement'``.  The
list/create/edit/delete screens reuse the news/events form and save helpers;
unlike news/events (superuser only) they are guarded by the
``announcements_admin`` web section, which operators get by default.
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .audit import log_action
from .models import NewsItem
from .views import _build_news_item_form, _save_news_item_from_form
from .views_applications import section_required


SECTION = 'announcements_admin'
LIST_URL = '/announcements-admin/'
CONTENT_TYPE = NewsItem.ContentType.ANNOUNCEMENT


@section_required(SECTION)
def announcements_list(request):
    q = (request.GET.get('q') or '').strip()
    qs = NewsItem.objects.select_related('category', 'created_by', 'updated_by').filter(content_type=CONTENT_TYPE)
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(summary__icontains=q)
            | Q(content__icontains=q)
            | Q(category__name__icontains=q)
        )
    return render(request, 'warehouse/news_items_list.html', {
        'active_page': 'announcements_admin',
        'page_title': 'Elanlar',
        'items': qs.order_by('-priority', '-created_at')[:200],
        'q': q,
        'create_url': f'{LIST_URL}new/',
        'edit_url_prefix': LIST_URL,
        'delete_url_prefix': LIST_URL,
        'list_url': LIST_URL,
    })


@section_required(SECTION)
def announcement_create(request):
    form = _build_news_item_form(request=request)
    if request.method == 'POST' and form.is_valid():
        item = _save_news_item_from_form(form=form, request_user=request.user, content_type=CONTENT_TYPE)
        log_action(
            request.user,
            'announcement.create',
            item,
            changes={'content_type': item.content_type, 'title': item.title},
            request=request,
        )
        return redirect(f'{LIST_URL}?status=created')
    return render(request, 'warehouse/news_item_form.html', {
        'active_page': 'announcements_admin',
        'form': form,
        'page_title': 'Elan əlavə et',
        'mode': 'create',
        'back_url': LIST_URL,
        'item_type': 'announcement',
    })


@section_required(SECTION)
def announcement_edit(request, pk):
    item = get_object_or_404(NewsItem, pk=pk, content_type=CONTENT_TYPE)
    form = _build_news_item_form(request=request, instance=item)
    if request.method == 'POST' and form.is_valid():
        old_title = item.title
        item = _save_news_item_from_form(form=form, request_user=request.user, content_type=CONTENT_TYPE)
        log_action(
            request.user,
            'announcement.edit',
            item,
            changes={'title': {'from': old_title, 'to': item.title}},
            request=request,
        )
        return redirect(f'{LIST_URL}?status=updated')
    return render(request, 'warehouse/news_item_form.html', {
        'active_page': 'announcements_admin',
        'form': form,
        'page_title': 'Elanı redaktə et',
        'mode': 'edit',
        'item': item,
        'back_url': LIST_URL,
        'item_type': 'announcement',
    })


@section_required(SECTION)
def announcement_delete(request, pk):
    item = get_object_or_404(NewsItem, pk=pk, content_type=CONTENT_TYPE)
    if request.method == 'POST':
        log_action(request.user, 'announcement.delete', item, changes={'title': item.title}, request=request)
        item.delete()
        return redirect(f'{LIST_URL}?status=deleted')
    return render(request, 'warehouse/news_item_delete.html', {
        'active_page': 'announcements_admin',
        'page_title': 'Elanı sil',
        'item': item,
        'back_url': LIST_URL,
    })
