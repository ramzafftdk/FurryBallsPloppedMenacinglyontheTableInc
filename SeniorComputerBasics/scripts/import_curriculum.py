"""Turn the curriculum doc (exported as Markdown) into the app's lesson data.

Usage:
    .venv\\Scripts\\python.exe -I -X utf8 scripts\\import_curriculum.py docs\\curriculum.md

Writes src\\computer_basics\\content\\lessons.json. Hand-written extras (activities,
answer choices, step overrides) live in content\\extras.json and are never touched
by this script, so the doc can be re-imported at any time.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "computer_basics" / "content" / "lessons.json"

PART_RE = re.compile(r"^## Part (\d) — (.+)$")
LESSON_RE = re.compile(r"^### (\d\.\d+) (.+)$")
STEP_RE = re.compile(r"^\d+\. (.+)$")
FIELD_RE = re.compile(r"^\*\*(Try it(?: \(([^)]*)\))?|Check|Rule|Note|Win 10/11):\*\*\s*(.*)$")
QUOTE_RE = re.compile(r'"([^"]+)"')
ESCAPE_RE = re.compile(r"\\([\[\]\*_`#\-\.\!\(\)+>|~])")


def clean(text: str) -> str:
    """Remove Markdown escapes and emphasis markers."""
    text = ESCAPE_RE.sub(r"\1", text)
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", text)
    return text.strip()


def _label(fragment: str) -> str | None:
    """A short 'Label:' just before a quote is kept (e.g. 'Caps Lock:')."""
    fragment = fragment.strip()
    if fragment.endswith(":") and 1 <= len(fragment.split()) <= 3:
        return fragment
    return None


def _variant(fragment: str) -> str | None:
    """A short 'Touchpad: tap once.' style sentence after the quotes is kept."""
    m = re.match(r"^([A-Z][\w\- ]{0,25}): (.+)$", fragment.strip())
    if m and len(m.group(1).split()) <= 3:
        return fragment.strip()
    return None


def step_text(raw: str) -> str:
    """The words shown and read aloud for one step.

    Quoted text is what the person hears; designer notes outside the quotes are
    dropped unless they are a short label or a short variant sentence.
    """
    raw = clean(raw)
    out: list[str] = []
    pos = 0
    for m in QUOTE_RE.finditer(raw):
        label = _label(raw[pos:m.start()])
        if label:
            out.append(label)
        out.append(m.group(1).strip())
        pos = m.end()
    if not out:
        return raw
    tail = _variant(raw[pos:])
    if tail:
        out.append(tail)
    return " ".join(out)


def parse(markdown: str) -> list[dict]:
    lessons: list[dict] = []
    part = 0
    part_title = ""
    current: dict | None = None
    for line in markdown.splitlines():
        line = line.rstrip()
        if m := PART_RE.match(line):
            part, part_title = int(m.group(1)), clean(m.group(2))
            current = None
            continue
        if line.startswith("## "):
            part, current = 0, None
            continue
        if m := LESSON_RE.match(line):
            current = {
                "id": m.group(1),
                "part": part,
                "part_title": part_title,
                "title": clean(m.group(2)),
                "tags": [],
                "minutes": 0,
                "steps": [],
                "try_it": "",
                "try_it_condition": "",
                "check": None,
                "rule": "",
                "note": "",
                "win": "",
            }
            lessons.append(current)
            continue
        if current is None or not line:
            continue
        if line.startswith("*") and not line.startswith("**") and line.endswith("*") and not current["tags"]:
            tags = [t.strip() for t in line.strip("*").split("·")]
            current["tags"] = tags
            for t in tags:
                if mm := re.match(r"(\d+) min", t):
                    current["minutes"] = int(mm.group(1))
            continue
        if m := STEP_RE.match(line):
            current["steps"].append({"raw": clean(m.group(1)), "text": step_text(m.group(1))})
            continue
        if m := FIELD_RE.match(line):
            name, cond, body = m.group(1), m.group(2) or "", m.group(3)
            if name.startswith("Try it"):
                current["try_it"] = clean(body)
                current["try_it_condition"] = clean(cond)
            elif name == "Check":
                body = clean(body)
                q, _, a = body.partition("→")
                current["check"] = {"question": q.strip().strip('"').strip(), "answer": a.strip()}
            elif name == "Rule":
                current["rule"] = step_text(body) if '"' in body else clean(body)
            elif name == "Note":
                current["note"] = clean(body)
            else:
                current["win"] = clean(body)
    return lessons


def main(argv: list[str]) -> int:
    src = Path(argv[1]) if len(argv) > 1 else ROOT / "docs" / "curriculum.md"
    lessons = parse(src.read_text(encoding="utf-8"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(lessons, indent=1, ensure_ascii=False), encoding="utf-8")
    parts: dict[int, int] = {}
    for les in lessons:
        parts[les["part"]] = parts.get(les["part"], 0) + 1
    print(f"{len(lessons)} lessons -> {OUT}")
    print("per part:", dict(sorted(parts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
