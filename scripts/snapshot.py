#!/usr/bin/env python3
"""「물 시계」 주간 스냅샷 — GenRank API v2 원본을 받아 계산용 JSON으로 만든다.

사용:
  python3 scripts/snapshot.py            # data/raw/*.json 을 읽어 public/data/water-clock.json 생성
  python3 scripts/snapshot.py --fetch    # GenRank API v2에서 새로 받아 data/raw 를 덮어쓴 뒤 생성
  GENRANK_API_KEY=... python3 scripts/snapshot.py --fetch   # 키는 환경변수(GitHub Secrets)로만

호출하는 GenRank API v2 (전부 GET, Authorization: Bearer $GENRANK_API_KEY):
  /questions/home-air-best-humidity/results?language=ko
  /questions/home-air-best-humidity-2/results?language=ko
  /categories/products-home-air/questions?language=ko&limit=100
  /categories/products-home-air?language=ko
  /runs?language=ko&weeks=6
  /models?language=ko

계산식 (정격 기준, 최대치):
  지속(분) = floor(24 × 60 × 물통(L) ÷ 하루 제습량(L))       [제습기]
  지속(분) = floor(물통(L) × 1000 ÷ 가습량(mL/h) × 60)         [가열식 가습기]
  멈추는 시각 = 취침 시각 + 지속(분)
  하루 비움 횟수 = 하루 제습량 ÷ 물통
  월 전기요금 = W × 밤 길이(h) × 30 ÷ 1000 kWh → 한전 주택용(저압) 2026 누진표
               기본요금(910/1,600/7,300) + 구간별 전력량요금(120.0/214.6/307.3)
               + 기후환경요금 9원 + 연료비조정 +5원 → 부가세 10% → 전력산업기반기금 2.7% → 10원 미만 절사
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "public", "data", "water-clock.json")
API_BASE = "https://www.genrank.com/api/v2"
SITE = "https://water-clock.pages.dev"
GR_BASE = "https://www.genrank.com/ko-kr"

# ── 한국전력공사 주택용 전력(저압) 요금표 2026 (한전 사이버지점·생활법령, 2026-08 확인) ──
# 2026년 4분기 연료비조정단가 +5.0원/kWh. 동계(12~2월) 1,000kWh 초과분은 736.2원/kWh(슈퍼유저).
TARIFF = {
    "name": "한국전력 주택용 전력(저압) 2026",
    "blocks": [
        {"up_to": 200, "rate": 120.0},
        {"up_to": 400, "rate": 214.6},
        {"up_to": None, "rate": 307.3},
    ],
    "basic": [
        {"up_to": 200, "won": 910},
        {"up_to": 400, "won": 1600},
        {"up_to": None, "won": 7300},
    ],
    "climate_rate": 9.0,
    "fuel_rate": 5.0,
    "vat": 0.10,
    "fund": 0.027,
    "super_user_over_kwh": 1000,
    "super_user_rate": 736.2,
    "super_user_months": [12, 1, 2],
    "round_down_won": 10,
}


def won_bill(kwh):
    """가정 전체 월 사용량이 kwh일 때의 주택용 전력 요금(원, 10원 미만 절사)."""
    kwh = max(0.0, float(kwh))
    if kwh == 0:
        return 0
    energy = 0.0
    prev = 0
    for b in TARIFF["blocks"]:
        up = kwh if b["up_to"] is None else min(kwh, b["up_to"])
        if up > prev:
            energy += (up - prev) * b["rate"]
            prev = up
    basic = 910
    for b in TARIFF["basic"]:
        if b["up_to"] is None or kwh <= b["up_to"]:
            basic = b["won"]
            break
    climate = kwh * TARIFF["climate_rate"]
    fuel = kwh * TARIFF["fuel_rate"]
    sub = basic + energy + climate + fuel
    total = sub * (1 + TARIFF["vat"]) + sub * TARIFF["fund"]
    return int(total // TARIFF["round_down_won"] * TARIFF["round_down_won"])


# ── 답 원문에서 그대로 가져온 모델 표 (quote 는 원문 부분문자열과 대조해 검증한다) ──
DEHUM_SPECS = [
    {
        "id": "shinil-slim-13l", "name": "신일 슬림 13L", "brand": "신일", "model_no": "SDH-S167IM(N)",
        "daily_l": 13.0, "tank_l": 2.0, "watt": 227, "full_l": None,
        "tank_source": "제조사·판매 상세(SDH-S167IM): 물탱크 2L · 227W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "하루 제습량은 13L이고, 물통은 2L입니다",
        "note": "물통이 9개 중 가장 작습니다(2L). AI 답과 제조사 공표값이 같습니다.",
    },
    {
        "id": "carrier-20l", "name": "캐리어 20L", "brand": "캐리어", "model_no": "CDHB-200AXLWLXH",
        "daily_l": 20.0, "tank_l": 4.0, "watt": 300, "full_l": None,
        "tank_source": "다나와 공표 스펙(CDHB-200AXLWLXH): 물통 4L · 300W (자매 모델 315W)",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "물통은 4L이고, 내부 건조와",
        "note": "같은 20L인 쿠첸(물통 9L)보다 물통이 5L 작아 4.8시간 만에 찹니다.",
    },
    {
        "id": "lg-whisen-23l", "name": "LG 휘센 23L", "brand": "LG전자", "model_no": "DQ235MWGA",
        "daily_l": 23.0, "tank_l": 5.0, "watt": 365, "full_l": 4.1,
        "tank_source": "LG전자 공식 스펙: 물통 5.0L(만수 4.1L) · 365W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "하루 제습량은 23L이고, 물통은 5L입니다",
        "note": "물통은 5L지만 만수 자동정지 용량은 4.1L라 실제로는 3시간 30분쯤에 먼저 멈출 수 있습니다.",
    },
    {
        "id": "carrier-16l", "name": "캐리어 16L", "brand": "캐리어", "model_no": "YCDHM-C016LROW",
        "daily_l": 16.0, "tank_l": 4.0, "watt": 320, "full_l": None,
        "tank_source": "다나와 공표 스펙(클라윈드 16L YCDHM-C016LROW): 물통 4L · 320W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "물통은 4L이고, 에너지효율 1등급에",
        "note": "AI 답에서 이 모델의 에너지등급이 1등급(네이버 AI탭)과 2등급(Claude)으로 엇갈립니다.",
    },
    {
        "id": "lg-whisen-20l", "name": "LG 휘센 20L", "brand": "LG전자", "model_no": "DQ205PBBC · DQ205PSVA",
        "daily_l": 20.0, "tank_l": 5.0, "watt": 320, "full_l": 4.2,
        "tank_source": "LG전자 공식 스펙: 물통 5.0L(만수 4.2L) · 320W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "하루 제습량은 20L이고, 물통은 5L입니다",
        "note": "블루(DQ205PBBC)와 실버(DQ205PSVA)는 제습량·물통·소비전력이 같아 한 줄로 묶었습니다.",
    },
    {
        "id": "winix-12l", "name": "위닉스 12L", "brand": "위닉스", "model_no": "DXTH120-NEK",
        "daily_l": 12.0, "tank_l": 3.0, "watt": 315, "full_l": 2.2,
        "ai_tank_l": 4.0,
        "tank_source": "위닉스 사용설명서: 물통 전체 3.0L(만수 2.2L) · 315W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "하루 제습량은 12L이고, 물통은 4L입니다",
        "note": "AI 답(네이버 AI탭)은 물통을 4L라고 했지만 제조사 사용설명서는 전체 3.0L·만수 2.2L입니다. 이 모델은 AI 답 숫자로는 8.0시간(07:00)이지만 제조사 공표 3L로 계산하면 6.0시간(05:00)에 찹니다.",
    },
    {
        "id": "winix-24l", "name": "위닉스 뽀송 인버터 24L", "brand": "위닉스", "model_no": "DXWH248-PEK",
        "daily_l": 24.0, "tank_l": 6.3, "watt": 380, "full_l": 5.5,
        "tank_source": "제조사·판매 표기(DXWH248-PEK): 물통 6.3L(만수 5.5L) · 380W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "하루 제습량은 24L이고, 물통은 6.3L입니다",
        "note": "하루 제습량이 가장 커서(24L) 물통 6.3L로도 6시간 18분 만에 찹니다.",
    },
    {
        "id": "samsung-18l", "name": "삼성 인버터 18L", "brand": "삼성전자", "model_no": "AY18CG7500GGD",
        "daily_l": 18.0, "tank_l": 6.0, "watt": 280, "full_l": 5.0,
        "tank_source": "삼성전자 공식 스펙: 물통 6L(만수 5L) · 280W",
        "ai_model": "serpapi/google-ai-overview", "ai_answer": "구글 AI 개요",
        "quote": "18L 대용량 제습과 6L 넉넉한 물통 용량",
        "note": "물통 6L로 딱 8.0시간(07:00)을 채웁니다. 만수 자동정지 용량 5L 기준으로는 6시간 40분에 먼저 멈춥니다.",
    },
    {
        "id": "cuchen-20l", "name": "쿠첸 퓨어슬립 20L", "brand": "쿠첸", "model_no": "CDH-BF200W",
        "daily_l": 20.0, "tank_l": 9.0, "watt": 300, "full_l": None,
        "tank_source": "다나와·제조사 표기(CDH-BF200W): 물통 9L · 300W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "하루 제습량은 20L인데 물통은 9L이고",
        "note": "9개 중 유일하게 밤 8시간을 넘겨 버팁니다(10시간 48분).",
    },
]
# 답에 이름은 있지만 물통 숫자가 없어 계산에서 빠진 모델(투명성 표기)
DEHUM_NAMED_NO_TANK = [
    {"name": "LG 휘센 오브제컬렉션 21L", "model_no": "DQ214MWGA", "from": "구글 AI 개요"},
    {"name": "위닉스 17L", "model_no": "DN3E170-LWK", "from": "구글 AI 개요"},
]

HUMID_SPECS = [
    {
        "id": "rezen-puremist-h05", "name": "르젠 퓨어미스트 2세대", "brand": "르젠", "model_no": "LZHD-H05",
        "tank_l": 4.0, "rate_ml_h": 510, "watt": 800,
        "source": "다나와·제조사 표기(LZHD-H05): 수조 4.0L · 최대분무량 510mL/h · 800W",
        "ai_model": "serpapi/google-ai-overview", "ai_answer": "구글 AI 개요",
        "quote": "수조 용량 4L / 가습량 510ml/h",
    },
    {
        "id": "zojirushi-eedch35k", "name": "조지루시 EE-DCH35K", "brand": "조지루시", "model_no": "EE-DCH35K",
        "tank_l": 3.1, "rate_ml_h": 370, "watt": 680,
        "source": "구글 AI 개요·Copilot 답: 수조 3.1L · 가습량 370mL/h · 680W",
        "ai_model": "serpapi/google-ai-overview", "ai_answer": "구글 AI 개요",
        "quote": "수조 용량 3.1L / 가습량 370ml/h",
    },
    {
        "id": "juko-fogni-zhlg901g", "name": "주코 포그니", "brand": "주코", "model_no": "ZH-LG901G",
        "tank_l": 4.3, "rate_ml_h": 800, "watt": None,
        "source": "구글 AI 개요 답: 수조 4.3L · 가습량 800mL/h",
        "ai_model": "serpapi/google-ai-overview", "ai_answer": "구글 AI 개요",
        "quote": "수조 용량 4.3L / 가습량 800ml/h",
    },
    {
        "id": "wellport-sti500", "name": "웰포트 티타늄 STi500", "brand": "웰포트", "model_no": "STi500",
        "tank_l": 5.1, "rate_ml_h": 600, "watt": None,
        "source": "구글 AI 개요 답: 수조 5.1L · 가습량 600mL/h",
        "ai_model": "serpapi/google-ai-overview", "ai_answer": "구글 AI 개요",
        "quote": "수조 용량 5.1L / 가습량 600ml/h",
    },
    {
        "id": "rezen-puredrop-2l", "name": "르젠 퓨어드롭 2L", "brand": "르젠", "model_no": "LZHD-200Y",
        "tank_l": 2.0, "rate_ml_h": 400, "watt": None,
        "source": "네이버 AI탭 답: 물통 2L · 가습량 400cc(400mL/h)",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "르젠 퓨어드롭 2L | 2L, 가습량 400cc",
    },
    {
        "id": "ddiolab-waterpot-33", "name": "디디오랩 워터팟 3.3L", "brand": "디디오랩", "model_no": "워터팟 3.3L",
        "tank_l": 3.3, "rate_ml_h": 580, "watt": None,
        "source": "네이버 AI탭 답: 물통 3.3L · 가습량 580cc(580mL/h)",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "디디오랩 워터팟 3.3L | 3.3L, 가습량 580cc",
    },
    {
        "id": "boare-douglaspro-3l", "name": "보아르 더글라스프로 3L", "brand": "보아르", "model_no": "더글라스프로 3L",
        "tank_l": 3.0, "rate_ml_h": 600, "watt": None,
        "source": "네이버 AI탭 답: 물통 3L · 가습량 600mL/h",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "보아르 더글라스프로 3L | 3L, 가습량 600ml",
    },
    {
        "id": "klizen-6l", "name": "끌리젠 6L", "brand": "끌리젠", "model_no": "끌리젠 6L",
        "tank_l": 6.0, "rate_ml_h": 550, "watt": None,
        "source": "네이버 AI탭 답: 물통 6L · 가습량 550cc(550mL/h)",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "끌리젠 6L | 6L, 가습량 550cc",
    },
    {
        "id": "zojirushi-eetah60k", "name": "조지루시 하이파워 4L", "brand": "조지루시", "model_no": "EE-TAH60K",
        "tank_l": 4.0, "rate_ml_h": 550, "watt": 895,
        "source": "네이버 AI탭 답: 물통 4L · 가습량 550cc(550mL/h) · 895W",
        "ai_model": "serpapi/naver-ai-mode", "ai_answer": "네이버 AI탭",
        "quote": "조지루시 하이파워 4L | 4L, 가습량 550cc",
    },
]

CONFIGS = [
    ("dehumidifier", "q_dehumidifier.json", "home-air-best-humidity", "제습기 어디 브랜드가 좋아?", "제습기"),
    ("humidifier", "q_humidifier.json", "home-air-best-humidity-2", "가열식 가습기 추천해 줘", "가열식 가습기"),
]


def fetch_raw():
    key = os.environ.get("GENRANK_API_KEY", "").strip()
    if not key:
        sys.exit("--fetch 에는 GENRANK_API_KEY 환경변수가 필요합니다.")
    jobs = [
        ("q_dehumidifier.json", "/questions/home-air-best-humidity/results?language=ko"),
        ("q_humidifier.json", "/questions/home-air-best-humidity-2/results?language=ko"),
        ("questions.json", "/categories/products-home-air/questions?language=ko&limit=100"),
        ("category.json", "/categories/products-home-air?language=ko"),
        ("runs.json", "/runs?language=ko&weeks=6"),
        ("models.json", "/models?language=ko"),
    ]
    for fname, path in jobs:
        req = urllib.request.Request(API_BASE + path, headers={"Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=40) as r:
            data = r.read()
        with open(os.path.join(RAW, fname), "wb") as f:
            f.write(data)
        print("fetched", path, len(data), "B ->", fname)


def load(fname):
    with open(os.path.join(RAW, fname), encoding="utf-8") as f:
        return json.load(f)


def floor_min(hours):
    return int(hours * 60 + 1e-9)


def hhmm_from_minutes(total_min):
    total_min = int(total_min) % (24 * 60)
    return "%02d:%02d" % (total_min // 60, total_min % 60)


def add_clock(hhmm, minutes):
    h, m = [int(x) for x in hhmm.split(":")]
    return hhmm_from_minutes(h * 60 + m + int(minutes))


def parse_start(s):
    h, m = [int(x) for x in s.split(":")]
    return h * 60 + m


def h_label(hours):
    return ("%.1f" % round(hours, 1))


def question_url(slug):
    return "%s/q/%s/" % (GR_BASE, slug)


def answer_stats(responses, kind, models):
    """답 원문에서 '숫자로 계산을 말했는지'를 센다 (정규식, 답 원문만 사용)."""
    total = len(responses)
    both, empties, energy, won = [], [], [], []
    numbers_re = re.compile(r"\d+(?:\.\d+)?\s*(?:L|l|리터|cc|ml|mL)")
    for r in responses:
        t = r.get("response_text", "")
        name = r.get("model_name") or r.get("model_id")
        if kind == "dehumidifier":
            has_tank = bool(re.search(r"물통[^.\n]{0,18}?\d+(?:\.\d+)?\s*(?:L|리터)|수조[^.\n]{0,10}?\d", t))
            has_cap = bool(re.search(r"(?:제습량|제습능력|대용량 제습|리터 제습|\d+\s*L\s*대용량)", t)) and bool(
                re.search(r"\d+(?:\.\d+)?\s*(?:L|l|리터)", t))
            if has_tank and has_cap:
                both.append(name)
            if re.search(r"비[우움][^.\n]{0,25}\d+\s*(?:번|회)|\d+\s*(?:번|회)[^.\n]{0,20}비[우움]", t):
                empties.append(name)
        else:
            has_tank = bool(re.search(r"(?:물통|수조|용량)[^.\n]{0,16}?\d+(?:\.\d+)?\s*(?:L|리터)|\d+(?:\.\d+)?\s*L\s*(?:물통|수조|대용량|용량)", t))
            has_rate = bool(re.search(r"\d+(?:\.\d+)?\s*(?:ml|mL|cc)\s*/?\s*(?:h|시간)?", t))
            if has_tank and has_rate:
                both.append(name)
            if re.search(r"비[우움][^.\n]{0,25}\d+\s*(?:번|회)|\d+\s*(?:번|회)[^.\n]{0,20}비[우움]", t):
                empties.append(name)
        if re.search(r"효율", t):
            energy.append(name)
        if re.search(r"전기(?:세|요금)[^.\n]{0,30}\d[\d,]*\s*원|월[^.\n]{0,10}전기요금[^.\n]{0,16}\d[\d,]*\s*원", t):
            won.append(name)
    return {
        "answers_total": total,
        "answers_calculating_both": len(both),
        "answers_calculating_both_names": both,
        "answers_stating_empties": len(empties),
        "answers_stating_empties_names": empties,
        "answers_mentioning_efficiency": len(energy),
        "answers_mentioning_efficiency_names": energy,
        "answers_giving_won_bill": len(won),
        "answers_giving_won_bill_names": won,
    }


def build_mode(kind, raw, models):
    responses = raw.get("responses", [])
    model_names = {m["model_id"]: m["name"] for m in raw.get("models", [])}
    for r in responses:
        r["model_name"] = model_names.get(r.get("model_id"), r.get("model_id"))
    full_text = "\n".join(r.get("response_text", "") for r in responses)
    all_text = full_text
    specs = DEHUM_SPECS if kind == "dehumidifier" else HUMID_SPECS
    out_models = []
    for sp in specs:
        quote = sp["quote"]
        if quote not in all_text:
            sys.exit("quote not found in %s answers: %r" % (kind, quote))
        src_ok = any(sp.get("ai_model") == r["model_id"] and quote in r.get("response_text", "") for r in responses)
        if not src_ok:
            sys.exit("quote is not from the named answer %s: %r" % (sp.get("ai_model"), quote))
        m = dict(sp)
        m.pop("ai_model", None)
        if kind == "dehumidifier":
            dur_min = int(24 * 60 * m["tank_l"] / m["daily_l"] + 1e-9)
            m["ai_tank_l"] = m.get("ai_tank_l", m["tank_l"])
            m["ai_duration_min"] = int(24 * 60 * m["ai_tank_l"] / m["daily_l"] + 1e-9)
            m["empties_per_day"] = round(m["daily_l"] / m["tank_l"], 1)
            m["kwh_month_8h"] = round(m["watt"] * 8 * 30 / 1000.0, 1)
            m["bill_month_8h"] = won_bill(m["kwh_month_8h"])
        else:
            dur_min = int(m["tank_l"] * 1000.0 / m["rate_ml_h"] * 60 + 1e-9)
            m["empties_per_day"] = round(24 * 60 / dur_min, 1)
            if m.get("watt"):
                m["kwh_month_8h"] = round(m["watt"] * 8 * 30 / 1000.0, 1)
                m["bill_month_8h"] = won_bill(m["kwh_month_8h"])
        m["duration_min"] = dur_min
        m["duration_h"] = round(dur_min / 60.0, 1)
        m["refills_for_8h"] = max(0, -(-480 // dur_min) - 1)
        m["url"] = "/d/%s/" % m["id"]
        m["tank_verified"] = not (m.get("ai_tank_l") and abs(m["ai_tank_l"] - m["tank_l"]) > 1e-6)
        out_models.append(m)
    stats = answer_stats(responses, kind, out_models)
    stats["models_calculated"] = len(out_models)
    stats["models_named"] = len(out_models) + (len(DEHUM_NAMED_NO_TANK) if kind == "dehumidifier" else 0)
    stats["fail_8h"] = sum(1 for m in out_models if m["duration_min"] < 480)
    stats["exact_8h"] = sum(1 for m in out_models if m["duration_min"] == 480)
    stats["pass_8h"] = sum(1 for m in out_models if m["duration_min"] > 480)
    stats["fail_8h_ai_numbers"] = sum(1 for m in out_models if m.get("ai_duration_min", m["duration_min"]) < 480)
    stats["mismatched_tank_models"] = [m["name"] for m in out_models if not m["tank_verified"]]
    stats["measured_week"] = raw.get("week_start")
    stats["measured_at"] = (raw.get("meta") or {}).get("measured_at")
    stats["methodology_version"] = raw.get("methodology_version")
    q = raw.get("question", {})
    responses_pub = [{
        "model_id": r.get("model_id"), "model_name": r.get("model_name"),
        "measured_at": r.get("measured_at"), "route": r.get("route"),
    } for r in responses]
    return {
        "kind": kind,
        "question": {
            "slug": q.get("slug"), "text": q.get("text"), "status": q.get("status"),
            "url": question_url(q.get("slug")),
            "week_start": raw.get("week_start"),
            "measured_at": stats["measured_at"],
            "methodology_version": stats["methodology_version"],
        },
        "responses": responses_pub,
        "stats": stats,
        "models": out_models,
        "named_without_numbers": DEHUM_NAMED_NO_TANK if kind == "dehumidifier" else [],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    if args.fetch:
        fetch_raw()
    models_raw = load("models.json")
    runs_raw = load("runs.json")
    cat_raw = load("category.json")
    qs_raw = load("questions.json")
    modes = {}
    for kind, fname, slug, text, label in CONFIGS:
        modes[kind] = build_mode(kind, load(fname), models_raw)
        modes[kind]["label"] = label
    weeks = sorted({m["question"]["week_start"] for m in modes.values()})
    out = {
        "site": {
            "name": "물 시계",
            "tagline": "폰이 제습기 물통이 된다 — 밤 8시간, 물이 어디까지 차나",
            "url": SITE,
            "genrank": "https://www.genrank.com/",
            "genrank_ko": GR_BASE,
            "repo": "https://github.com/jinha4826-ship-it/water-clock",
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "weeks": weeks,
        },
        "tariff": TARIFF,
        "category": {
            "key": cat_raw["category"]["key"],
            "name_ko": cat_raw["category"]["name_ko"],
            "name_en": cat_raw["category"].get("name_en"),
            "url": "%s/c/%s" % (GR_BASE, cat_raw["category"]["key"]),
            "leaders": cat_raw["category"].get("leaders", []),
            "brands": cat_raw["category"].get("brands"),
        },
        "questions": [
            {"slug": q.get("slug"), "text": q.get("text"), "status": q.get("status")}
            for q in qs_raw.get("questions", [])
        ],
        "runs": [
            {"week_start": r.get("week_start"), "status": r.get("status"),
             "questions_completed": r.get("questions_completed"), "questions_total": r.get("questions_total")}
            for r in runs_raw.get("runs", [])
        ],
        "models_ai": [{"id": m.get("model_id"), "name": m.get("name"), "provider": m.get("provider"),
                       "weight": m.get("weight")} for m in models_raw.get("models", [])],
        "modes": modes,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for kind, m in modes.items():
        s = m["stats"]
        print("[%s] week=%s answers=%d both-numbers=%d(%s) empties-stated=%d efficiency=%d won=%d" % (
            kind, m["question"]["week_start"], s["answers_total"], s["answers_calculating_both"],
            ", ".join(s["answers_calculating_both_names"]), s["answers_stating_empties"],
            s["answers_mentioning_efficiency"], s["answers_giving_won_bill"]))
        print("   models=%d fail8=%d exact8=%d pass8=%d fail8_by_ai_numbers=%d mismatched=%s" % (
            s["models_calculated"], s["fail_8h"], s["exact_8h"], s["pass_8h"], s["fail_8h_ai_numbers"],
            s["mismatched_tank_models"]))
        for mm in m["models"]:
            print("   %-22s %5.1fL → %3dh%02dm (%s)  empty=%.1f  bill=%s" % (
                mm["name"], mm["tank_l"], mm["duration_min"] // 60, mm["duration_min"] % 60,
                add_clock("23:00", mm["duration_min"]), mm["empties_per_day"],
                mm.get("bill_month_8h", "-")))
    print("wrote", OUT, os.path.getsize(OUT), "B")


if __name__ == "__main__":
    main()
