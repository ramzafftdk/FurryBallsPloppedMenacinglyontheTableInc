"""Save a Claude Docs Markdown export (the JSON result with bytes_b64) as docs\\curriculum.md.

Usage: .venv\\Scripts\\python.exe -I -X utf8 scripts\\save_export.py EXPORT_RESULT.txt
"""
import base64
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "curriculum.md"

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["data"]
raw = base64.b64decode(data["bytes_b64"])
OUT.write_bytes(raw)
print(f"{len(raw)} bytes -> {OUT}")
