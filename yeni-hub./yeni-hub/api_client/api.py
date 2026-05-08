import os
from api_client.http_client import HttpClient
from api_client.models import User, Post

class ApiClient:
    def __init__(self, base_url=None):
        self.http = HttpClient(base_url)

    def health(self):
        return self.http.get('health')

    def login(self, username, password):
        data = self.http.post('auth/login', json={'username': username, 'password': password})
        return User(**data['user'])

    def get_users(self):
        data = self.http.get('users')
        return [User(**u) for u in data]

    def create_user(self, profile):
        data = self.http.post('auth/register', json=profile)
        return User(**data['user'])

    def get_posts(self):
        data = self.http.get('posts')
        return data
