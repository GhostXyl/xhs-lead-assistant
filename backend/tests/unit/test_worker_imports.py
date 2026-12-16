import importlib

import pytest


@pytest.mark.parametrize("module", ["app.workers.worker", "app.workers.scheduler", "app.workers.queues"])
def test_worker_modules_are_importable(module):
    assert importlib.import_module(module)
