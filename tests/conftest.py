import os
import subprocess
import sys

import pytest

from gpm_arranger.analyze import analyze_track


@pytest.fixture(scope="session")
def ref_wav(tmp_path_factory):
    path = tmp_path_factory.mktemp("audio") / "synthetic.wav"
    script = os.path.join(os.path.dirname(__file__), "make_test_track.py")
    subprocess.run([sys.executable, script, str(path)], check=True)
    return str(path)


@pytest.fixture(scope="session")
def analysis(ref_wav):
    return analyze_track(ref_wav)
