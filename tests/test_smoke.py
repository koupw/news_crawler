"""Smoke test to verify the project skeleton is functional."""


def test_smoke():
    """Trivial test that always passes - ensures pytest runs successfully."""
    assert True


def test_package_importable():
    """Verify the package can be imported."""
    import news_digest

    assert news_digest.__version__ == "0.1.0"
