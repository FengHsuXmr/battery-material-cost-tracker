#!/bin/bash
# 一鍵執行：第一次會自動建立虛擬環境並安裝套件
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "第一次執行：建立虛擬環境並安裝套件…"
  python3 -m venv .venv || exit 1
fi
PY=.venv/bin/python
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt || exit 1
$PY fetch.py && $PY report.py && $PY europe.py || exit 1
[ -f data/quotes.csv ] || $PY sample_quotes.py   # 沒有報價資料時，先產生模擬資料
$PY quotes.py && $PY dashboard.py || exit 1
open reports/dashboard.html 2>/dev/null || xdg-open reports/dashboard.html 2>/dev/null
