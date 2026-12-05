#!/usr/bin/env python3
"""Суточная проверка кредитов Serper/Brave → Telegram/email.

  cd backend && .venv/bin/python scripts/check_search_credits.py

Cron (на проде, раз в сутки):
  15 9 * * * cd /root/markly/backend && .venv/bin/python scripts/check_search_credits.py >>/var/log/markly-credits.log 2>&1
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from app.services.search_credits import check_and_alert_credits

    result = check_and_alert_credits()
    # не печатаем сырые ключи; balance ок
    safe = {
        "serper_ok": (result.get("serper") or {}).get("ok"),
        "serper_balance": (result.get("serper") or {}).get("balance"),
        "brave_ok": (result.get("brave") or {}).get("ok"),
        "brave_status": (result.get("brave") or {}).get("status"),
        "alerts": result.get("alerts") or [],
    }
    print(json.dumps(safe, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
