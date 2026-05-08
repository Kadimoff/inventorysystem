"""
Student Startup Community Frontend Compatibility API Layer  (/api/v1/yh/)

Returns JSON shapes identical to the Flask MVP backend so that
frontend/app.js can connect to Django with only two changes:
  1. API_BASE  →  http://127.0.0.1:7777/api/v1/yh
  2. Auth header: "Bearer" → "Token"
"""
import json
import uuid

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.db.models import Count, Q
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET
from rest_framework.authtoken.models import Token

from .api_auth import api_session_or_token_required
from .models import (
    CommunityChannel,
    CommunityDirectMessage,
    CommunityMentionNotification,
    CommunityPost,
    CommunityPostReaction,
    CommunityPostSave,
    Student,
)
from .api_v1 import (
    _can_manage_post,
    _create_mentions_for_post,
    _ensure_default_channel,
    _find_user_by_identifier,
    _is_admin_user,
    _normalize_interest_tags,
    _resolve_or_create_student_for_user,
    _resolve_primary_role,
    _resolve_student_for_user,
)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _ok(data, status=200):
    return JsonResponse(data, status=status, safe=isinstance(data, dict))


def _err(message, status=400):
    return JsonResponse({'error': message}, status=status)


def _optional_user(request):
    """Return authenticated user if any, else None (works without decorator)."""
    if hasattr(request, 'user') and request.user.is_authenticated:
        return request.user
    auth = request.META.get('HTTP_AUTHORIZATION', '')
    if auth.startswith('Token '):
        try:
            return Token.objects.select_related('user').get(key=auth[6:].strip()).user
        except Token.DoesNotExist:
            pass
    return None


def _clamp(value, max_len):
    return (value or '').strip()[:max_len]


def _infer_member_category(student):
    raw = ' '.join([
        student.looking_for_role or '',
        student.interest_tags or '',
        ','.join(r.skill.name for r in student.skills.select_related('skill').all()),
    ]).lower() if student else ''
    if any(token in raw for token in ['figma', 'design', 'ux', 'ui', 'product designer']):
        return 'Design'
    if any(token in raw for token in ['product', 'manager', 'strategy', 'agile']):
        return 'Product'
    if any(token in raw for token in ['growth', 'marketing', 'sales', 'community']):
        return 'Growth'
    if any(token in raw for token in ['ai', 'data', 'nlp', 'tensorflow', 'llm']):
        return 'AI'
    return 'Technology'


def _infer_member_level(student):
    raw = ' '.join([
        student.looking_for_role or '',
        student.bio or '',
        student.interest_tags or '',
    ]).lower() if student else ''
    if any(token in raw for token in ['lead', 'senior', 'advanced', 'founder', 'manager']):
        return 'Advanced'
    if any(token in raw for token in ['junior', 'beginner', 'intern', 'student']):
        return 'Beginner'
    return 'Intermediate'


# ─── Serialisers ──────────────────────────────────────────────────────────────

def _ser_user(user, student=None, *, stats=False):
    """Serialise a Django User+Student into Flask-compatible user dict."""
    if student is None:
        student = _resolve_student_for_user(user)
    name = (student.full_name if student else None) or user.get_full_name().strip() or user.username
    photo_url = ''
    if student and student.photo:
        try:
            photo_url = student.photo.url
        except Exception:
            pass
    skills = ''
    if student:
        skills = ','.join(r.skill.name for r in student.skills.select_related('skill').all())
    post_count = 0
    if stats:
        post_count = CommunityPost.objects.filter(author=user, parent__isnull=True).count()
    return {
        'id': user.id,
        'username': user.username,
        'name': name,
        'email': user.email or '',
        'title': (student.looking_for_role if student else '') or '',
        'company': (student.faculty if student else '') or '',
        'industry': ','.join(_normalize_interest_tags(student.interest_tags if student else '')),
        'category': _infer_member_category(student),
        'level': _infer_member_level(student),
        'location': (student.location if student else '') or '',
        'skills': skills,
        'about': (student.bio if student else '') or '',
        'availability': (student.availability_status if student else '') or '',
        'role': _resolve_primary_role(user),
        'avatar_url': photo_url,
        'cover_url': '',
        'website': (student.website_url if student else '') or '',
        'linkedin': (student.linkedin_url if student else '') or '',
        'github': (student.github_url if student else '') or '',
        'profile_visibility': (student.profile_visibility if student else 'public') or 'public',
        'status': 'active',
        'post_count': post_count,
        'connection_count': 0,
    }


def _ser_post(post, *, viewer=None):
    """Serialise a CommunityPost into Flask-compatible post dict."""
    liked = saved = False
    if viewer and viewer.is_authenticated:
        liked = CommunityPostReaction.objects.filter(post=post, user=viewer).exists()
        saved = CommunityPostSave.objects.filter(post=post, user=viewer).exists()
    author = post.author
    ast = post.author_student
    author_name = (ast.full_name if ast else None) or author.get_full_name().strip() or author.username
    author_photo = ''
    if ast and ast.photo:
        try:
            author_photo = ast.photo.url
        except Exception:
            pass
    image_url = ''
    if post.image:
        try:
            image_url = post.image.url
        except Exception:
            pass
    reaction_count = CommunityPostReaction.objects.filter(post=post).count()
    reply_count = (
        int(post.reply_count) if hasattr(post, 'reply_count')
        else CommunityPost.objects.filter(parent=post).count()
    )
    return {
        'id': post.id,
        'content': post.content,
        'post_type': 'image' if image_url else 'text',
        'media_url': image_url,
        'preview_title': '',
        'preview_subtitle': '',
        'liked': liked,
        'saved': saved,
        'reaction_count': reaction_count,
        'comment_count': reply_count,
        'repost_count': 0,
        'created_at': post.created_at.isoformat(),
        'author': {
            'id': author.id,
            'username': author.username,
            'name': author_name,
            'title': (ast.looking_for_role if ast else '') or '',
            'avatar_url': author_photo,
            'role': _resolve_primary_role(author),
        },
    }


def _ser_message(msg):
    """Serialise a CommunityDirectMessage into Flask-compatible message dict."""
    ss = msg.sender_student
    sender_name = (ss.full_name if ss else None) or msg.sender.get_full_name().strip() or msg.sender.username
    sender_photo = ''
    if ss and ss.photo:
        try:
            sender_photo = ss.photo.url
        except Exception:
            pass
    return {
        'id': msg.id,
        'text': msg.content,
        'sender_id': msg.sender_id,
        'attachment_url': msg.image.url if msg.image else '',
        'attachment_name': '',
        'attachment_mime': '',
        'created_at': msg.created_at.isoformat(),
        'sender': {'id': msg.sender_id, 'name': sender_name, 'avatar_url': sender_photo},
    }


def _ser_conversation(other_user, last_msg=None):
    """Build Flask-compatible conversation dict using other_user.id as conversation id."""
    os_ = _resolve_student_for_user(other_user)
    other_name = (os_.full_name if os_ else None) or other_user.get_full_name().strip() or other_user.username
    other_photo = ''
    if os_ and os_.photo:
        try:
            other_photo = os_.photo.url
        except Exception:
            pass
    last_message = None
    if last_msg:
        last_message = {
            'id': last_msg.id,
            'text': last_msg.content,
            'attachment_name': None,
            'created_at': last_msg.created_at.isoformat(),
        }
    return {
        'id': other_user.id,
        'other_user': {
            'id': other_user.id,
            'username': other_user.username,
            'name': other_name,
            'title': (os_.looking_for_role if os_ else '') or '',
            'avatar_url': other_photo,
        },
        'last_message': last_message,
        'updated_at': (last_msg.created_at if last_msg else timezone.now()).isoformat(),
    }


# ─── Static stubs ─────────────────────────────────────────────────────────────

_TRENDING = [
    {'tag': 'founder-market-fit', 'count': 2100},
    {'tag': 'ai-products', 'count': 1700},
    {'tag': 'remote-teams', 'count': 932},
]
_EVENTS = [
    {'id': 1, 'title': 'Startup hiring salon', 'time': 'Thu · 18:00', 'category': 'Hiring', 'attendees': 184},
    {'id': 2, 'title': 'AI demo evening', 'time': 'Sat · 12:30', 'category': 'AI', 'attendees': 312},
    {'id': 3, 'title': 'Design portfolio review', 'time': 'Tue · 17:00', 'category': 'Design', 'attendees': 96},
]
_JOBS = [
    {'id': 1, 'role': 'Senior Product Designer', 'company': 'Northstar Labs', 'location': 'Remote',
     'job_type': 'Full-time', 'skills': 'Design Systems,Research,SaaS', 'featured': True,
     'applied': False, 'saved': False, 'hidden': False},
    {'id': 2, 'role': 'AI Workflow Engineer', 'company': 'GreenStack', 'location': 'Baku or Remote',
     'job_type': 'Project', 'skills': 'Python,LLM,APIs', 'featured': False,
     'applied': False, 'saved': False, 'hidden': False},
    {'id': 3, 'role': 'Growth Co-founder', 'company': 'MentorMesh', 'location': 'Hybrid',
     'job_type': 'Co-founder', 'skills': 'Growth,Community,B2B', 'featured': False,
     'applied': False, 'saved': False, 'hidden': False},
]
_UPLOAD_ALLOWED = {'pdf', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'txt', 'md',
                   'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'zip', 'mp4', 'mov'}


# ─── Auth endpoints ───────────────────────────────────────────────────────────

@csrf_exempt
def yh_auth_login(request):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    identifier = (payload.get('username') or payload.get('identifier') or '').strip()
    password = (payload.get('password') or '').strip()
    if not identifier or not password:
        return _err('username and password are required', 400)
    user_obj = _find_user_by_identifier(identifier)
    if not user_obj:
        return _err('invalid username or password', 401)
    auth_user = authenticate(request, username=user_obj.username, password=password)
    if not auth_user:
        return _err('invalid username or password', 401)
    token, _ = Token.objects.get_or_create(user=auth_user)
    student = _resolve_student_for_user(auth_user)
    return _ok({'token': token.key, 'user': _ser_user(auth_user, student, stats=True)})


@csrf_exempt
def yh_auth_register(request):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    username = (payload.get('username') or '').strip()
    email = (payload.get('email') or '').strip().lower()
    password = (payload.get('password') or '').strip()
    name = (payload.get('name') or username).strip()
    if not username or not email or len(password) < 6:
        return _err('username, email and password (min 6 chars) are required', 400)
    if User.objects.filter(username=username).exists():
        return _err('username already exists', 409)
    if email and User.objects.filter(email=email).exists():
        return _err('email already exists', 409)
    parts = name.split()
    user = User.objects.create_user(
        username=username, email=email, password=password,
        first_name=parts[0] if parts else username,
        last_name=' '.join(parts[1:]) if len(parts) > 1 else '',
    )
    student = Student.objects.create(
        user=user,
        full_name=name,
        email=email,
        bio=_clamp(payload.get('about'), 2000),
        location=_clamp(payload.get('location'), 120),
        looking_for_role=_clamp(payload.get('title'), 120),
        interest_tags=_clamp(payload.get('skills'), 255),
        is_active=True,
    )
    token, _ = Token.objects.get_or_create(user=user)
    return _ok({'token': token.key, 'user': _ser_user(user, student, stats=True)}, 201)


@csrf_exempt
@api_session_or_token_required
def yh_auth_me(request):
    if request.method != 'GET':
        return _err('method not allowed', 405)
    student = _resolve_or_create_student_for_user(request.user)
    return _ok({'user': _ser_user(request.user, student, stats=True)})


# ─── Profile & Users ──────────────────────────────────────────────────────────

@csrf_exempt
@api_session_or_token_required
def yh_users_me(request):
    if request.method != 'PATCH':
        return _err('method not allowed', 405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    student = _resolve_or_create_student_for_user(request.user)
    _FIELD_MAP = {
        'name': ('full_name', 160),
        'about': ('bio', 2000),
        'title': ('looking_for_role', 120),
        'location': ('location', 120),
        'company': ('faculty', 160),
        'skills': ('interest_tags', 255),
        'website': ('website_url', 200),
        'github': ('github_url', 200),
        'linkedin': ('linkedin_url', 200),
        'availability': ('availability_status', 40),
        'profile_visibility': ('profile_visibility', 20),
    }
    for flask_f, (django_f, max_len) in _FIELD_MAP.items():
        if flask_f in payload:
            setattr(student, django_f, _clamp(payload[flask_f], max_len))
    student.save()
    return _ok({'user': _ser_user(request.user, student, stats=True)})


@csrf_exempt
@api_session_or_token_required
@require_GET
def yh_users_me_posts(request):
    posts = (
        CommunityPost.objects
        .filter(author=request.user, parent__isnull=True)
        .select_related('author', 'author_student')
        .order_by('-created_at')[:20]
    )
    return JsonResponse([_ser_post(p, viewer=request.user) for p in posts], safe=False)


@csrf_exempt
def yh_users_list(request):
    viewer = _optional_user(request)
    qs = Student.objects.filter(is_active=True).select_related('user').prefetch_related('skills__skill')
    q = (request.GET.get('q') or '').strip()
    skill = (request.GET.get('skill') or '').strip()
    location = (request.GET.get('location') or '').strip()
    availability = (request.GET.get('availability') or '').strip()
    category = (request.GET.get('category') or request.GET.get('industry') or '').strip()
    level = (request.GET.get('level') or '').strip()
    if q:
        qs = qs.filter(
            Q(full_name__icontains=q)
            | Q(bio__icontains=q)
            | Q(looking_for_role__icontains=q)
            | Q(interest_tags__icontains=q)
            | Q(skills__skill__name__icontains=q)
        ).distinct()
    if skill:
        qs = qs.filter(Q(skills__skill__name__icontains=skill) | Q(interest_tags__icontains=skill)).distinct()
    if location:
        qs = qs.filter(location__icontains=location)
    if availability:
        qs = qs.filter(availability_status__icontains=availability)
    rows = list(qs.order_by('full_name')[:50])
    result = [_ser_user(s.user, s) for s in rows if s.user_id]
    if category:
        result = [row for row in result if row.get('category', '').lower() == category.lower()]
    if level:
        result = [row for row in result if row.get('level', '').lower() == level.lower()]
    return JsonResponse(result, safe=False)


@csrf_exempt
def yh_users_detail(request, user_id):
    user = User.objects.filter(pk=user_id).first()
    if not user:
        return _err('user not found', 404)
    student = _resolve_student_for_user(user)
    return _ok(_ser_user(user, student, stats=True))


@csrf_exempt
@api_session_or_token_required
@require_GET
def yh_network_suggestions(request):
    student = _resolve_student_for_user(request.user)
    qs = (
        Student.objects.filter(is_active=True)
        .exclude(user_id=request.user.id)
        .select_related('user')
        .prefetch_related('skills__skill')
    )
    if student:
        qs = qs.exclude(pk=student.pk)
    rows = list(qs.order_by('?')[:10])
    return JsonResponse([_ser_user(s.user, s) for s in rows if s.user_id], safe=False)


@csrf_exempt
@api_session_or_token_required
def yh_connections(request):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    return _ok({'connected': True, 'connection_id': payload.get('user_id')})


# ─── Feed & Posts ─────────────────────────────────────────────────────────────

@csrf_exempt
def yh_feed(request):
    viewer = _optional_user(request)
    posts_qs = (
        CommunityPost.objects
        .filter(parent__isnull=True)
        .select_related('author', 'author_student')
        .order_by('-created_at')[:30]
    )
    posts = [_ser_post(p, viewer=viewer) for p in posts_qs]
    return _ok({'posts': posts, 'trending': _TRENDING, 'events': _EVENTS})


@csrf_exempt
@api_session_or_token_required
def yh_posts_create(request):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    content = (payload.get('content') or '').strip()
    if not content:
        return _err('content is required', 400)
    channel = _ensure_default_channel()
    author_student = _resolve_student_for_user(request.user)
    post = CommunityPost.objects.create(
        author=request.user,
        author_student=author_student,
        channel=channel,
        topic_key=CommunityPost.Topic.GENERAL,
        content=content,
    )
    _create_mentions_for_post(post)
    post = CommunityPost.objects.select_related('author', 'author_student').get(pk=post.pk)
    return _ok(_ser_post(post, viewer=request.user), 201)


@csrf_exempt
@api_session_or_token_required
def yh_post_like(request, post_id):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    post = CommunityPost.objects.select_related('author', 'author_student').filter(pk=post_id).first()
    if not post:
        return _err('post not found', 404)
    reaction = CommunityPostReaction.objects.filter(post=post, user=request.user).first()
    if reaction:
        reaction.delete()
        liked = False
    else:
        CommunityPostReaction.objects.create(post=post, user=request.user)
        liked = True
    return _ok({'liked': liked, 'post': _ser_post(post, viewer=request.user)})


@csrf_exempt
@api_session_or_token_required
def yh_post_save(request, post_id):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    post = CommunityPost.objects.filter(pk=post_id).first()
    if not post:
        return _err('post not found', 404)
    if not CommunityPostSave.objects.filter(post=post, user=request.user).exists():
        CommunityPostSave.objects.create(post=post, user=request.user)
    return _ok({'saved': True})


@csrf_exempt
@api_session_or_token_required
@require_GET
def yh_posts_saved(request):
    saves = (
        CommunityPostSave.objects
        .filter(user=request.user)
        .select_related('post__author', 'post__author_student')
        .order_by('-created_at')[:30]
    )
    return JsonResponse([_ser_post(s.post, viewer=request.user) for s in saves], safe=False)


@csrf_exempt
@api_session_or_token_required
def yh_post_comment(request, post_id):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    parent = CommunityPost.objects.select_related('author', 'author_student').filter(pk=post_id).first()
    if not parent:
        return _err('post not found', 404)
    text = (payload.get('text') or '').strip()
    if not text:
        return _err('comment text is required', 400)
    author_student = _resolve_student_for_user(request.user)
    comment = CommunityPost.objects.create(
        author=request.user,
        author_student=author_student,
        channel=parent.channel,
        topic_key=parent.topic_key,
        content=text,
        parent=parent,
    )
    comment = CommunityPost.objects.select_related('author', 'author_student').get(pk=comment.pk)
    parent = CommunityPost.objects.select_related('author', 'author_student').get(pk=post_id)
    return _ok({'comment': _ser_post(comment, viewer=request.user), 'post': _ser_post(parent, viewer=request.user)}, 201)


@csrf_exempt
@api_session_or_token_required
def yh_post_repost(request, post_id):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    source = CommunityPost.objects.filter(pk=post_id).first()
    if not source:
        return _err('post not found', 404)
    extra = (payload.get('content') or '').strip()
    content = extra or f"\U0001f501 {source.content[:200]}"
    channel = _ensure_default_channel()
    author_student = _resolve_student_for_user(request.user)
    post = CommunityPost.objects.create(
        author=request.user,
        author_student=author_student,
        channel=channel,
        topic_key=CommunityPost.Topic.GENERAL,
        content=content,
    )
    post = CommunityPost.objects.select_related('author', 'author_student').get(pk=post.pk)
    return _ok(_ser_post(post, viewer=request.user), 201)


# ─── Communities ─────────────────────────────────────────────────────────────

@csrf_exempt
def yh_communities(request):
    channels = CommunityChannel.objects.filter(is_active=True).order_by('name')
    q = (request.GET.get('q') or '').strip().lower()
    category_filter = (request.GET.get('category') or '').strip().lower()
    images = [
        'https://images.unsplash.com/photo-1556761175-b413da4baf72?auto=format&fit=crop&w=900&q=80',
        'https://images.unsplash.com/photo-1516321318423-f06f85e504b3?auto=format&fit=crop&w=900&q=80',
        'https://images.unsplash.com/photo-1552664730-d307ca884978?auto=format&fit=crop&w=900&q=80',
        'https://images.unsplash.com/photo-1522202176988-66273c2fd55f?auto=format&fit=crop&w=900&q=80',
        'https://images.unsplash.com/photo-1551434678-e076c223a692?auto=format&fit=crop&w=900&q=80',
        'https://images.unsplash.com/photo-1517048676732-d65bc937f952?auto=format&fit=crop&w=900&q=80',
    ]
    result = []
    for index, ch in enumerate(channels):
        post_count = CommunityPost.objects.filter(channel=ch).count()
        category = ch.name
        row = {
            'id': ch.id,
            'name': ch.name,
            'description': ch.description or '',
            'category': category,
            'image_url': images[index % len(images)],
            'member_count': post_count,
            'activity_preview': f'{post_count} posts',
            'joined': False,
            'hidden': False,
        }
        haystack = f"{row['name']} {row['description']} {row['category']}".lower()
        if q and q not in haystack:
            continue
        if category_filter and category_filter not in category.lower():
            continue
        result.append(row)
    return JsonResponse(result, safe=False)


@csrf_exempt
def yh_community_discussions(request, community_id):
    channel = CommunityChannel.objects.filter(pk=community_id, is_active=True).first()
    if not channel:
        return _err('community not found', 404)
    posts = (
        CommunityPost.objects
        .filter(channel=channel, parent__isnull=True)
        .annotate(reply_count=Count('replies'))
        .order_by('-created_at')[:10]
    )
    result = [
        {
            'id': p.id,
            'title': p.content[:80],
            'body': p.content,
            'reply_count': p.reply_count,
            'created_at': p.created_at.isoformat(),
        }
        for p in posts
    ]
    return JsonResponse(result, safe=False)


@csrf_exempt
@api_session_or_token_required
def yh_community_join(request, community_id):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    channel = CommunityChannel.objects.filter(pk=community_id, is_active=True).first()
    if not channel:
        return _err('community not found', 404)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    return _ok({'joined': bool(payload.get('join', True)), 'community': {'id': channel.id, 'name': channel.name}})


# ─── Messaging ────────────────────────────────────────────────────────────────

@csrf_exempt
@api_session_or_token_required
def yh_conversations(request):
    me = request.user

    if request.method == 'GET':
        sent_ids = set(
            CommunityDirectMessage.objects.filter(sender=me).values_list('recipient_id', flat=True)
        )
        recv_ids = set(
            CommunityDirectMessage.objects.filter(recipient=me).values_list('sender_id', flat=True)
        )
        other_ids = list(sent_ids | recv_ids)

        convs = []
        for uid in other_ids:
            other = User.objects.filter(pk=uid).first()
            if not other:
                continue
            last = (
                CommunityDirectMessage.objects
                .filter(Q(sender=me, recipient=other) | Q(sender=other, recipient=me))
                .order_by('-created_at')
                .first()
            )
            convs.append(_ser_conversation(other, last))

        if not convs:
            other = User.objects.exclude(pk=me.id).filter(is_active=True).order_by('id').first()
            if other:
                convs.append(_ser_conversation(other, None))

        convs.sort(key=lambda c: c['updated_at'], reverse=True)
        return JsonResponse(convs, safe=False)

    if request.method == 'POST':
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
        target_id = int(payload.get('user_id') or 0)
        if not target_id or target_id == me.id:
            return _err('valid user_id is required', 400)
        other = User.objects.filter(pk=target_id).first()
        if not other:
            return _err('user not found', 404)
        last = (
            CommunityDirectMessage.objects
            .filter(Q(sender=me, recipient=other) | Q(sender=other, recipient=me))
            .order_by('-created_at')
            .first()
        )
        return _ok(_ser_conversation(other, last), 201)

    return _err('method not allowed', 405)


@csrf_exempt
@api_session_or_token_required
def yh_conversation_messages(request, user_id):
    me = request.user
    other = User.objects.filter(pk=user_id).first()
    if not other:
        return _err('user not found', 404)

    if request.method == 'GET':
        msgs = (
            CommunityDirectMessage.objects
            .filter(Q(sender=me, recipient=other) | Q(sender=other, recipient=me))
            .select_related('sender', 'sender_student', 'recipient', 'recipient_student')
            .order_by('created_at')[:100]
        )
        return JsonResponse([_ser_message(m) for m in msgs], safe=False)

    if request.method == 'POST':
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
        text = (payload.get('text') or '').strip()
        if not text:
            return _err('message text is required', 400)
        sender_student = _resolve_student_for_user(me)
        recipient_student = _resolve_student_for_user(other)
        msg = CommunityDirectMessage.objects.create(
            sender=me, recipient=other,
            sender_student=sender_student, recipient_student=recipient_student,
            content=text,
        )
        msg = CommunityDirectMessage.objects.select_related(
            'sender', 'sender_student', 'recipient', 'recipient_student'
        ).get(pk=msg.pk)
        return _ok(_ser_message(msg), 201)

    return _err('method not allowed', 405)


# ─── Notifications ────────────────────────────────────────────────────────────

@csrf_exempt
@api_session_or_token_required
@require_GET
def yh_notifications(request):
    mentions = (
        CommunityMentionNotification.objects
        .filter(mentioned_user=request.user)
        .select_related('source_post__author')
        .order_by('-id')[:20]
    )
    result = []
    for m in mentions:
        if m.source_post:
            author_name = m.source_post.author.get_full_name().strip() or m.source_post.author.username
            text = f"{author_name} mentioned you in a post"
        else:
            text = 'You were mentioned in a post'
        result.append({'id': m.id, 'text': text, 'is_read': m.is_read})
    return JsonResponse(result, safe=False)


# ─── Search ───────────────────────────────────────────────────────────────────

@csrf_exempt
def yh_search(request):
    viewer = _optional_user(request)
    q = (request.GET.get('q') or '').strip()
    if not q:
        return _ok({'users': [], 'posts': [], 'jobs': [], 'communities': []})

    students = (
        Student.objects.filter(is_active=True)
        .filter(Q(full_name__icontains=q) | Q(bio__icontains=q) | Q(skills__skill__name__icontains=q))
        .distinct().select_related('user').prefetch_related('skills__skill')[:8]
    )
    users = [_ser_user(s.user, s) for s in students if s.user_id]

    posts_qs = (
        CommunityPost.objects
        .filter(content__icontains=q, parent__isnull=True)
        .select_related('author', 'author_student')[:8]
    )
    posts = [_ser_post(p, viewer=viewer) for p in posts_qs]

    communities = [
        {'id': ch.id, 'name': ch.name, 'category': ch.name}
        for ch in CommunityChannel.objects.filter(name__icontains=q, is_active=True)[:8]
    ]

    ql = q.lower()
    jobs = [
        j for j in _JOBS
        if ql in j['role'].lower() or ql in j['company'].lower() or ql in j['skills'].lower()
    ]
    return _ok({'users': users, 'posts': posts, 'jobs': jobs, 'communities': communities})


# ─── File Uploads ─────────────────────────────────────────────────────────────

@csrf_exempt
@api_session_or_token_required
def yh_uploads(request):
    if request.method != 'POST':
        return _err('method not allowed', 405)
    f = request.FILES.get('file')
    if not f or not f.name:
        return _err('file is required', 400)
    ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''
    if ext not in _UPLOAD_ALLOWED:
        return _err('file type not allowed', 415)
    stored = f'yh_uploads/{uuid.uuid4().hex}.{ext}'
    saved_path = default_storage.save(stored, f)
    media_url = getattr(settings, 'MEDIA_URL', '/media/')
    return _ok({'url': f'{media_url}{saved_path}', 'name': f.name,
                'mime': f.content_type or f'application/{ext}', 'size': f.size}, 201)


@csrf_exempt
def yh_upload_serve(request, filename):
    import os
    media_root = getattr(settings, 'MEDIA_ROOT', '')
    filepath = os.path.join(media_root, 'yh_uploads', filename)
    if not os.path.isfile(filepath):
        return _err('file not found', 404)
    return FileResponse(open(filepath, 'rb'))


# ─── Jobs & Events ────────────────────────────────────────────────────────────

@csrf_exempt
def yh_jobs(request):
    q_role = (request.GET.get('role') or '').strip().lower()
    q_loc = (request.GET.get('location') or '').strip().lower()
    q_type = (request.GET.get('type') or '').strip().lower()
    jobs = list(_JOBS)
    if q_role:
        jobs = [j for j in jobs if q_role in j['role'].lower() or q_role in j['skills'].lower()]
    if q_loc:
        jobs = [j for j in jobs if q_loc in j['location'].lower()]
    if q_type:
        jobs = [j for j in jobs if q_type in j['job_type'].lower()]
    return JsonResponse(jobs, safe=False)


@csrf_exempt
def yh_events(request):
    return JsonResponse(_EVENTS, safe=False)


# ─── Admin ────────────────────────────────────────────────────────────────────

@csrf_exempt
@api_session_or_token_required
@require_GET
def yh_admin_overview(request):
    if not _is_admin_user(request.user):
        return _err('admin access required', 403)
    return _ok({
        'users': User.objects.count(),
        'active_users': User.objects.filter(is_active=True).count(),
        'posts': CommunityPost.objects.filter(parent__isnull=True).count(),
        'communities': CommunityChannel.objects.filter(is_active=True).count(),
        'jobs': len(_JOBS),
        'applications': 0,
        'messages': CommunityDirectMessage.objects.count(),
        'saved_posts': CommunityPostSave.objects.count(),
    })


@csrf_exempt
@api_session_or_token_required
def yh_admin_backups(request):
    if not _is_admin_user(request.user):
        return _err('admin access required', 403)
    if request.method == 'GET':
        return JsonResponse([], safe=False)
    if request.method == 'POST':
        return _ok({'created': True, 'backup': {'id': 1, 'reason': 'admin-ui',
                                                  'created_at': timezone.now().isoformat()}}, 201)
    return _err('method not allowed', 405)


@csrf_exempt
@api_session_or_token_required
def yh_admin_post_delete(request, post_id):
    if request.method != 'DELETE':
        return _err('method not allowed', 405)
    if not _is_admin_user(request.user):
        return _err('admin access required', 403)
    post = CommunityPost.objects.filter(pk=post_id).first()
    if not post:
        return _err('post not found', 404)
    post.delete()
    return _ok({'deleted': True})


@csrf_exempt
@api_session_or_token_required
def yh_admin_jobs(request):
    if not _is_admin_user(request.user):
        return _err('admin access required', 403)
    if request.method == 'POST':
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
        job = {
            'id': len(_JOBS) + 1,
            'role': _clamp(payload.get('role'), 200),
            'company': _clamp(payload.get('company'), 200),
            'location': _clamp(payload.get('location'), 120) or 'Remote',
            'job_type': _clamp(payload.get('job_type'), 60) or 'Full-time',
            'skills': _clamp(payload.get('skills'), 255),
            'featured': bool(payload.get('featured')),
            'applied': False, 'saved': False, 'hidden': False,
        }
        return _ok(job, 201)
    return _err('method not allowed', 405)


@csrf_exempt
@api_session_or_token_required
def yh_admin_job_patch(request, job_id):
    if request.method != 'PATCH':
        return _err('method not allowed', 405)
    if not _is_admin_user(request.user):
        return _err('admin access required', 403)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    return _ok({'id': job_id, 'hidden': bool(payload.get('hidden', True))})


@csrf_exempt
@api_session_or_token_required
def yh_admin_community_delete(request, community_id):
    if request.method != 'DELETE':
        return _err('method not allowed', 405)
    if not _is_admin_user(request.user):
        return _err('admin access required', 403)
    channel = CommunityChannel.objects.filter(pk=community_id).first()
    if not channel:
        return _err('community not found', 404)
    channel.is_active = False
    channel.save()
    return _ok({'deleted': True})
