#!/usr/bin/env bash
# 주간 갱신 — GenRank.com API v2 에서 새 측정 주를 받아(data/raw) 계산 스냅샷(public/data/water-clock.json)과
# 정적 페이지 37쪽·og 21장을 다시 만든다. 사이트의 /api/snapshot(Pages Function)도 새 주가 오면 KV 가 6시간 안에
# 만료돼 다시 읽는다.
#   사용: GENRANK_API_KEY=... bash scripts/refresh_week.sh     (키는 환경변수로만 · 저장소·로그에 값 없음)
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -z "${GENRANK_API_KEY:-}" ]; then echo "GENRANK_API_KEY 환경변수가 필요합니다." >&2; exit 1; fi
python3 scripts/snapshot.py --fetch
python3 scripts/build.py
git add data/raw public/data public/index.html public/d public/q public/c public/week public/method public/og public/og.png public/sitemap.xml
if git diff --cached --quiet; then echo "no changes"; else git commit -m "data: weekly GenRank snapshot $(date -u +%Y-%m-%d)"; fi
