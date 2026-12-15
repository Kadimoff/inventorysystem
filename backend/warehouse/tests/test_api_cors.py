from django.test import TestCase, override_settings


@override_settings(
    API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
    API_CORS_ALLOW_CREDENTIALS=True,
)
class ApiCorsMiddlewareTests(TestCase):
    def test_preflight_allowed_origin_returns_204(self):
        response = self.client.options(
            '/api/v2/products/',
            HTTP_ORIGIN='https://frontend.example',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response['Access-Control-Allow-Origin'], 'https://frontend.example')
        self.assertIn('GET', response['Access-Control-Allow-Methods'])
        self.assertIn('Authorization', response['Access-Control-Allow-Headers'])

    def test_preflight_denied_for_unknown_origin(self):
        response = self.client.options(
            '/api/v2/products/',
            HTTP_ORIGIN='https://evil.example',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
        )
        self.assertEqual(response.status_code, 403)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'cors_origin_denied')

    def test_api_response_includes_cors_headers_for_allowed_origin(self):
        response = self.client.get(
            '/api/v2/health/',
            HTTP_ORIGIN='https://frontend.example',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Access-Control-Allow-Origin'], 'https://frontend.example')
        self.assertEqual(response['Access-Control-Allow-Credentials'], 'true')
        self.assertIn('X-RateLimit-Limit', response['Access-Control-Expose-Headers'])
