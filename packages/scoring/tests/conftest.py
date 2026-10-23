import pytest

from terratrix_scoring import ModelConfig, load_config


@pytest.fixture(scope="session")
def cfg() -> ModelConfig:
    return load_config("1.0")
