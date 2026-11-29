"""The card's script under Node (tests/card_leaves.js): nothing carries on starting after the card has left the page
or moved to another channel."""
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_nothing_keeps_starting_after_the_card_has_gone() -> None:
    run = subprocess.run([shutil.which("node"), os.path.join(HERE, "card_leaves.js")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
