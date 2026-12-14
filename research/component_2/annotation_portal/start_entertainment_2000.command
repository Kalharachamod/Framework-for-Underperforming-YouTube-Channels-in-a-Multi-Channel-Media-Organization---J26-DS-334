#!/bin/zsh
cd "$(dirname "$0")/../../.." || exit 1
if curl --max-time 2 -fsS http://127.0.0.1:8507/_stcore/health 2>/dev/null | grep -q '^ok'; then
  open http://127.0.0.1:8507
else
  exec .venv/bin/python -m streamlit run research/component_2/annotation_portal/entertainment_annotation_app.py --server.address=127.0.0.1 --server.port=8507 --server.headless=false --browser.gatherUsageStats=false --server.fileWatcherType=none
fi
