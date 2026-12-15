from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from warehouse.client_ip import client_ip


class ClientIpTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def _request(self, remote='10.0.0.5', forwarded=None):
        meta = {'REMOTE_ADDR': remote}
        if forwarded is not None:
            meta['HTTP_X_FORWARDED_FOR'] = forwarded
        return self.factory.get('/api/v2/health/', **meta)

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_without_trusted_proxies_the_header_is_ignored(self):
        self.assertEqual(client_ip(self._request(forwarded='1.2.3.4')), '10.0.0.5')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_one_proxy_takes_the_entry_it_appended(self):
        # client forged "6.6.6.6"; nginx appended the real peer 203.0.113.9
        request = self._request(remote='172.18.0.3', forwarded='6.6.6.6, 203.0.113.9')
        self.assertEqual(client_ip(request), '203.0.113.9')

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_proxies_take_the_second_entry_from_the_right(self):
        request = self._request(remote='172.18.0.3', forwarded='6.6.6.6, 198.51.100.7, 172.18.0.2')
        self.assertEqual(client_ip(request), '198.51.100.7')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_missing_or_garbage_header_falls_back_to_the_peer(self):
        self.assertEqual(client_ip(self._request(remote='172.18.0.3')), '172.18.0.3')
        self.assertEqual(client_ip(self._request(remote='172.18.0.3', forwarded='not-an-ip')), '172.18.0.3')

    def test_garbage_peer_is_none(self):
        self.assertIsNone(client_ip(self._request(remote='')))


@override_settings(API_RATE_LIMIT_PER_MINUTE=2, TRUSTED_PROXY_COUNT=0)
class RateLimitSpoofingTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_forged_forwarded_for_does_not_open_a_fresh_bucket(self):
        codes = [
            self.client.get('/api/v2/health/', HTTP_X_FORWARDED_FOR=f'10.9.9.{n}').status_code
            for n in range(3)
        ]
        self.assertEqual(codes[:2], [200, 200])
        self.assertEqual(codes[2], 429)
