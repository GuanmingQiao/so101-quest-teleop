import subprocess
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")


def test_core_imports_without_isaac_capture_or_lerobot():
    code = (
        "import sys\n"
        f"sys.path.insert(0, {SRC!r})\n"
        "sys.modules['isaaccapture'] = None\n"      # makes any import of Isaac Capture fail
        "sys.modules['lerobot'] = None\n"
        "import teleop_connector, teleop_connector.intents, teleop_connector.interfaces\n"
        "import teleop_connector.registry as r, teleop_connector.config, teleop_connector.loop, teleop_connector.sinks\n"
        "r.load_builtin_profiles()\n"
        "assert 'simulated' in r.DEVICES and 'so101' in r.ROBOTS\n"
    )
    result = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
