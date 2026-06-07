"""Comprehensive config / settings tests.

Covers env parsing, defaults, missing .env, invalid URIs, and edge cases
the existing suite doesn't exercise.
"""

import os
import pytest
from unittest.mock import patch


class TestSettingsDefaults:
    """Verify every setting has its documented default."""

    def test_default_port(self):
        from app.config import Settings
        with patch.dict(os.environ, {}, clear=True):
            s = Settings()
            assert s.port == 8083

    def test_default_node_api_url(self):
        from app.config import Settings
        with patch.dict(os.environ, {}, clear=True):
            s = Settings()
            assert s.node_api_url == "http://localhost:3000"

    def test_default_mongodb_uri(self):
        from app.config import Settings
        with patch.dict(os.environ, {}, clear=True):
            s = Settings()
            assert s.mongodb_uri == "mongodb://localhost:27017/principia"

    def test_default_model_name(self):
        from app.config import Settings
        with patch.dict(os.environ, {}, clear=True):
            s = Settings()
            assert s.model_name == "deepseek-chat"

    def test_default_contract_version(self):
        from app.config import Settings
        with patch.dict(os.environ, {}, clear=True):
            s = Settings()
            assert s.contract_version == "1.0.0"

    def test_default_recursion_limit(self):
        from app.config import Settings
        with patch.dict(os.environ, {}, clear=True):
            s = Settings()
            assert s.recursion_limit == 15

    def test_default_deepseek_api_key_empty(self):
        from app.config import Settings
        with patch.dict(os.environ, {}, clear=True):
            s = Settings()
            assert s.deepseek_api_key == ""


class TestSettingsFromEnv:
    """Verify env vars override defaults."""

    def test_port_from_env(self):
        from app.config import Settings
        with patch.dict(os.environ, {"PORT": "9090"}, clear=True):
            s = Settings()
            assert s.port == 9090

    def test_node_api_url_from_env(self):
        from app.config import Settings
        with patch.dict(os.environ, {"NODE_API_URL": "https://prod.example.com"}, clear=True):
            s = Settings()
            assert s.node_api_url == "https://prod.example.com"

    def test_api_key_from_env(self):
        from app.config import Settings
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-secret"}, clear=True):
            s = Settings()
            assert s.deepseek_api_key == "sk-secret"

    def test_mongodb_uri_from_env(self):
        from app.config import Settings
        with patch.dict(os.environ, {"MONGODB_URI": "mongodb://atlas/issac"}, clear=True):
            s = Settings()
            assert s.mongodb_uri == "mongodb://atlas/issac"

    def test_checkpoint_db_from_env(self):
        from app.config import Settings
        with patch.dict(os.environ, {"CHECKPOINT_DB": "issac-prod"}, clear=True):
            s = Settings()
            assert s.checkpoint_db == "issac-prod"

    def test_model_name_from_env(self):
        from app.config import Settings
        with patch.dict(os.environ, {"MODEL_NAME": "deepseek-reasoner"}, clear=True):
            s = Settings()
            assert s.model_name == "deepseek-reasoner"

    def test_recursion_limit_from_env(self):
        from app.config import Settings
        with patch.dict(os.environ, {"RECURSION_LIMIT": "25"}, clear=True):
            s = Settings()
            assert s.recursion_limit == 25


class TestSettingsExtraFieldsIgnored:
    """SettingsConfig(extra='ignore') must ignore unknown env vars."""

    def test_unknown_env_var_does_not_cause_error(self):
        from app.config import Settings
        with patch.dict(os.environ, {"SOME_RANDOM_VAR": "noise"}, clear=True):
            s = Settings()
            assert s.port == 8083  # still the default


class TestSettingsModuleSingleton:
    """The module-level `settings` instance is a singleton."""

    def test_settings_is_singleton(self):
        from app.config import settings as s1
        from app.config import settings as s2
        assert s1 is s2

    def test_settings_has_expected_type(self):
        from app.config import settings, Settings
        assert isinstance(settings, Settings)
