import os
from requests import Session
from requests.exceptions import RequestException

class HttpClient:
    def __init__(self, base_url=None, token=None):
        self.base_url = base_url if base_url else os.environ.get('API_BASE_URL', 'http://127.0.0.1:3443')
        self.session = Session()
        if token:
            self.session.headers.update({'Authorization': f'Bearer {token}'})

    def get(self, path, **kwargs):
        try:
            resp = self.session.get(f"{self.base_url}/{path.lstrip('/')}", **kwargs)
            resp.raise_for_status()
            return resp.json()
        except RequestException as e:
            print(f"HTTP GET error to {self.base_url}/{path}: {e}")
            raise

    def post(self, path, json=None, **kwargs):
        try:
            resp = self.session.post(f"{self.base_url}/{path.lstrip('/')}", json=json, **kwargs)
            resp.raise_for_status()
            return resp.json()
        except RequestException as e:
            print(f"HTTP POST error to {self.base_url}/{path}: {e}")
            raise
    
    # PUT, DELETE metodları da eklenebilir.
