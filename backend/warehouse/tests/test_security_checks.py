from django.core.checks import run_checks
from django.test import SimpleTestCase, override_settings


class SecurityChecksTests(SimpleTestCase):
    @override_settings(
        DEBUG=False,
        SECRET_KEY='dev-secret-key',
        ALLOWED_HOSTS=['example.com'],
        WAREHOUSE_RUN_SECURITY_CHECKS_IN_TESTS=True,
    )
    def test_default_secret_key_in_production_raises_error(self):
        check_ids = {item.id for item in run_checks(tags=['security'])}
        self.assertIn('warehouse.E001', check_ids)

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=[],
        WAREHOUSE_RUN_SECURITY_CHECKS_IN_TESTS=True,
    )
    def test_empty_allowed_hosts_in_production_raises_error(self):
        check_ids = {item.id for item in run_checks(tags=['security'])}
        self.assertIn('warehouse.E002', check_ids)

    @override_settings(
        DEBUG=True,
        API_CORS_ALLOWED_ORIGINS=['*'],
        API_CORS_ALLOW_CREDENTIALS=True,
        WAREHOUSE_RUN_SECURITY_CHECKS_IN_TESTS=True,
    )
    def test_wildcard_origin_with_credentials_raises_error(self):
        check_ids = {item.id for item in run_checks(tags=['security'])}
        self.assertIn('warehouse.E003', check_ids)

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_CORS_ALLOW_CREDENTIALS=True,
        WAREHOUSE_RUN_SECURITY_CHECKS_IN_TESTS=True,
    )
    def test_valid_security_configuration_has_no_custom_errors(self):
        check_ids = {item.id for item in run_checks(tags=['security'])}
        self.assertNotIn('warehouse.E001', check_ids)
        self.assertNotIn('warehouse.E002', check_ids)
        self.assertNotIn('warehouse.E003', check_ids)
