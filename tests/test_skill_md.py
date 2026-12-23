# -*- coding: utf-8 -*-
"""SKILL.md đúng định dạng Agent Skills và mọi file nó trỏ tới đều có thật."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "SKILL.md").read_text(encoding="utf-8")


def frontmatter():
    m = re.match(r"---\n(.*?)\n---\n", TEXT, re.S)
    assert m, "thiếu frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines())


def test_frontmatter():
    fm = frontmatter()
    assert set(fm) == {"name", "description"}
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", fm["name"]) and len(fm["name"]) <= 64
    d = fm["description"]
    assert 200 <= len(d) <= 1024 and "<" not in d and ">" not in d


def test_body_ngan():
    assert len(TEXT.splitlines()) < 300


def test_file_duoc_nhac_toi_ton_tai():
    refs = set(re.findall(r"(?:references|scripts|data|config|standards)/[\w./-]+\.(?:md|py|json)", TEXT))
    assert refs
    refs.discard("config/site.local.json")                    # file riêng của máy, không có trong bản clone mới
    missing = [r for r in refs if not (ROOT / r).exists() and not (ROOT / "scripts" / r).exists()]
    assert not missing, missing


def test_index_liet_ke_moi_reference():
    idx = (ROOT / "references" / "00_index.md").read_text(encoding="utf-8")
    for p in (ROOT / "references").glob("*.md"):
        if p.name != "00_index.md":
            assert p.name in idx and p.name in TEXT, p.name


def test_phien_ban_khop_changelog():
    v = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert f"## {v} " in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
