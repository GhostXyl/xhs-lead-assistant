import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[3]


def test_secret_scanner_reports_file_without_exposing_secret(tmp_path):
    sample = tmp_path / "sample.txt"
    secret = "gh" + "p_" + "A" * 36
    sample.write_text(f"token={secret}", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_no_secrets.py"), str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "sample.txt:1" in result.stdout
    assert secret not in result.stdout
