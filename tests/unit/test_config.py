import os
from unittest.mock import patch

from stocks_api.config import Settings


def test_settings_defaults_use_pdf_polygon_key() -> None:
    """When no env var is set, fall back to the PDF-provided Polygon key."""
    with patch.dict(os.environ, {}, clear=True):
        settings = Settings()
    assert settings.polygon_api_key == "bs1n5Vdqoi_NOvmCZ_85rrcvtFnYN3vm"
    assert settings.polygon_date_fallback_days == 7
    assert settings.cache_ttl_polygon_seconds == 300
    assert settings.cache_ttl_marketwatch_seconds == 600


def test_settings_env_var_overrides() -> None:
    with patch.dict(os.environ, {"POLYGON_API_KEY": "test-key-123"}, clear=True):
        settings = Settings()
    assert settings.polygon_api_key == "test-key-123"
