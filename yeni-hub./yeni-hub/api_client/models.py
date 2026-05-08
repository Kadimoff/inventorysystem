from dataclasses import dataclass

@dataclass
class User:
    id: int
    username: str
    name: str = ''
    email: str = ''
    phone: str = ''
    title: str = ''
    company: str = ''
    industry: str = ''
    location: str = ''
    website: str = ''
    about: str = ''
    skills: str = ''
    linkedin: str = ''
    github: str = ''
    x_profile: str = ''
    instagram: str = ''
    role: str = 'member'
    status: str = 'active'
    availability: str = ''
    avatar_url: str = ''
    cover_url: str = ''
    post_count: int = 0
    connection_count: int = 0

@dataclass
class Post:
    id: int
    user_id: int
    content: str
    timestamp: str = ''
