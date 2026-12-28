"""Shared pieces for the tests: made-up cases and made-up readers. No test needs a key or the network."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_audit import case as cases  # noqa: E402
from memory_audit import simulate  # noqa: E402


@pytest.fixture
def made_up(tmp_path):
    """Returns a function that writes a made-up case and gives back (case, signal of each text)."""
    def make(name="case", **settings):
        folder = str(tmp_path / name)
        signal = simulate.write_case(folder, **settings)
        return cases.load(folder), signal
    return make
