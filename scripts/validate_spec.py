# -*- coding: utf-8 -*-
"""Kiểm spec stv.dwg/1.0 trước khi vẽ (không cần AutoCAD).

  py -3.14 scripts/validate_spec.py --spec spec.json [--profile thiet-ke] [--report reports/spec.json]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.spec import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
