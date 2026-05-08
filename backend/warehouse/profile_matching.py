import hashlib
import math
import re

from django.conf import settings


TOKEN_SPLIT_RE = re.compile(r'[^a-zA-Z0-9_+#.-]+')


def embedding_dim():
    raw = getattr(settings, 'PROFILE_EMBEDDING_DIM', 128)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = 128
    return max(value, 32)


def _tokenize(text):
    if not text:
        return []
    tokens = []
    for raw_token in TOKEN_SPLIT_RE.split(str(text).lower()):
        token = (raw_token or '').strip()
        if len(token) >= 2:
            tokens.append(token)
    return tokens


def student_profile_text(student):
    chunks = [
        student.full_name or '',
        student.faculty or '',
        student.bio or '',
        student.location or '',
        student.looking_for_role or '',
        student.interest_tags or '',
        student.availability_status or '',
    ]
    for rel in student.skills.select_related('skill').all():
        chunks.append(rel.skill.name or '')
        chunks.append(rel.level or '')
    return ' '.join([chunk for chunk in chunks if chunk]).strip()


def _normalized(vector):
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        return [0.0 for _ in vector]
    return [value / norm for value in vector]


def _hashed_index(token, dim):
    digest = hashlib.sha1(token.encode('utf-8')).digest()
    value = int.from_bytes(digest[:4], 'big', signed=False)
    return value % dim


def _hashed_sign(token):
    digest = hashlib.sha1(f'sign:{token}'.encode('utf-8')).digest()
    return 1.0 if (digest[0] % 2 == 0) else -1.0


def build_embedding_from_text(text, *, dim=None):
    vector_dim = dim or embedding_dim()
    vector = [0.0 for _ in range(vector_dim)]
    tokens = _tokenize(text)
    if not tokens:
        return vector

    token_counts = {}
    for token in tokens:
        token_counts[token] = token_counts.get(token, 0) + 1

    for token, count in token_counts.items():
        idx = _hashed_index(token, vector_dim)
        sign = _hashed_sign(token)
        weight = 1.0 + math.log1p(float(count))
        vector[idx] += sign * weight

    normalized = _normalized(vector)
    return [round(value, 8) for value in normalized]


def compute_student_embedding(student):
    return build_embedding_from_text(student_profile_text(student))


def parse_embedding(raw_vector):
    if not isinstance(raw_vector, list):
        return []
    parsed = []
    for item in raw_vector:
        try:
            parsed.append(float(item))
        except (TypeError, ValueError):
            continue
    return parsed


def cosine_similarity(vec_a, vec_b):
    if not vec_a or not vec_b:
        return 0.0
    length = min(len(vec_a), len(vec_b))
    if length <= 0:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for idx in range(length):
        a = float(vec_a[idx])
        b = float(vec_b[idx])
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    score = dot / math.sqrt(norm_a * norm_b)
    if score > 1.0:
        return 1.0
    if score < -1.0:
        return -1.0
    return score
