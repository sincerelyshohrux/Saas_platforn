import pytest


@pytest.fixture
def run_commit(django_capture_on_commit_callbacks):
    """Run a callable and then its on_commit callbacks (messages are queued only after commit)."""

    def run(fn, *args, **kwargs):
        with django_capture_on_commit_callbacks(execute=True):
            return fn(*args, **kwargs)

    return run
