from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class FakeProvidersTestRunner(DiscoverRunner):
    """Run every test with fake AI providers, so tests never call paid APIs."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self._fake_providers = override_settings(
            EMBEDDINGS_PROVIDER="fake", LLM_PROVIDER="fake", GEMINI_API_KEY=""
        )
        self._fake_providers.enable()

    def teardown_test_environment(self, **kwargs):
        self._fake_providers.disable()
        super().teardown_test_environment(**kwargs)
