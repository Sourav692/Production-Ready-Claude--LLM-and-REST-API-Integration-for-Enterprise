"""Step 6: the cross-tenant test that runs in CI. It is a program of its own, because it needs settings of its own."""
import os
import subprocess
import sys
from pathlib import Path

import leaks


def test_leaks_all_doors_are_closed():
    run = subprocess.run([sys.executable, leaks.__file__], cwd=Path(leaks.__file__).parent, env=dict(os.environ),
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0 and run.stdout.endswith("0 of 10 doors are open.\n"), run.stdout + run.stderr
