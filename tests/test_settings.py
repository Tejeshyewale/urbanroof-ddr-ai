"""
Tests for Settings configuration.
"""

import os
from unittest.mock import patch

import pytest

from config.settings import Settings


class TestSettings:
    """Tests for Settings Pydantic model."""

    def test_creates_with_defaults(self):
        """Settings should initialize with sensible defaults."""
        with patch.dict(os.environ, {
            "OPENAI_API_KEY": "test-key",
        }, clear=False):
            settings = Settings()

        assert settings.llm_provider in ("openai", "anthropic")
        assert settings.image_min_width > 0
        assert settings.image_min_height > 0
        assert 0 <= settings.fuzzy_match_threshold <= 100
        assert settings.llm_temperature >= 0.0
        assert settings.llm_max_tokens > 0

    def test_custom_llm_provider(self):
        """Should allow setting LLM provider."""
        with patch.dict(os.environ, {
            "LLM_PROVIDER": "anthropic",
            "ANTHROPIC_API_KEY": "test-ant-key",
        }):
            settings = Settings()
            assert settings.llm_provider == "anthropic"

    def test_default_report_format(self):
        """Default report format should be 'docx'."""
        settings = Settings()
        assert settings.report_format.lower() == "docx"

    def test_fuzzy_threshold_range(self):
        """Fuzzy threshold should be a valid 0-100 integer."""
        settings = Settings()
        assert 0 <= settings.fuzzy_match_threshold <= 100

    def test_image_format_valid(self):
        """Image format should be a valid format string."""
        settings = Settings()
        assert settings.image_format.lower() in ("png", "jpeg", "jpg")

    def test_ensure_directories_creates_dirs(self, tmp_path):
        """ensure_directories() should create configured directories."""
        with patch.dict(os.environ, {
            "DATA_DIR": str(tmp_path / "data"),
            "INPUT_DIR": str(tmp_path / "data/input"),
            "OUTPUT_DIR": str(tmp_path / "data/output"),
            "IMAGES_OUTPUT_DIR": str(tmp_path / "data/output/images"),
            "REPORTS_OUTPUT_DIR": str(tmp_path / "data/output/reports"),
        }):
            settings = Settings()
            settings.ensure_directories()
            assert (tmp_path / "data" / "output").is_dir()

    def test_log_level_valid(self):
        """Log level should be a valid Python logging level."""
        settings = Settings()
        assert settings.log_level.upper() in (
            "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"
        )

    def test_company_name_default(self):
        """Company name should have a default value."""
        settings = Settings()
        assert settings.company_name
        assert len(settings.company_name) > 0


class TestSettingsFromEnv:
    """Tests for loading settings from environment variables."""

    def test_overrides_llm_temperature(self):
        """LLM_TEMPERATURE env var should override default."""
        with patch.dict(os.environ, {"LLM_TEMPERATURE": "0.5"}):
            settings = Settings()
            assert settings.llm_temperature == pytest.approx(0.5)

    def test_overrides_fuzzy_threshold(self):
        """FUZZY_MATCH_THRESHOLD env var should override default."""
        with patch.dict(os.environ, {"FUZZY_MATCH_THRESHOLD": "85"}):
            settings = Settings()
            assert settings.fuzzy_match_threshold == 85

    def test_overrides_company_name(self):
        """COMPANY_NAME env var should override default."""
        with patch.dict(os.environ, {"COMPANY_NAME": "TestCorp"}):
            settings = Settings()
            assert settings.company_name == "TestCorp"
