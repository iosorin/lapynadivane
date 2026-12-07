#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Быстрый QA вариантов лендинга: метаданные, H1, запрещённые формулировки, структура."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [ROOT / f"{x}.html" for x in ("a", "b", "c")]

FORBIDDEN = [
    ("передержка", r"передержк"),
    ("«почти месяц»", r"почти\s+месяц"),
    ("фиксированное время", r"\b([01]?\d|2[0-3]):[0-5]\d\b"),
    ("цена за день", r"цена\s+за\s+день|за\s+день\s+—\s*\d"),
    ("обещание результата", r"обязательно\s+найдёт|перестанет\s+бояться|гарантир"),
]
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def text_of(html):
    return WS_RE.sub(" ", TAG_RE.sub(" ", html)).strip()


def check(path):
    if not path.exists():
        return {"file": path.name, "missing": True}
    html = path.read_text(encoding="utf-8")
    plain = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    visible = text_of(plain)
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    desc = re.search(r'<meta\s+name="description"\s+content="(.*?)"', html, re.S)
    t = text_of(title.group(1)) if title else ""
    d = text_of(desc.group(1)) if desc else ""
    res = {
        "file": path.name,
        "kb": round(len(html.encode()) / 1024),
        "title": len(t),
        "desc": len(d),
        "h1": len(re.findall(r"<h1\b", html)),
        "h2": len(re.findall(r"<h2\b", html)),
        "details": len(re.findall(r"<details\b", html)),
        "lang": bool(re.search(r'<html[^>]*lang="ru"', html)),
        "viewport": bool(re.search(r'name="viewport"', html)),
        "words": len(visible.split()),
        "external": sorted(set(re.findall(r'https?://([a-z0-9.\-]+)', html))),
    }
    hits = []
    for label, pattern in FORBIDDEN:
        for m in re.finditer(pattern, visible, re.I):
            s = max(0, m.start() - 35)
            hits.append(f"{label}: …{visible[s:m.end() + 35]}…")
    res["forbidden"] = hits
    return res


def main():
    for f in FILES:
        r = check(f)
        if r.get("missing"):
            print(f"{r['file']}: НЕТ ФАЙЛА")
            continue
        print(f"\n=== {r['file']} ({r['kb']} КБ) ===")
        print(f"  title {r['title']} / desc {r['desc']}  (норма 55–65 / 140–160)")
        print(f"  H1 {r['h1']} · H2 {r['h2']} · details {r['details']} · слов {r['words']} · lang ru {r['lang']} · viewport {r['viewport']}")
        print(f"  внешние хосты: {', '.join(r['external']) or '—'}")
        if r["forbidden"]:
            for h in r["forbidden"]:
                print(f"  !! {h}")
        else:
            print("  запрещённых формулировок нет")
    return 0


if __name__ == "__main__":
    sys.exit(main())
