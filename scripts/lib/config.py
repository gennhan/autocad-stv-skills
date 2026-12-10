# -*- coding: utf-8 -*-
"""Đường dẫn skill và cấu hình: config/site.local.json (riêng máy) → config/site.example.json; data/tcvn_cad.json."""
import json
import os
from functools import lru_cache
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = SKILL_ROOT / "config"
DATA_DIR = SKILL_ROOT / "data"
STANDARDS_DIR = SKILL_ROOT / "standards"


def _read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def site_local_path():
    """Cấu hình máy: biến môi trường AUTOCAD_STV_CONFIG (bản đóng gói .pyz đặt nó tới site.local.json cạnh file .pyz),
    không thì config/site.local.json."""
    env = os.environ.get("AUTOCAD_STV_CONFIG")
    return Path(env) if env else CONFIG_DIR / "site.local.json"


@lru_cache(maxsize=1)
def site():
    local = site_local_path()
    return _read_json(local if local.exists() else CONFIG_DIR / "site.example.json")


@lru_cache(maxsize=1)
def tcvn_cad():
    return _read_json(DATA_DIR / "tcvn_cad.json")


@lru_cache(maxsize=None)
def load_data(name):
    """data/<name> (JSON), ví dụ 'pdf_w1.json'."""
    return _read_json(DATA_DIR / name)


def expand(path):
    return os.path.expandvars(os.path.expanduser(path or ""))


def acad_version(version=None):
    """(phiên bản, {progid, acad_exe}) theo config; version=None → phiên bản mặc định."""
    cfg = site()["autocad"]
    v = str(version or cfg["phien_ban_mac_dinh"])
    if v not in cfg["phien_ban"]:
        raise KeyError(f"Chưa khai báo AutoCAD {v} trong config (có: {', '.join(cfg['phien_ban'])})")
    return v, cfg["phien_ban"][v]


def line_group(paper=None, group=None):
    """Nhóm nét ('0.5' | '0.7') theo khổ giấy (C02 §2.2) hoặc chỉ định trực tiếp."""
    t = tcvn_cad()["nhom_net"]
    if group:
        g = str(group)
        if g not in ("0.5", "0.7"):
            raise ValueError(f"Nhóm nét không hợp lệ: {group}")
        return g
    paper = (paper or site()["ban_ve"]["kho_giay_mac_dinh"]).upper()
    return t["theo_kho_giay"].get(paper, "0.5")
