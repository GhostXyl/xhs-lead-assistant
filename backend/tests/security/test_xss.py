from pathlib import Path


def test_frontend_never_injects_raw_html():
    source_root = Path(__file__).resolve().parents[3] / "frontend" / "src"
    for path in source_root.rglob("*.tsx"):
        assert "dangerouslySetInnerHTML" not in path.read_text(encoding="utf-8"), path
