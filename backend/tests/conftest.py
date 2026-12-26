"""
Shared test helper fixture for simulating an authenticated user cleanly
via FastAPI's dependency_overrides mechanism.
"""

import pytest
from main import app
from app.services.auth_service import get_current_user

TEST_USER = {
    "id": "test-user-1",
    "name": "Demo Student",
    "email": "demo@legalease.local",
}


@pytest.fixture(autouse=True)
def default_auth_override(request):
    """
    Override get_current_user for non-auth unit tests so they focus on
    feature behavior; test_auth.py opts out via @pytest.mark.real_auth.
    """
    if "real_auth" in request.keywords:
        app.dependency_overrides.pop(get_current_user, None)
        yield
        app.dependency_overrides.pop(get_current_user, None)
        return

    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    yield
    app.dependency_overrides.pop(get_current_user, None)
