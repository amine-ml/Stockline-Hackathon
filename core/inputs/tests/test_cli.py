import json
import subprocess
import sys
from pathlib import Path


def test_cli_reports_missing_audio_as_json(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "core.inputs.cli",
            str(tmp_path / "missing.ogg"),
            "--provider",
            "local",
        ],
        cwd=Path(__file__).resolve().parents[3],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 1
    item = json.loads(result.stdout)
    assert item["source_type"] == "audio"
    assert item["cleaned_text"] == ""
    assert "missing_media_file" in item["warnings"]
