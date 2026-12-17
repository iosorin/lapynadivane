#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Проверка сайта «Лапы на диване» по чек-листу AGENTS.md §7.

Запуск:
    python tools/check_site.py              # отчёт в консоль
    python tools/check_site.py --json       # то же в JSON
    python tools/check_site.py --status     # переписать блок проверок в STATUS.md
    python tools/check_site.py --strict     # выход с кодом 1, если есть провалы

Скрипт ничего не чинит. Он отвечает на вопрос «в каком состоянии сайт сейчас»,
чтобы STATUS.md не расходился с реальностью.
"""

import argparse
import json
import posixpath
import re
import sys
from datetime import datetime
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Страницы сайта: архив и документация не проверяются.
PAGES = ["index.html", "baza-znaniy.html"] + sorted(
    str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "wiki").glob("*.html")
)

CSS_FILES = ["assets/site.css"]

# Заглушки, которые по README §8 нужно заменить перед публикацией.
PLACEHOLDERS = {
    "Telegram": r"t\.me/lapy_na_divane",
    "Домен": r"lapynadivane\.ru",
    "Почта": r"lapynadivane@yandex\.ru",
}

# Запрещённые формулировки (AGENTS.md §2–§4).
# Примечание: «передержка» запрещена везде, кроме отдельного блока отстройки #compare на главной.
FORBIDDEN = [
    ("«почти месяц»", r"почти\s+месяц"),
    ("фиксированное время", r"\b([01]?\d|2[0-3]):[0-5]\d\b"),
    ("цена за день", r"цена\s+за\s+день|за\s+день\s+—\s*\d"),
    ("оправдание «не обещаем»", r"не\s+обещаем"),
    ("дисклеймер «не заменяет»", r"не\s+заменяет"),
    ("обещание результата", r"обязательно\s+найдёт|перестанет\s+бояться|гарантир"),
    # Класс 2/20: сезон не измеряется счётчиком дней и недель.
    ("счётчик «12 дней»", r"\b12\s+дн"),
    ("числительное «двенадцат…»", r"двенадцат"),
    ("недельная длительность «четыре недели»", r"четыре\s+недели"),
    ("недельная длительность «4 недели»", r"\b4\s+недели"),
    # Класс 3: ежедневной карты и дневника в оффере нет.
    ("ежедневная карта «после каждого дня»", r"после\s+каждого\s+дня"),
    ("ежедневная карта «записи за день»", r"записи\s+за\s+день"),
    # Класс 4: возврата за неиспользованные недели в оффере нет.
    ("обещание возврата", r"верн[её]м\s+деньги"),
    # Класс 5: пробный день один.
    ("два пробных дня", r"два\s+пробных"),
    # Класс 7: постоянного присутствия и «тихого часа» не обещаем.
    ("«весь день рядом»", r"весь\s+день\s+рядом"),
    ("«второй рабочий …»", r"второй\s+рабочий"),
    ("«тихий час»", r"тихий\s+час"),
    # Класс 6: медицинское слово в чекапе.
    ("профилактический чекап", r"профилактическ"),
    # Класс 10: слово из запрещённого списка.
    ("«присмотр»", r"присмотр"),
]

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def text_of(html):
    return WS_RE.sub(" ", unescape(TAG_RE.sub(" ", html))).strip()


def strip_comments(html):
    return re.sub(r"<!--.*?-->", "", html, flags=re.S)


def lines_of(path):
    return read(path).splitlines()


# ---------------------------------------------------------------- проверки


def check_meta(pages):
    """title ≈ 55–65, description ≈ 140–160, canonical, og:url, lang, viewport."""
    problems = []
    rows = []
    for page in pages:
        html = read(page)
        title = re.search(r"<title>(.*?)</title>", html, re.S)
        desc = re.search(r'<meta\s+name="description"\s+content="(.*?)"', html, re.S)
        canonical = re.search(r'<link\s+rel="canonical"\s+href="(.*?)"', html)
        ogurl = re.search(r'<meta\s+property="og:url"\s+content="(.*?)"', html)
        lang = re.search(r'<html[^>]*\blang="([^"]+)"', html)
        viewport = re.search(r'name="viewport"', html)

        t = text_of(title.group(1)) if title else ""
        d = text_of(desc.group(1)) if desc else ""
        rows.append((page, len(t), len(d)))

        if not t:
            problems.append(f"{page}: нет <title>")
        elif not 55 <= len(t) <= 65:
            problems.append(f"{page}: title {len(t)} симв. (норма 55–65)")
        if not d:
            problems.append(f"{page}: нет description")
        elif not 140 <= len(d) <= 160:
            problems.append(f"{page}: description {len(d)} симв. (норма 140–160)")
        if not canonical:
            problems.append(f"{page}: нет canonical")
        elif not canonical.group(1).startswith("https://"):
            problems.append(f"{page}: canonical не https")
        if not ogurl:
            problems.append(f"{page}: нет og:url")
        if not lang or lang.group(1) != "ru":
            problems.append(f"{page}: lang не ru")
        if not viewport:
            problems.append(f"{page}: нет viewport")
    return rows, problems


def check_jsonld(pages):
    """Каждый JSON-LD парсится; собираем типы; на страницах с FAQPage сверяем с видимым FAQ."""
    facts, problems = [], []
    for page in pages:
        html = strip_comments(read(page))
        blocks = re.findall(
            r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S
        )
        if not blocks:
            problems.append(f"{page}: нет JSON-LD")
            continue
        types = []
        for i, block in enumerate(blocks, 1):
            try:
                data = json.loads(block)
            except json.JSONDecodeError as e:
                problems.append(f"{page}: JSON-LD #{i} не парсится — {e}")
                continue
            for node in data.get("@graph", [data]):
                types.append(node.get("@type", "?"))
                if node.get("@type") == "FAQPage":
                    visible = visible_faq(html)
                    markup = [
                        (q.get("name", ""), q.get("acceptedAnswer", {}).get("text", ""))
                        for q in node.get("mainEntity", [])
                    ]
                    problems.extend(compare_faq(page, visible, markup))
        facts.append((page, types))
    return facts, problems


def visible_faq(html):
    """Вопрос — из <summary>, ответ — весь остальной текст <details>."""
    out = []
    for m in re.finditer(r"<details\b[^>]*>(.*?)</details>", html, re.S):
        body = m.group(1)
        q = re.search(r"<summary[^>]*>(.*?)</summary>", body, re.S)
        if not q:
            continue
        rest = body[: q.start()] + body[q.end():]
        a = re.search(r'<div[^>]*class="[^"]*\ba\b[^"]*"[^>]*>(.*?)</div>', rest, re.S)
        answer = a.group(1) if a else rest
        out.append((text_of(q.group(1)), text_of(answer)))
    return out


def compare_faq(page, visible, markup):
    problems = []
    if len(visible) != len(markup):
        problems.append(
            f"{page}: в FAQ {len(visible)} вопросов, в JSON-LD {len(markup)}"
        )
    for i, (vis, mark) in enumerate(zip(visible, markup), 1):
        if WS_RE.sub(" ", vis[0]) != WS_RE.sub(" ", mark[0]):
            problems.append(f"{page}: FAQ #{i} — вопрос расходится с JSON-LD")
        if WS_RE.sub(" ", vis[1]) != WS_RE.sub(" ", mark[1]):
            problems.append(f"{page}: FAQ #{i} — ответ расходится с JSON-LD")
    return problems


def check_links(pages):
    """Внутренние ссылки ведут в существующие файлы, якоря существуют."""
    problems = []
    ids = {}
    for page in pages:
        html = read(page)
        ids[posixpath.normpath(page)] = set(re.findall(r'\bid="([^"]+)"', html))

    for page in pages:
        html = strip_comments(read(page))
        for href in re.findall(r'href="([^"]+)"', html):
            if href.startswith(("http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
                continue
            path, _, anchor = href.partition("#")
            if not path:
                target = posixpath.normpath(page)
            else:
                target = posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
            if path and not (ROOT / target).exists():
                problems.append(f"{page}: битая ссылка {href}")
                continue
            if anchor and anchor not in ids.get(target, set()):
                problems.append(f"{page}: нет якоря #{anchor} → {target}")
    return problems


def check_headings(pages):
    """Один H1 на страницу (AGENTS.md §7, п. 4)."""
    problems = []
    for page in pages:
        html = strip_comments(read(page))
        n = len(re.findall(r"<h1\b", html))
        if n != 1:
            problems.append(f"{page}: {n} заголовков H1 (нужен ровно один)")
    return problems


def check_css():
    """Только sans-serif. Бордеры — часть системы: их наличие нормально, важен контур ink."""
    problems = []
    all_css = [(f, read(f)) for f in CSS_FILES] + [
        (p, "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", read(p), re.S)))
        for p in PAGES
        if "<style" in read(p)
    ]
    for name, css in all_css:
        for m in re.finditer(r"font-family\s*:\s*([^;}\n]+)", css):
            if re.search(r"\bserif\b", m.group(1)) and "sans-serif" not in m.group(1):
                problems.append(f"{name}: serif в font-family — {m.group(1).strip()}")
    return problems


def check_placeholders(pages):
    """Считаем заглушки: их наличие — это долг перед публикацией, а не ошибка вёрстки."""
    counts = {}
    for label, pattern in PLACEHOLDERS.items():
        n = sum(len(re.findall(pattern, read(p))) for p in pages)
        counts[label] = n
    return counts


def check_wording(pages):
    """Запрещённые формулировки в видимом тексте и в JSON-LD (не в комментариях)."""
    problems = []
    for page in pages:
        html = strip_comments(read(page))
        visible = text_of(re.sub(r"<script.*?</script>", " ", html, flags=re.S))
        for label, pattern in FORBIDDEN:
            for m in re.finditer(pattern, visible, re.I):
                start = max(0, m.start() - 40)
                snippet = visible[start : m.end() + 40].strip()
                problems.append(f"{page}: {label} — «…{snippet}…»")
        # «Передержка» запрещена в метаданных, JSON-LD и везде вне отдельного блока #compare на index.html.
        outside_compare = re.sub(r'<section[^>]*id="compare"[^>]*>.*?</section>', " ", html, flags=re.S)
        for m in re.finditer(r"передержк", outside_compare, re.I):
            start = max(0, m.start() - 40)
            snippet = WS_RE.sub(" ", outside_compare[start : m.end() + 40]).strip()
            problems.append(f"{page}: «передержка» вне блока #compare — «…{snippet}…»")
    return problems


def check_pass_season(pages):
    """#season: только сезонный пасс, без клеток-штампов и счёта дней.

    Класс 2: пасс не считает дни. Проверяем и разметку клеток, и число
    12/«двенадцат» внутри раздела — список должен ловить класс, а не строку.
    """
    problems = []
    for page in pages:
        html = strip_comments(read(page))
        m = re.search(r'<section[^>]*id="season".*?</section>', html, re.S)
        if not m:
            continue
        season = m.group(0)
        stamps = len(re.findall(r'class="[^"]*\bstamp\b', season))
        if stamps:
            problems.append(f"{page}: в #season {stamps} клеток-штампов (счётчик дней)")
        if re.search(r'class="[^"]*pass__grid', season):
            problems.append(f"{page}: в #season сетка клеток .pass__grid")
        if re.search(r"\b12\b|двенадцат", text_of(season), re.I):
            problems.append(f"{page}: в #season число дней (12 / «двенадцат…»)")
        if not re.search(r'class="[^"]*\bpass\b', season):
            problems.append(f"{page}: в #season нет сезонного пасса")
    return problems


def check_faq_eight(pages):
    """Главная: ровно 8 вопросов FAQ (решение Лида 09.12.2026, v4)."""
    problems = []
    if "index.html" not in pages:
        return problems
    visible = visible_faq(strip_comments(read("index.html")))
    if len(visible) != 8:
        problems.append(f"index.html: в FAQ {len(visible)} вопросов (нужно 8)")
    return problems


def check_meta_days(pages):
    """В title, description, og:* и JSON-LD нет счётчиков дней и недель (классы 2, 20)."""
    problems = []
    patterns = (r"\b12\s+дн", r"двенадцат", r"четыре\s+недели", r"\b4\s+недели")
    for page in pages:
        html = strip_comments(read(page))
        head = re.search(r"<head[^>]*>(.*?)</head>", html, re.S)
        scope = head.group(1) if head else html
        chunks = [text_of(m.group(1)) for m in re.finditer(r"<title>(.*?)</title>", scope, re.S)]
        chunks += [
            unescape(m.group(1))
            for m in re.finditer(r'<meta[^>]+content="([^"]*)"', scope)
        ]
        chunks += re.findall(
            r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', scope, re.S
        )
        for chunk in chunks:
            for pattern in patterns:
                if re.search(pattern, chunk, re.I):
                    problems.append(
                        f"{page}: счётчик дней в meta/og/JSON-LD — шаблон {pattern}"
                    )
                    break
    return problems


def check_no_js(pages):
    """Контент не спрятан в JS: FAQ-ответы и тексты есть в разметке."""
    problems = []
    for page in pages:
        html = read(page)
        if "<details" in html and not visible_faq(html):
            problems.append(f"{page}: <details> без текста в разметке (контент подгружается JS?)")
        body = re.search(r"<body[^>]*>(.*)</body>", html, re.S)
        if body and len(text_of(body.group(1))) < 800:
            problems.append(f"{page}: в разметке меньше 800 симв. текста")
    return problems


# ---------------------------------------------------------------- отчёт


def run():
    pages = [p for p in PAGES if (ROOT / p).exists()]
    missing = [p for p in PAGES if not (ROOT / p).exists()]

    rows, meta_problems = check_meta(pages)
    ld_facts, ld_problems = check_jsonld(pages)
    link_problems = check_links(pages)
    heading_problems = check_headings(pages)
    css_problems = check_css()
    nojs_problems = check_no_js(pages)
    placeholders = check_placeholders(pages)
    wording_problems = check_wording(pages)
    pass_problems = check_pass_season(pages)
    meta_days_problems = check_meta_days(pages)
    faq_problems = check_faq_eight(pages)

    checks = [
        ("Метаданные (title, description, canonical, og, lang)", meta_problems),
        ("JSON-LD парсится и совпадает с видимым FAQ", ld_problems),
        ("Ссылки и якоря внутри сайта", link_problems),
        ("Один H1 на страницу", heading_problems),
        ("CSS: только sans-serif", css_problems),
        ("Контент виден без JS", nojs_problems),
        ("Тон и запрещённые формулировки", wording_problems),
        ("Пасс сезона: без клеток и счёта дней", pass_problems),
        ("Мета и JSON-LD: без счётчика дней и недель", meta_days_problems),
        ("FAQ: ровно 8 пар", faq_problems),
    ]

    return {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "pages": pages,
        "missing": missing,
        "rows": rows,
        "jsonld": ld_facts,
        "placeholders": placeholders,
        "checks": checks,
    }


def report(data):
    out = []
    out.append(f"Лапы на диване — проверка сайта, {data['date']}")
    out.append("")
    out.append("Страницы: " + ", ".join(data["pages"]))
    if data["missing"]:
        out.append("НЕТ ФАЙЛОВ: " + ", ".join(data["missing"]))
    out.append("")

    out.append("Метаданные:")
    for page, tl, dlen in data["rows"]:
        out.append(f"  {page:<42} title {tl:>3}  description {dlen:>3}")
    out.append("")

    out.append("JSON-LD:")
    for page, types in data["jsonld"]:
        out.append(f"  {page:<42} {', '.join(map(str, types))}")
    out.append("")

    out.append("Заглушки перед публикацией:")
    for label, n in data["placeholders"].items():
        out.append(f"  {label:<10} {n} вхождений")
    out.append("")

    failed = 0
    for title, problems in data["checks"]:
        if problems:
            failed += 1
            out.append(f"[провал] {title}")
            for p in problems:
                out.append(f"         {p}")
        else:
            out.append(f"[ок]     {title}")
    out.append("")

    total = len(data["checks"])
    out.append(f"Итог: {total - failed} из {total} проверок пройдено.")
    return "\n".join(out)


def plural(n, one, few, many):
    """Русская форма: 1 переход, 2 перехода, 5 переходов."""
    mod100 = abs(n) % 100
    if 11 <= mod100 <= 14:
        return many
    return {1: one, 2: few, 3: few, 4: few}.get(mod100 % 10, many)


def summarize(problems, limit=10):
    """Длинные списки одного типа сворачиваем в «#якорь ×N (файлы)»."""
    if len(problems) <= limit:
        return problems
    anchors = {}
    rest = []
    for p in problems:
        m = re.search(r"^(\S+): нет якоря (#\S+) → (\S+)$", p)
        if m:
            anchors.setdefault(m.group(2), []).append(m.group(1))
        else:
            rest.append(p)
    if not anchors:
        return problems[:limit] + [f"… и ещё {len(problems) - limit}"]
    out = list(rest)
    for anchor, files in sorted(anchors.items(), key=lambda kv: -len(kv[1])):
        uniq = sorted(set(files))
        prefix = uniq[0] if len(uniq) == 1 else f"{len(uniq)} {plural(len(uniq), 'файл', 'файла', 'файлов')}"
        out.append(
            f"нет якоря {anchor} — {len(files)} {plural(len(files), 'переход', 'перехода', 'переходов')} · {prefix}"
        )
    return out


def status_block(data):
    """Markdown-блок проверок для STATUS.md."""
    lines = [f"<!-- CHECK:BEGIN — генерируется tools/check_site.py, руками не править -->", ""]
    lines.append(f"**Проверено:** {data['date']}")
    lines.append("")
    for title, problems in data["checks"]:
        if problems:
            lines.append(f"- ❌ {title}")
            for p in summarize(problems):
                lines.append(f"  - {p}")
        else:
            lines.append(f"- ✅ {title}")
    lines.append("")
    total = len(data["checks"])
    failed = sum(1 for _, p in data["checks"] if p)
    lines.append(f"**Итог: {total - failed} из {total} проверок пройдено.**")
    lines.append("")
    lines.append("| Заглушка | Вхождений |")
    lines.append("|---|---|")
    for label, n in data["placeholders"].items():
        lines.append(f"| {label} | {n} |")
    lines.append("")
    lines.append("<!-- CHECK:END -->")
    return "\n".join(lines)


def update_status(data):
    path = ROOT / "STATUS.md"
    block = status_block(data)
    if not path.exists():
        path.write_text(block + "\n", encoding="utf-8")
        return f"создан {path.name}"
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(r"^<!-- CHECK:BEGIN.*?^<!-- CHECK:END -->", re.S | re.M)
    if not pattern.search(text):
        path.write_text(text.rstrip() + "\n\n" + block + "\n", encoding="utf-8")
        return "добавлен блок проверок"
    text = pattern.sub(lambda _: block, text)
    path.write_text(text, encoding="utf-8")
    return "блок проверок обновлён"


def main():
    ap = argparse.ArgumentParser(description="Проверка сайта «Лапы на диване»")
    ap.add_argument("--json", action="store_true", help="вывести JSON")
    ap.add_argument("--status", action="store_true", help="обновить блок в STATUS.md")
    ap.add_argument("--strict", action="store_true", help="код 1 при провалах")
    args = ap.parse_args()

    data = run()

    if args.status:
        print(update_status(data))
        print()
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(report(data))

    if args.strict and any(p for _, p in data["checks"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
