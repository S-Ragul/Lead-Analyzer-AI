"""Root conftest — pytest-asyncio configuration."""

import pytest


# Use asyncio as the default event loop for all async tests
def pytest_configure(config):
    config.addinivalue_line(
        "markers", "integration: mark test as integration (requires external services)"
    )
