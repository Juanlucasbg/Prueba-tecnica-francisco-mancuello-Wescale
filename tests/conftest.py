import pytest
from forge.testkit import load_briefs, reset_db

@pytest.fixture
def seeded_db():
    reset_db()
    load_briefs()
    yield
