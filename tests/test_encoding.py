import os
import subprocess
import sys
import pytest

@pytest.mark.parametrize("args", [
    ["-m", "reconcile.evaluate", "--periods", "3", "--output", ".tmp/encoding-metrics.md"],
    ["scripts/demo.py", "--check"]
])
def test_cp1252(args):
    result = subprocess.run([sys.executable, *args], env=dict(os.environ, PYTHONIOENCODING="cp1252"),
                            capture_output=True)
    assert result.returncode == 0, result.stderr.decode("utf-8")
    assert "核對" in result.stdout.decode("utf-8")
