#!/usr/bin/env python3
"""「물 시계」 정적 사이트 빌더 — 스냅샷 JSON 하나로 모든 페이지·og 그림·sitemap을 만든다.

  python3 scripts/build.py

만든다:
  public/index.html (첫 화면 + 9개 물통 비교 + 전기요금 장부 + 계산식; 첫 HTML에 본문 포함)
  public/d/{id}/index.html (모델 18쪽: 제습기 9 · 가습기 9)
  public/q/{slug}/index.html (질문 13쪽 — 측정된 2개는 계산표, 나머지 11개는 빈 결과 안내)
  public/c/products-home-air/index.html
  public/week/{week}/index.html (2026-12-27 · 2026-10-25)
  public/method/index.html
  public/og.png, public/og/*.png (1200×630), public/sitemap.xml, public/robots.txt
"""
import datetime as dt
import html as H
import json
import math
import os
import urllib.parse

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")
SNAP = os.path.join(PUBLIC, "data", "water-clock.json")
BASE = "https://water-clock.pages.dev"
GR = "https://www.genrank.com/ko-kr"
def _find_font(cands, fc_name=None):
    """og 그림용 글꼴 파일 — 이 환경 경로 → GitHub Actions(Ubuntu) 경로 → fc-match 순."""
    import subprocess
    for c in cands:
        if os.path.exists(c):
            return c
    if fc_name:
        try:
            out = subprocess.run(["fc-match", "-f", "%{file}", fc_name], capture_output=True, text=True, timeout=10)
            p = (out.stdout or "").strip()
            if p and os.path.exists(p):
                return p
        except Exception:
            pass
    return cands[0]


SERIF = _find_font([
    "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSerifCJKkr-Regular.otf",
], "Noto Serif CJK KR")
SANS_B = _find_font([
    "/workspace/.local/share/fonts/NanumGothic-Bold.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic-Bold.ttf",
], "NanumGothic:bold")
SANS_R = _find_font([
    "/workspace/.local/share/fonts/NanumGothic-Regular.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic-Regular.ttf",
], "NanumGothic")

PAPER = (243, 245, 242)
INK = (23, 32, 29)
MUTED = (86, 100, 94)
RULE = (199, 208, 202)
WATER = (46, 111, 126)
WATER_DEEP = (31, 83, 96)
WATER_PALE = (219, 232, 231)

with open(SNAP, encoding="utf-8") as _f:
    SNAP_DATA = json.load(_f)

SITE = SNAP_DATA["site"]
MODES = SNAP_DATA["modes"]
TARIFF = SNAP_DATA["tariff"]
DEH = MODES["dehumidifier"]
HUM = MODES["humidifier"]


def esc(s):
    return H.escape(str(s if s is not None else ""), quote=True)


def add_clock(hhmm, minutes, day_note=False):
    h, m = [int(x) for x in hhmm.split(":")]
    total = h * 60 + m + int(minutes)
    days = total // 1440
    total %= 1440
    s = "%02d:%02d" % (total // 60, total % 60)
    return (s, days) if day_note else s


def hm(minutes):
    minutes = int(minutes)
    h, m = divmod(minutes, 60)
    if h and m:
        return "%d시간 %d분" % (h, m)
    if h:
        return "%d시간" % h
    return "%d분" % m


def num(v, digits=1):
    return ("%." + str(digits) + "f") % v


def won(n):
    return "{:,}원".format(int(round(n)))


def model_by_id(mode_key, mid):
    for m in MODES[mode_key]["models"]:
        if m["id"] == mid:
            return m
    return MODES[mode_key]["models"][0]


# ───────────────────────── 전기요금 (snapshot.py 와 같은 식) ─────────────────────────
def bill_breakdown(kwh):
    kwh = max(0.0, float(kwh))
    if kwh == 0:
        return {"kwh": 0, "blocks": [], "basic": 0, "energy": 0, "climate": 0, "fuel": 0,
                "sub": 0, "vat": 0, "fund": 0, "total": 0}
    blocks = []
    energy = 0.0
    prev = 0
    for b in TARIFF["blocks"]:
        up = kwh if b["up_to"] is None else min(kwh, b["up_to"])
        if up > prev:
            blocks.append({"from": prev, "to": up, "kwh": up - prev, "rate": b["rate"], "won": (up - prev) * b["rate"]})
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
    vat = sub * TARIFF["vat"]
    fund = sub * TARIFF["fund"]
    total = int((sub + vat + fund) // TARIFF["round_down_won"] * TARIFF["round_down_won"])
    return {"kwh": kwh, "blocks": blocks, "basic": basic, "energy": energy, "climate": climate,
            "fuel": fuel, "sub": sub, "vat": vat, "fund": fund, "total": total}


# ───────────────────────── 물통 그림 ─────────────────────────
GX, GW = 26, 84          # 유리 왼쪽 x, 폭
GTOP, GBOT = 12, 248     # 유리 위/아래
WTOP, WBOT = 20, 248     # 물이 찰 수 있는 위/아래
GH = WBOT - WTOP


def tank_ticks(tank_l):
    cands = [0.25, 0.5, 1, 1.5, 2, 2.5, 3, 4, 5]
    step = cands[-1]
    for c in cands:
        if tank_l / c <= 5.0:
            step = c
            break
    ticks = []
    v = 0.0
    while v <= tank_l + 1e-6:
        frac = v / tank_l
        y = WBOT - frac * GH
        major = abs(v - round(v)) < 1e-6 or abs(v * 2 - round(v * 2)) < 1e-6 and step >= 1
        label = ("%d" % round(v) if abs(v - round(v)) < 1e-6 else ("%.1f" % v).rstrip("0").rstrip(".")) + "L"
        ticks.append((v, y, major or abs(v % (step * 2)) < 1e-6, label))
        v += step
    return ticks, step


def tank_svg(model, mode_key, frac, stop_label, uid="t", cls="tank", bedtime="23:00", night_h=8):
    """frac: 지금 보여 줄 물 높이 비율(0~1). stop_label: 점선 옆에 붙일 짧은 글자."""
    tank_l = model["tank_l"]
    frac = max(0.0, min(1.0, frac))
    wy = WBOT - frac * GH
    wh = frac * GH
    clip = "clip-%s" % uid
    ticks, _step = tank_ticks(tank_l)
    t = []
    for v, y, major, label in ticks:
        x2 = GX + (12 if major else 7)
        t.append('<line class="tick%s" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' % (" major" if major else "", GX, y, x2, y))
        if major and v <= tank_l + 1e-6:
            t.append('<text class="tick-label" x="%d" y="%.1f" text-anchor="end">%s</text>' % (GX - 4, y + 3.2, esc(label)))
    tag_w = max(30.0, len(stop_label) * 6.2 + 8)
    tag_y = wy - 18 if wy - 18 > WTOP + 4 else wy + 4
    stop = ""
    if frac > 0.01:
        stop = (
            f'<line class="stop-mark" x1="{GX - 4}" y1="{wy:.1f}" x2="{GX + GW + 4}" y2="{wy:.1f}"/>'
            f'<rect x="{GX + 6}" y="{tag_y:.1f}" width="{tag_w:.1f}" height="14" fill="rgb(243,245,242)" stroke="none" opacity="0.92"/>'
            f'<text class="stop-tag" x="{GX + 10}" y="{tag_y + 10.5:.1f}">{esc(stop_label)}</text>'
        )
    drop_x = GX + GW / 2
    aria = esc("%s 물통 %.1fL, 지금 수위 %d%%, %s" % (model["name"], tank_l, round(frac * 100), stop_label))
    glass = f"M{GX} {GTOP} H{GX + GW} V{GBOT - 12} A12 12 0 0 1 {GX + GW - 12} {GBOT} H{GX + 12} A12 12 0 0 1 {GX} {GBOT - 12} Z"
    return (
        f'<svg class="{cls}" viewBox="0 0 132 262" role="img" aria-label="{aria}">'
        f'<defs><clipPath id="{clip}"><path d="{glass}"/></clipPath></defs>'
        f'<path class="glass" d="{glass}"/>'
        f'<line class="rim" x1="{GX - 10}" y1="{GTOP}" x2="{GX + GW + 10}" y2="{GTOP}"/>'
        f'<g clip-path="url(#{clip})">'
        f'<rect class="water" id="{uid}-water" x="{GX}" y="{wy:.1f}" width="{GW}" height="{max(0.0, wh):.1f}"/>'
        f'<line class="surface" id="{uid}-surface" x1="{GX}" y1="{wy:.1f}" x2="{GX + GW}" y2="{wy:.1f}"/>'
        '</g>'
        f'<circle class="drop" cx="{drop_x:.0f}" cy="{WTOP - 30}" r="3"/>'
        + "".join(t) + stop +
        '</svg>'
    )


def stop_clock(model, bedtime="23:00", night_h=8):
    return add_clock(bedtime, model["duration_min"])


def stage_facts(model, mode_key, bedtime="23:00", night_h=8):
    """현재 모델·취침시각·밤 길이에 대한 모든 문구와 수치."""
    dur = model["duration_min"]
    night_min = int(night_h * 60)
    stop = add_clock(bedtime, dur)
    wake = add_clock(bedtime, night_min)
    frac_final = min(night_min, dur) / float(dur) if dur else 0
    if dur < night_min:
        verdict = "fail"
        diff = night_min - dur
        badge = "밤 %d시간 못 버팀 · %s 일찍" % (night_h, hm(diff))
        progress = "밤이 끝나는 %s 전에 %s에 멈춥니다 — %s 일찍." % (wake, stop, hm(diff))
        sub1 = "%s에 켜면 <span class=\"em\">%s</span> 뒤, 물통 %s가 찹니다." % (bedtime, hm(dur), fmt_l(model["tank_l"]))
    elif dur == night_min:
        verdict = "exact"
        badge = "밤 %d시간에 딱 참"
        badge = "밤 %d시간에 딱 참" % night_h
        progress = "밤이 끝나는 %s와 같은 시각에 물통이 찹니다." % wake
        sub1 = "%s에 켜면 <span class=\"em\">%s</span> 뒤 물통이 가득 찹니다." % (bedtime, hm(dur))
    else:
        verdict = "pass"
        extra = dur - night_min
        badge = "밤새 버팀 · %s 더 남음" % hm(extra)
        progress = "밤이 끝나는 %s에 물통이 <b>%d%%</b> 차 있습니다 — 밤새 버팀." % (wake, round(frac_final * 100))
        sub1 = "%s에 켜면 물통은 <span class=\"em\">%s</span>에 차고, 밤 %d시간(%s)이 끝날 때 <span class=\"em\">%d%%</span> 차 있습니다." % (
            bedtime, stop, night_h, wake, round(frac_final * 100))
    sub2 = "하루 %s번 비움 · 지속 %s" % (num(model["empties_per_day"], 1), hm(dur))
    return {"stop": stop, "wake": wake, "frac": frac_final, "verdict": verdict, "badge": badge,
            "progress": progress, "sub1": sub1, "sub2": sub2, "dur": dur, "night_min": night_min}


def fmt_l(v):
    return ("%g" % v) + "L"


def stop_tag_text(f):
    return "%s 멈춤" % f["stop"] if f["verdict"] == "fail" else ("%s 밤 끝" % f["wake"])


# ───────────────────────── HTML 조각 ─────────────────────────
def head(title, desc, path, og_path, extra=""):
    url = BASE + path
    og = BASE + og_path
    return (
        '<!doctype html>\n<html lang="ko"><head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{esc(title)}</title>\n<meta name="description" content="{esc(desc)}">\n'
        f'<link rel="canonical" href="{esc(url)}">\n'
        '<meta property="og:type" content="website"><meta property="og:site_name" content="물 시계">\n'
        f'<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">\n'
        f'<meta property="og:url" content="{esc(url)}"><meta property="og:image" content="{esc(og)}">\n'
        '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">\n'
        '<meta property="og:locale" content="ko_KR"><meta name="twitter:card" content="summary_large_image">\n'
        '<meta name="theme-color" content="#f3f5f2">\n'
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
        f'<link rel="stylesheet" href="/styles.css">{extra}\n</head>\n'
    )


def top_bar(inner_right=None):
    right = inner_right or ('<span class="muted" style="font-size:11.5px">2026-12-27주 측정 · 출처: GenRank.com</span>')
    return (
        '<header class="top">'
        '<a class="brand" href="/">물<span class="dot"> </span>시계</a>'
        f'{right}'
        '</header>\n'
    )


def footer():
    return (
        '<footer class="foot">'
        '<p class="live-state" id="liveState">불러오는 중… GenRank.com API v2 /api/snapshot</p>'
        f'<p><b>물 시계</b> — 폰이 제습기·가열식 가습기의 물통이 됩니다. 숫자 출처: '
        f'<a href="{esc(DEH["question"]["url"])}">GenRank.com 「{esc(DEH["question"]["text"])}」</a> · '
        f'<a href="{esc(HUM["question"]["url"])}">「{esc(HUM["question"]["text"])}」</a> · '
        f'<a href="{esc(SNAP_DATA["category"]["url"])}">{esc(SNAP_DATA["category"]["name_ko"])} 카테고리</a>. '
        f'측정 주 {esc(DEH["question"]["week_start"])}(제습기) · {esc(HUM["question"]["week_start"])}(가열식 가습기). '
        f'코드 <a href="{esc(SITE["repo"])}">GitHub</a> (MIT).</p>'
        '<p>AI 추천 횟수는 품질 순위가 아닙니다. 지속 시간은 제조사 정격 기준 최대치라 실제 제습량·가습량이 줄면 물이 더 오래 갑니다. '
        '물통이 차면 만수(수위) 감지로 기기가 자동으로 멈춥니다. 월 전기요금은 한전 주택용(저압) 2026 요금표로 계산한 어림값입니다.</p>'
        '</footer>\n'
    )


def chip_links(mode_key):
    models = MODES[mode_key]["models"]
    return '<div class="chips">' + "".join(
        f'<a href="{esc(m["url"])}">{esc(m["name"])}</a>' for m in models) + '</div>'


def rack_html(mode_key, active_id, hidden=False):
    models = sorted(MODES[mode_key]["models"], key=lambda m: (m["duration_min"], m["name"]))
    max_d = max(m["duration_min"] for m in models)
    pct8 = 480.0 / max_d * 100.0
    rows = []
    for m in models:
        pct = m["duration_min"] / max_d * 100.0
        f = stage_facts(m, mode_key)
        rows.append(
            f'<button type="button" class="rack-row" data-rack="{esc(mode_key)}" data-model="{esc(m["id"])}" aria-pressed="{"true" if m["id"] == active_id else "false"}">'
            f'<span class="rack-name">{esc(m["name"])}</span>'
            f'<span class="rack-tube"><span class="rack-fill" style="width:{pct:.1f}%"></span><span class="rack-line8" style="left:{pct8:.1f}%"></span></span>'
            f'<span class="rack-dur">{m["duration_h"]:.1f}h<span class="stop">{esc(f["stop"]) + " 멈춤" if f["verdict"] == "fail" else ("밤 끝 " + f["wake"] if f["verdict"] == "exact" else "밤새 버팀")}</span></span>'
            f'</button>'
        )
    hid = ' hidden' if hidden else ''
    return (
        f'<div class="rack" data-rack-block="{esc(mode_key)}"{hid}>'
        f'<div class="rack-scale"><span class="mark8" style="left:{pct8:.1f}%">밤 8시간 = 07:00</span></div>'
        + "".join(rows) +
        f'<p class="small" style="margin-top:6px">가로 막대 하나가 물통 하나입니다. 물이 찬 길이는 23:00부터 지속 시간(최대 {hm(max_d)}). 점선이 밤 8시간(07:00)이에요. 줄을 누르면 그 모델로 물통이 바뀝니다.</p>'
        '</div>'
    )


def ledger_rows_html(model, night_h=8, base_kwh=0.0):
    if not model.get("watt"):
        return '<p class="small">이 모델은 공개된 소비전력 스펙이 없어 전기요금을 계산하지 않습니다.</p>'
    kwh = model["watt"] * night_h * 30 / 1000.0
    b = bill_breakdown(kwh)
    b0 = bill_breakdown(base_kwh)
    b1 = bill_breakdown(base_kwh + kwh)
    rows = []
    rows.append(f'<tr><th>소비전력 × 밤 {night_h}시간 × 30일</th><td>{model["watt"]}W → {num(kwh, 1)} kWh</td></tr>')
    if base_kwh:
        rows.append(f'<tr><th>집 전체 월 사용량(가정)</th><td>{num(base_kwh, 0)} kWh</td></tr>')
    rows.append(f'<tr><th>기본요금</th><td>{won(b["basic"])}</td></tr>')
    for blk in b["blocks"]:
        rows.append(f'<tr><th>전력량요금 ({blk["from"]:.0f}~{blk["to"]:.0f} kWh × {blk["rate"]:.1f}원)</th><td>{won(blk["won"])}</td></tr>')
    rows.append(f'<tr><th>기후환경요금 ({num(kwh,1)} kWh × 9원)</th><td>{won(b["climate"])}</td></tr>')
    rows.append(f'<tr><th>연료비조정 ({num(kwh,1)} kWh × 5원)</th><td>{won(b["fuel"])}</td></tr>')
    rows.append(f'<tr><th>부가세 10% + 전력산업기반기금 2.7%</th><td>{won(b["vat"] + b["fund"])}</td></tr>')
    rows.append(f'<tr class="total"><th>이 기기만 쓴 달 월 전기요금</th><td>{won(b["total"])}</td></tr>')
    if base_kwh:
        rows.append(f'<tr class="total"><th>다른 가전 사용량에 더했을 때 이 기기 몫</th><td>+{won(b1["total"] - b0["total"])}</td></tr>')
    return "".join(rows)


def compare_html():
    a = model_by_id("dehumidifier", "carrier-20l")
    b = model_by_id("dehumidifier", "cuchen-20l")
    fa = stage_facts(a, "dehumidifier")
    fb = stage_facts(b, "dehumidifier")
    ratio = b["duration_min"] / a["duration_min"]
    return (
        '<div class="compare">'
        '<div class="cmp-item">' + tank_svg(a, "dehumidifier", 1.0, stop_tag_text(fa), uid="cmp-a") +
        f'<div class="cmp-text"><b>{esc(a["name"])}</b> · 물통 {fmt_l(a["tank_l"])}<br>'
        f'하루 {a["daily_l"]:g}L · <span class="big">{hm(a["duration_min"])}</span><br>{esc(fa["stop"])}에 멈춤</div></div>'
        '<div class="cmp-item">' + tank_svg(b, "dehumidifier", 8.0 / 10.8, stop_tag_text(fb), uid="cmp-b") +
        f'<div class="cmp-text"><b>{esc(b["name"])}</b> · 물통 {fmt_l(b["tank_l"])}<br>'
        f'하루 {b["daily_l"]:g}L · <span class="big">{hm(b["duration_min"])}</span><br>밤새 버팀 ({esc(fb["stop"])}에 참)</div></div>'
        f'<div class="cmp-text"><span class="big">{ratio:.1f}배</span><br>같은 20L인데<br>물통 크기만 다름</div>'
        '</div>'
    )


def facts_html(mode_key):
    md = MODES[mode_key]
    s = md["stats"]
    q = md["question"]
    if mode_key == "dehumidifier":
        items = [
            f'<b>답 {s["answers_total"]}개 중 물통 비움 횟수(하루 제습량 ÷ 물통)나 밤새 버팀을 계산해 말한 답 <b>0개</b>.</b> '
            f'물통과 하루 제습량을 둘 다 숫자로 말한 답은 {s["answers_calculating_both"]}개({", ".join(esc(n) for n in s["answers_calculating_both_names"])})입니다.',
            f'그 {s["answers_calculating_both"]}개 답이 이름을 댄 제습기 {s["models_named"]}개 중 {s["models_calculated"]}개는 물통·하루 제습량 숫자가 있어 계산했습니다. '
            f'<b>밤 8시간(23:00→07:00)을 못 버티는 모델 {s["fail_8h"]}개</b>, 딱 8.0시간에 참 {s["exact_8h"]}개(삼성 인버터 18L), 넘겨 버티는 모델 {s["pass_8h"]}개(쿠첸 퓨어슬립 20L, 10시간 48분).',
            f'이름만 있고 물통 숫자가 없어 빠진 모델: {", ".join(esc(n["name"]) + "(" + esc(n["model_no"]) + ")" for n in md["named_without_numbers"])} — 구글 AI 개요 답에 이름만 있습니다.',
            f'AI 답 숫자를 그대로 쓰면 못 버팀이 {s["fail_8h_ai_numbers"]}개인데, 제조사 공표 물통으로 바로잡으면 {s["fail_8h"]}개가 됩니다. '
            f'어긋난 모델: <b>{", ".join(esc(n) for n in s["mismatched_tank_models"])}</b> — AI 답(네이버 AI탭)은 물통 4L, 위닉스 사용설명서는 전체 3.0L·만수 2.2L(6.0시간에 참).',
            f'답 {s["answers_total"]}개 모두 에너지 효율을 말했지만, <b>원 단위 월 전기요금을 말한 답 {s["answers_giving_won_bill"]}개</b>. '
            '그래서 소비전력(제조사·다나와 공표값)으로 한 달 밤 8시간 요금을 직접 계산했습니다.',
        ]
    else:
        items = [
            f'답 {s["answers_total"]}개 중 물통 용량과 시간당 가습량을 둘 다 숫자로 말한 답은 {s["answers_calculating_both"]}개'
            f'({", ".join(esc(n) for n in s["answers_calculating_both_names"])}).',
            f'그 답들에서 물통(L)과 가습량(mL/h)이 모두 있는 가열식 가습기 {s["models_calculated"]}개를 골라 계산했습니다. '
            f'<b>밤 8시간을 못 버티는 모델 {s["fail_8h"]}개</b>, 버티는 모델 {s["pass_8h"]}개.',
            f'가열식 가습기는 물을 끓여 내보내는 만큼 초음파식보다 물이 빨리 줍니다. 르젠 퓨어미스트 2세대(4L·510mL/h)는 7시간 50분 만에 물통이 차서 밤 8시간에 10분 모자라고, 끌리젠 6L(6L·550mL/h)는 10시간 54분을 버팁니다.',
            f'<b>측정 주 안내</b>: 「{esc(q["text"])}」는 {esc(q["week_start"])}주가 마지막 측정입니다(상태 {esc(q["status"])}). 그 뒤 새 측정이 없어 화면은 이 주의 답 {s["answers_total"]}개를 그대로 씁니다.',
        ]
    return '<ul class="facts">' + "".join(f"<li>{i}</li>" for i in items) + '</ul>'


def method_section():
    rows = "".join(
        f'<tr><th>「{esc(m["question"]["text"])}」</th><td><a href="{esc(m["question"]["url"])}">{esc(m["question"]["slug"])}</a> · {esc(m["question"]["week_start"])}주 · 답 {m["stats"]["answers_total"]}개 · 방법론 v{esc(m["question"]["methodology_version"])}</td></tr>'
        for m in (DEH, HUM))
    return (
        '<section class="sec" id="method">'
        '<p class="sec-kicker">Method · 계산식과 출처</p>'
        '<h2 class="sec-title">어떻게 계산했나</h2>'
        '<div class="two-col"><div>'
        '<h3 class="ledger-h" style="font-family:var(--serif);font-size:17px;margin:6px 0">계산식</h3>'
        '<ul class="tight">'
        '<li>지속(분) = ⌊24 × 60 × 물통(L) ÷ 하루 제습량(L)⌋ — 제습기</li>'
        '<li>지속(분) = ⌊물통(L) × 1000 ÷ 가습량(mL/h) × 60⌋ — 가열식 가습기</li>'
        '<li>멈추는 시각 = 취침 시각 + 지속 / 하루 비움 = 하루 제습량 ÷ 물통</li>'
        '<li>월 전기요금 = W × 밤 길이(h) × 30 ÷ 1000 kWh → 한전 주택용(저압) 2026 누진표 '
        '(전력량 120.0·214.6·307.3원/kWh, 기본 910·1,600·7,300원, 기후환경 9원, 연료비조정 +5원 → 부가세 10% → 기금 2.7% → 10원 절사)</li>'
        '</ul>'
        '<p class="small">동계(12~2월) 1,000kWh 초과분은 736.2원/kWh(슈퍼유저)가 붙지만, 밤 8시간 제습기는 한 달 50~70kWh 수준이라 적용되지 않습니다. '
        '요금표: 한전 사이버지점 주택용 전력(2026-08 확인)·생활법령 기본공급약관·2026년 4분기 연료비조정단가.</p>'
        '</div><div>'
        '<h3 style="font-family:var(--serif);font-size:17px;margin:6px 0">GenRank.com API v2</h3>'
        '<ul class="api-list">'
        '<li><code>GET /api/v2/questions/home-air-best-humidity/results?language=ko</code> → 제습기 답 6개</li>'
        '<li><code>GET /api/v2/questions/home-air-best-humidity-2/results?language=ko</code> → 가열식 가습기 답 8개</li>'
        '<li><code>GET /api/v2/categories/products-home-air/questions?language=ko&amp;limit=100</code> → 질문 13개</li>'
        '<li><code>GET /api/v2/categories/products-home-air?language=ko</code> → 카테고리</li>'
        '<li><code>GET /api/v2/runs?language=ko&amp;weeks=6</code> · <code>/api/v2/models?language=ko</code></li>'
        '</ul>'
        '<p class="small">화면(<code>public/app.js</code>)은 같은 도메인의 Pages Function <code>/api/snapshot</code>'
        '(<code>worker/worker.js</code>)을 부릅니다. 함수가 <code>Authorization: Bearer env.GENRANK_API_KEY</code>로 위 경로를 '
        '실시간 호출해 답 원문에서 숫자를 읽고 계산한 뒤 Cache API(1시간)·KV(<code>WATER_CLOCK_KV</code>, 6시간 신선·8일 TTL)에 저장합니다. '
        '함수가 실패하면 화면은 <code>/data/water-clock.json</code> 정적 스냅샷으로 폴백합니다. '
        '주간 GitHub Actions가 같은 스냅샷을 커밋하고, 키는 Pages secret·Actions 시크릿에만 있습니다.</p>'
        '</div></div>'
        '<table class="ledger-table method-table" style="margin-top:12px">'
        '<tr><th>측정 질문</th><th style="text-align:left">GenRank.com 질문 페이지 · 측정 주 · 답 수</th></tr>'
        + rows + '</table>'
        '<p class="src-line">질문 원문과 페이지: '
        f'<a href="{esc(DEH["question"]["url"])}">{esc(DEH["question"]["url"])}</a> · '
        f'<a href="{esc(HUM["question"]["url"])}">{esc(HUM["question"]["url"])}</a> · '
        f'<a href="{esc(SNAP_DATA["category"]["url"])}">{esc(SNAP_DATA["category"]["url"])}</a></p>'
        '<details class="more"><summary>제조사 스펙 · 답 원문 대조 메모</summary>'
        '<ul class="tight" style="margin-top:8px">'
        + "".join(
            f'<li><b>{esc(m["name"])}</b> ({esc(m["model_no"])}) — {esc(m.get("tank_source") or m.get("source"))}. '
            f'답 원문({esc(m["ai_answer"])}): “{esc(m["quote"])}”. {esc(m.get("note", ""))}</li>'
            for m in DEH["models"] + HUM["models"])
        + '</ul></details>'
        '</section>'
    )


def stage_block(mode_key, model):
    f = stage_facts(model, mode_key)
    label = MODES[mode_key]["label"]
    # 첫 화면 한 줄 = 이 서비스가 무엇을 하는지 (발견 수치는 바로 아래 Found 절에)
    mode_hook = (
        'AI가 추천한 제습기가 밤 8시간을 버틸지, 물통이 차서 멈추는 시각을 계산합니다.'
        if mode_key == "dehumidifier" else
        'AI가 추천한 가열식 가습기 물통이 몇 시에 비는지 계산합니다.'
    )
    opts = "".join(
        f'<option value="{esc(m["id"])}"{" selected" if m["id"] == model["id"] else ""}>{esc(m["name"])} — {m["duration_h"]:.1f}h</option>'
        for m in MODES[mode_key]["models"])
    return (
        '<section class="stage" id="stage">'
        f'<p class="hook" id="hook">{mode_hook}</p>'
        '<div class="scene">'
        '<div class="tank-col">'
        + tank_svg(model, mode_key, f["frac"], stop_tag_text(f), uid="main") +
        f'<span class="tank-cap" id="tankCap">물통 {fmt_l(model["tank_l"])} · {esc(label)}</span>'
        '</div>'
        '<div class="readout">'
        '<div class="model-line"><span class="model-name" id="modelName">' + esc(model["name"]) + '</span>'
        f'<span class="model-no" id="modelNo">{esc(model["model_no"])}</span></div>'
        f'<div class="stop-line"><span class="stop-time" id="stopTime">{esc(f["stop"])}</span><span class="stop-suffix">에 멈춤</span></div>'
        f'<p class="sub-line" id="subLine">{f["sub1"]}<span class="muted" id="subLine2">{esc(f["sub2"])}</span></p>'
        f'<div><span class="badge {"fail" if f["verdict"] == "fail" else ""}" id="verdictBadge">{esc(f["badge"])}</span></div>'
        '</div>'
        '</div>'
        + next_actions_html(mode_key, model) +
        f'<p class="progress-line" id="progressLine" aria-live="polite">{f["progress"]}</p>'
        '<div class="controls">'
        f'<select class="model-select" id="modelSel" aria-label="{esc(label)} 모델">{opts}</select>'
        '<div class="row2">'
        '<label class="time-field">취침 <input type="text" id="bedtime" value="23:00" inputmode="numeric" maxlength="5" pattern="[0-9]{2}:[0-9]{2}" autocomplete="off" aria-label="취침 시각 (24시간 HH:MM)"></label>'
        '<div class="night-chips" role="group" aria-label="밤 길이">'
        '<button type="button" data-night="6" aria-pressed="false">6시간</button>'
        '<button type="button" data-night="8" aria-pressed="true">8시간</button>'
        '<button type="button" data-night="10" aria-pressed="false">10시간</button>'
        '</div></div>'
        '<button type="button" class="btn-primary" id="runBtn">밤 8시간 켜기</button>'
        '</div>'
        '<div id="note" class="note" hidden></div>'
        '</section>'
    )


def next_actions_html(mode_key, model):
    """멈춤 시각 결과 바로 아래 '다음 행동' — 같은 밤 버티는 대안 모델 · .ics 알림 · 비교표 · 제조사 제원."""
    md = MODES[mode_key]
    alts = [m for m in md["models"] if m["duration_min"] >= 480 and m["id"] != model["id"]]
    chips = " ".join(
        f'<button type="button" class="na-chip" data-pick-model="{esc(m["id"])}">{esc(m["name"])} · {m["duration_h"]:.1f}h</button>'
        for m in alts)
    q = md["question"]
    return (
        '<div class="next-actions" id="nextActions">'
        '<p class="na-head">다음 행동</p>'
        f'<p class="na-alt" id="naAlt"><span class="na-label">같은 밤 8시간 버티는 대안:</span> {chips} '
        f'<a class="na-more" href="#rack">물통 {len(md["models"])}개 나란히 비교 ↓</a></p>'
        '<p class="ics-row"><button type="button" class="link-btn" id="icsBtn">물통 참 15분 전 캘린더 알림 내려받기 (.ics)</button>'
        '<span class="muted" id="icsNote">02:26에 울림 · 기기 캘린더에 추가</span></p>'
        '<p class="na-links">'
        f'<a href="/d/{esc(model["id"])}/" id="naSpec">제조사 제원·계산 근거 보기</a>'
        f' · <a href="{esc(q["url"])}" id="naSrc" rel="noopener">GenRank.com 질문 원문</a>'
        f' · <a href="#rack" id="naRack">물통 {len(md["models"])}개 비교표</a>'
        '</p></div>'
    )


def footer_notes():
    return (
        '<p class="live-state" id="liveState">불러오는 중… GenRank.com API v2 /api/snapshot</p>'
        '<p class="small" style="margin-top:14px">AI 답 원문의 모델명·숫자를 그대로 옮기고, 물통·소비전력은 제조사 공표 스펙과 대조했습니다. '
        f'측정 주 {esc(DEH["question"]["week_start"])} · 출처 <a href="https://www.genrank.com/ko-kr">GenRank.com</a>. '
        'AI 추천 횟수는 품질 순위가 아닙니다.</p>'
    )


# ───────────────────────── 페이지 만들기 ─────────────────────────
def build_index():
    deh_default = DEH["models"][0]   # 신일 슬림 13L → 02:41
    hum_default = HUM["models"][0]   # 르젠 퓨어미스트 2세대 → 06:50
    fd = stage_facts(deh_default, "dehumidifier")
    fh = stage_facts(hum_default, "humidifier")
    html = head(
        "물 시계 — AI 추천 제습기 9개 중 7개는 밤 8시간에 물통이 먼저 찹니다",
        f"폰이 제습기 물통이 되는 물 시계. GenRank.com {DEH['question']['week_start']}주 답 6개 중 물통 비움 횟수를 계산한 답은 0개. "
        f"제습기 9개 중 7개는 밤 8시간을 못 버티고 신일 슬림 13L은 23:00에 켜면 02:41에 멈춥니다. 가열식 가습기 9개도 계산합니다.",
        "/", "/og.png",
    )
    html += '<body>\n'
    html += top_bar(
        '<div class="mode-switch" role="group" aria-label="기기 종류">'
        '<button type="button" data-mode="dehumidifier" aria-pressed="true">제습기</button>'
        '<button type="button" data-mode="humidifier" aria-pressed="false">가습기</button>'
        '</div>'
    )
    html += '<main id="main" class="wrap">'
    html += stage_block("dehumidifier", deh_default)

    # 이번 주 발견 — 모드별로 통째로 따로 프리렌더(첫 HTML에 둘 다 들어가고 JS가 하나만 보여 준다)
    html += (
        '<section class="sec" id="finding">'
        '<p class="sec-kicker">Found · 이번 주 발견</p>'
        '<div data-mode-block="dehumidifier">'
        f'<h2 class="sec-title">AI 답 {DEH["stats"]["answers_total"]}개 중 이 계산을 해 준 답은 <span class="num">0개</span></h2>'
        f'<p class="lede">GenRank.com이 {esc(DEH["question"]["week_start"])}주에 측정한 「{esc(DEH["question"]["text"])}」 답 {DEH["stats"]["answers_total"]}개를 원문 그대로 읽고, '
        '거기 나온 모델명·제습량·물통 숫자에 제조사 공표 물통·소비전력을 붙여 “밤 8시간에 물통이 언제 차는지”를 계산했습니다.</p>'
        + facts_html("dehumidifier") +
        f'<p class="src-line">출처: <a href="{esc(DEH["question"]["url"])}">GenRank.com 「{esc(DEH["question"]["text"])}」</a> · '
        f'<a href="{esc(SNAP_DATA["category"]["url"])}">{esc(SNAP_DATA["category"]["name_ko"])}</a> · 측정 주 {esc(DEH["question"]["week_start"])}.</p>'
        '</div>'
        '<div data-mode-block="humidifier" hidden>'
        f'<h2 class="sec-title">가열식 가습기 답 {HUM["stats"]["answers_total"]}개 중 물통·가습량을 함께 숫자로 말한 답은 <span class="num">{HUM["stats"]["answers_calculating_both"]}개</span></h2>'
        f'<p class="lede">GenRank.com이 {esc(HUM["question"]["week_start"])}주에 측정한 「{esc(HUM["question"]["text"])}」 답 {HUM["stats"]["answers_total"]}개에서 '
        '물통(L)과 시간당 가습량(mL/h)이 함께 있는 가열식 가습기 9개를 골라 밤 8시간에 물이 어디까지 남는지 계산했습니다.</p>'
        + facts_html("humidifier") +
        f'<p class="src-line">출처: <a href="{esc(HUM["question"]["url"])}">GenRank.com 「{esc(HUM["question"]["text"])}」</a> · '
        f'<a href="{esc(SNAP_DATA["category"]["url"])}">{esc(SNAP_DATA["category"]["name_ko"])}</a> · 측정 주 {esc(HUM["question"]["week_start"])}.</p>'
        '</div>'
        '</section>'
    )

    # 밤새 비교 rack
    html += (
        '<section class="sec" id="rack">'
        '<p class="sec-kicker">Night test · 밤 8시간 물통 시험</p>'
        '<div data-mode-block="dehumidifier">'
        f'<h2 class="sec-title">제습기 {DEH["stats"]["models_calculated"]}개, 밤 8시간에 물통이 어디까지 차나</h2>'
        '<p class="lede">23:00에 켜서 07:00에 일어날 때까지. 점선(8시간)을 물이 넘는 모델은 밤새 버티고, 못 넘는 모델은 새벽에 스스로 멈춥니다.</p>'
        + rack_html("dehumidifier", deh_default["id"]) +
        compare_html() +
        f'<p class="small">정격 기준 최대치 · 하루 제습량은 제조사 정격(30℃·습도 80% 또는 27℃·60% 조건 표기) 기준입니다. 실제 방에서는 제습량이 줄어 물이 더 오래 갈 수 있습니다.</p>'
        '</div>'
        '<div data-mode-block="humidifier" hidden>'
        f'<h2 class="sec-title">가열식 가습기 {HUM["stats"]["models_calculated"]}개, 밤 8시간에 물이 어디까지 남나</h2>'
        f'<p class="lede">{esc(HUM["question"]["week_start"])}주 측정 · 답 {HUM["stats"]["answers_total"]}개. 이 질문은 이후 측정이 없어(상태 retired) 이 주의 답을 그대로 씁니다.</p>'
        + rack_html("humidifier", hum_default["id"], hidden=False) +
        '<p class="small">정격 최대 가습량 기준. 가열식은 물을 100℃ 가까이 끓여 수증기를 내므로 초음파식보다 물이 빨리 줄고, 물통이 비면 자동으로 멈춥니다.</p>'
        '</div>'
        '</section>'
    )

    # 전기요금 장부
    html += (
        '<section class="sec" id="bill">'
        '<p class="sec-kicker">Bill · 한 달 전기요금</p>'
        '<h2 class="sec-title">밤 8시간 × 30일, 얼마 나오나</h2>'
        '<div class="ledger" id="ledger">'
        f'<h3 id="ledgerTitle">{esc(deh_default["name"])} · {deh_default["watt"]}W</h3>'
        '<div class="ledger-row"><label for="baseUse">집 전체 월 사용량(다른 가전 포함):</label>'
        '<select id="baseUse">'
        '<option value="0" selected>이 기기만 (0 kWh)</option>'
        '<option value="150">150 kWh</option>'
        '<option value="250">250 kWh</option>'
        '<option value="350">350 kWh</option>'
        '<option value="450">450 kWh</option>'
        '</select><span>누진 구간이 올라가면 이 기기 몫이 달라집니다.</span></div>'
        '<table class="ledger-table"><tbody id="ledgerBody">'
        + ledger_rows_html(deh_default, 8, 0) +
        '</tbody></table>'
        f'<p class="small" style="margin-top:8px">요금표: 한전 주택용 전력(저압) 2026 — 200kWh 이하 120.0원·기본 910원 / 201~400kWh 214.6원·1,600원 / 400kWh 초과 307.3원·7,300원, '
        '기후환경요금 9.0원/kWh, 2026년 4분기 연료비조정 +5.0원/kWh, 부가세 10%, 전력산업기반기금 2.7%, 10원 미만 절사. '
        '소비전력은 제조사·다나와 공표값입니다.</p>'
        '</div></section>'
    )

    # 겨울 가습기 안내
    html += (
        '<section class="sec" id="winter">'
        '<p class="sec-kicker">Winter · 겨울 가습기 모드</p>'
        '<h2 class="sec-title">가열식 가습기로 바꾸면 물통이 줄어드는 속도를 봅니다</h2>'
        '<p class="lede">위 오른쪽 <b>가습기</b>를 누르거나 <button type="button" class="link-btn" data-set-mode="humidifier">가습기 모드로 전환</button>하세요. '
        '물통(L) × 1000 ÷ 시간당 가습량(mL/h)으로 같은 방식의 물 시계를 돌립니다.</p>'
        + chip_links("humidifier") +
        f'<p class="src-line">가열식 가습기 질문 「{esc(HUM["question"]["text"])}」은 <a href="{esc(HUM["question"]["url"])}">GenRank.com</a>에서 '
        f'{esc(HUM["question"]["week_start"])}주에 측정된 뒤 새 측정이 없습니다(상태 retired).</p>'
        '</section>'
    )

    # 모델 목록 (검색 노출용)
    html += (
        '<section class="sec" id="models">'
        '<p class="sec-kicker">Models · 모델별 페이지</p>'
        '<h2 class="sec-title">제습기 9개 · 가열식 가습기 9개</h2>'
        + chip_links("dehumidifier") + chip_links("humidifier") +
        '<p class="src-line">모델 이름을 누르면 그 모델의 계산·답 원문·스펙을 따로 볼 수 있습니다.</p>'
        '</section>'
    )

    html += method_section()
    html += '</main>\n'
    html += footer()
    # 앱 부팅용 스냅샷(정적; 첫 HTML에 포함) + app.js
    boot = json.dumps(SNAP_DATA, ensure_ascii=False).replace("</", "<\\/")
    html += '<script id="wc-boot" type="application/json">' + boot + '</script>\n'
    html += '<script src="/app.js" defer></script>\n</body></html>\n'
    with open(os.path.join(PUBLIC, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def page_doc(path, title, desc, og, body, jsonld=None):
    html = head(title, desc, path, og,
                extra=('\n<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False) + '</script>' if jsonld else ""))
    html += '<body>\n' + top_bar()
    html += '<main id="main" class="wrap"><article class="doc">' + body + '</article></main>\n'
    html += footer() + '</body></html>\n'
    full = os.path.join(PUBLIC, path.strip("/"), "index.html") if path != "/" else os.path.join(PUBLIC, "index.html")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(html)


def build_model_pages():
    for mode_key in ("dehumidifier", "humidifier"):
        md = MODES[mode_key]
        label = md["label"]
        for m in md["models"]:
            f = stage_facts(m, mode_key)
            if f["verdict"] == "fail":
                title = f'{m["name"]} {label} — 밤 8시간이면 {f["stop"]}에 멈춤 · 물 시계'
                desc = (f'{m["name"]}({m["model_no"]}) 물통 {fmt_l(m["tank_l"])}'
                        + (f'· 하루 제습량 {m["daily_l"]:g}L' if mode_key == "dehumidifier" else f'· 가습량 {m["rate_ml_h"]}mL/h')
                        + f'. 23:00에 켜면 {hm(m["duration_min"])} 뒤 {f["stop"]}에 멈춥니다(밤 8시간 못 버팀). '
                        f'GenRank.com {md["question"]["week_start"]}주 측정 답 원문과 제조사 스펙 기준.')
            elif f["verdict"] == "exact":
                title = f'{m["name"]} {label} — 밤 8시간이면 {f["wake"]}에 딱 참 · 물 시계'
                desc = (f'{m["name"]}({m["model_no"]}) 물통 {fmt_l(m["tank_l"])}'
                        + (f'· 하루 제습량 {m["daily_l"]:g}L' if mode_key == "dehumidifier" else f'· 가습량 {m["rate_ml_h"]}mL/h')
                        + f'. 23:00에 켜면 {hm(m["duration_min"])} 뒤 {f["stop"]}에 물통이 가득 찹니다(밤 8시간에 딱 참). '
                        f'GenRank.com {md["question"]["week_start"]}주 측정 답 원문과 제조사 스펙 기준.')
            else:
                title = f'{m["name"]} {label} — 밤 8시간이 끝나는 {f["wake"]}에 물통 {round(f["frac"] * 100)}% · 물 시계'
                desc = (f'{m["name"]}({m["model_no"]}) 물통 {fmt_l(m["tank_l"])}'
                        + (f'· 하루 제습량 {m["daily_l"]:g}L' if mode_key == "dehumidifier" else f'· 가습량 {m["rate_ml_h"]}mL/h')
                        + f'. 23:00에 켜면 {hm(m["duration_min"])} 뒤 {f["stop"]}에 가득 차고, 밤 8시간이 끝나는 {f["wake"]}에는 {round(f["frac"] * 100)}% 차 있습니다(밤새 버팀). '
                        f'GenRank.com {md["question"]["week_start"]}주 측정 답 원문과 제조사 스펙 기준.')
            og = f'/og/d-{m["id"]}.png'
            path = m["url"]
            body = (
                f'<p class="crumb"><a href="/">물 시계</a> / {esc(label)} / {esc(m["name"])}</p>'
                f'<h1 class="doc-h1">{esc(m["name"])} · <span class="stop-time">{esc(f["stop"])}</span>에 멈춤</h1>'
                f'<p class="doc-lede">{esc(label)} · {esc(m["model_no"])} — 23:00에 켜면 {esc(hm(m["duration_min"]))} 뒤, 물통 {fmt_l(m["tank_l"])}가 찹니다. '
                f'{"밤 8시간을 못 버팁니다(" + esc(f["badge"]) + ")." if f["verdict"] == "fail" else ("밤 8시간(07:00)에 딱 찹니다." if f["verdict"] == "exact" else "밤 8시간을 버티고도 " + esc(hm(m["duration_min"] - 480)) + " 더 남습니다.")}</p>'
                '<div class="doc-scene">'
                + tank_svg(m, mode_key, f["frac"], stop_tag_text(f), uid="doc") +
                f'<div><div class="big">{esc(f["stop"])}<span style="font-size:20px">에 멈춤</span></div>'
                f'<p class="small" style="margin:4px 0 0">{esc(f["progress"])}</p>'
                f'<p class="small" style="margin:4px 0 0">하루 {num(m["empties_per_day"],1)}번 비움 · 지속 {esc(hm(m["duration_min"]))}'
                + (f' · 밤 8시간에 {m["refills_for_8h"]}번 비움 필요' if mode_key == "dehumidifier" and m["refills_for_8h"] else "") + '</p></div>'
                '</div>'
                '<dl class="kv">'
                + (f'<dt>하루 제습량</dt><dd>{m["daily_l"]:g}L (정격 최대)</dd>' if mode_key == "dehumidifier"
                   else f'<dt>시간당 가습량</dt><dd>{m["rate_ml_h"]}mL/h (정격 최대)</dd>')
                + f'<dt>물통</dt><dd>{fmt_l(m["tank_l"])}' + (f' (만수 자동정지 {fmt_l(m["full_l"])})' if m.get("full_l") else "") + '</dd>'
                + (f'<dt>소비전력</dt><dd>{m["watt"]}W → 밤 8시간 × 30일 = {num(m["kwh_month_8h"],1)} kWh · 월 {won(m["bill_month_8h"])}</dd>' if m.get("watt")
                   else '<dt>소비전력</dt><dd>공개 스펙 없음</dd>')
                + f'<dt>한 밤 지속</dt><dd>{esc(hm(m["duration_min"]))} ({m["duration_h"]:.1f}h) — {esc(f["badge"])}</dd>'
                + f'<dt>하루 비움</dt><dd>{num(m["empties_per_day"],1)}번</dd>'
                + f'<dt>물통·소비전력 출처</dt><dd>{esc(m.get("tank_source") or m.get("source"))}</dd>'
                + '</dl>'
                + f'<blockquote class="quote">“{esc(m["quote"])}”<footer>GenRank.com 「{esc(md["question"]["text"])}」 · {esc(m["ai_answer"])} 답 · {esc(md["question"]["week_start"])}주 측정 · '
                  f'<a href="{esc(md["question"]["url"])}">질문 페이지 ↗</a></footer></blockquote>'
                + (f'<p class="small"><b>메모.</b> {esc(m.get("note"))}</p>' if m.get("note") else "")
                + f'<p class="src-line">GenRank.com 연결: <a href="{esc(md["question"]["url"])}">{esc(md["question"]["url"])}</a> · '
                  f'<a href="{esc(SNAP_DATA["category"]["url"])}">{esc(SNAP_DATA["category"]["url"])}</a> · 측정 주 {esc(md["question"]["week_start"])} · 방법론 v{esc(md["question"]["methodology_version"])}</p>'
                + f'<div class="chips"><a href="/?m={esc(m["id"])}&amp;mode={esc(mode_key)}#stage">이 모델로 물통 채우기 →</a>'
                + f'<a href="/?mode={esc(mode_key)}#rack">9개 물통 높이 비교</a></div>'
                + ('<h2 class="sec-title" style="font-size:21px;margin-top:24px">같은 종류 다른 모델</h2>' + chip_links(mode_key))
            )
            jsonld = {
                "@context": "https://schema.org", "@type": "WebPage", "name": title, "description": desc,
                "url": BASE + path, "inLanguage": "ko-KR",
                "isPartOf": {"@type": "WebSite", "name": "물 시계", "url": BASE + "/"},
                "citation": md["question"]["url"],
            }
            page_doc(path, title, desc, og, body, jsonld)


def build_question_pages():
    qs = SNAP_DATA["questions"]
    for q in qs:
        slug = q["slug"]
        path = f"/q/{slug}/"
        if slug in ("home-air-best-humidity", "home-air-best-humidity-2"):
            mode_key = "dehumidifier" if slug == "home-air-best-humidity" else "humidifier"
            md = MODES[mode_key]
            s = md["stats"]
            label = md["label"]
            title = f'{q["text"]} — GenRank 답 {s["answers_total"]}개로 계산한 물통 지속 시간 · 물 시계'
            desc = (f'GenRank.com {md["question"]["week_start"]}주 측정 「{q["text"]}」 답 {s["answers_total"]}개 원문에서 모델 {s["models_calculated"]}개의 '
                    f'물통 지속 시간을 계산했습니다. 밤 8시간을 못 버티는 모델 {s["fail_8h"]}개. 물통 비움을 계산한 답 {s["answers_stating_empties"]}개.')
            og = f"/og/q-{slug}.png"
            rows = "".join(
                f'<li><a href="{esc(m["url"])}"><b>{esc(m["name"])}</b></a> — 물통 {fmt_l(m["tank_l"])}'
                + (f' · 하루 {m["daily_l"]:g}L' if mode_key == "dehumidifier" else f' · {m["rate_ml_h"]}mL/h')
                + f' · {esc(hm(m["duration_min"]))} ({m["duration_h"]:.1f}h) · 23:00에 켜면 {esc(stage_facts(m, mode_key)["stop"])}에 {"멈춤" if stage_facts(m, mode_key)["verdict"] == "fail" else ("참" if stage_facts(m, mode_key)["verdict"] == "exact" else "물통 " + str(round(100 * 480 / m["duration_min"])) + "%")}</li>'
                for m in md["models"])
            resp = "".join(f'<li>{esc(r["model_name"])} <span class="slug">{esc(r["model_id"])}</span></li>' for r in md["responses"])
            body = (
                f'<p class="crumb"><a href="/">물 시계</a> / 질문 / {esc(slug)}</p>'
                f'<h1 class="doc-h1">「{esc(q["text"])}」</h1>'
                f'<p class="doc-lede">GenRank.com {esc(md["question"]["week_start"])}주 측정 · 답 {s["answers_total"]}개 · 방법론 v{esc(md["question"]["methodology_version"])}'
                + (f' · 상태 {esc(md["question"]["status"])}' if md["question"]["status"] != "active" else "") + '</p>'
                + facts_html(mode_key)
                + f'<p class="src-line">원문: <a href="{esc(md["question"]["url"])}">GenRank.com 「{esc(q["text"])}」 질문 페이지 ↗</a></p>'
                + '<h2 class="sec-title" style="font-size:21px;margin-top:22px">답을 남긴 AI ' + str(s["answers_total"]) + '곳 (측정 주 ' + esc(md["question"]["week_start"]) + ')</h2>'
                + '<ul class="tight">' + resp + '</ul>'
                + '<h2 class="sec-title" style="font-size:21px;margin-top:22px">답에서 계산한 모델 ' + str(s["models_calculated"]) + '개</h2>'
                + '<ul class="tight">' + rows + '</ul>'
                + '<div class="chips"><a href="/?mode=' + esc(mode_key) + '#stage">물통 채우기 →</a>'
                + f'<a href="{esc(md["question"]["url"])}">GenRank.com 질문 페이지 ↗</a>'
                + f'<a href="{esc(SNAP_DATA["category"]["url"])}">카테고리: {esc(SNAP_DATA["category"]["name_ko"])} ↗</a></div>'
                + method_section()
            )
        else:
            title = f'{q["text"]} — 이번 스냅샷에 담긴 계산 없음 · 물 시계'
            desc = f'GenRank.com 질문 「{q["text"]}」. 물 시계는 이번 스냅샷에서 제습기·가열식 가습기 질문 2개만 계산했습니다. 이 질문의 답 원문은 GenRank.com에서 확인하세요.'
            og = "/og.png"
            body = (
                f'<p class="crumb"><a href="/">물 시계</a> / 질문 / {esc(slug)}</p>'
                f'<h1 class="doc-h1">「{esc(q["text"])}」</h1>'
                f'<p class="doc-lede">GenRank.com 질문 · 카테고리 <a href="/c/{esc(SNAP_DATA["category"]["key"])}/">{esc(SNAP_DATA["category"]["name_ko"])}</a></p>'
                '<div class="empty-block"><b>이 질문은 이번 스냅샷에 계산이 없습니다.</b><br>'
                '물 시계는 물통과 하루 제습량·가습량 숫자가 함께 있는 질문 2개(제습기·가열식 가습기)만 계산합니다. '
                '이 질문의 답 원문과 최신 측정 주는 GenRank.com 질문 페이지에서 볼 수 있습니다.</div>'
                f'<div class="chips"><a href="{esc(GR)}/q/{esc(slug)}/">GenRank.com에서 이 질문 보기 ↗</a>'
                f'<a href="{esc(SNAP_DATA["category"]["url"])}">{esc(SNAP_DATA["category"]["name_ko"])} 카테고리 ↗</a>'
                '<a href="/#stage">물 시계 첫 화면 →</a></div>'
            )
        jsonld = {"@context": "https://schema.org", "@type": "WebPage", "name": title, "description": desc,
                  "url": BASE + path, "inLanguage": "ko-KR"}
        page_doc(path, title, desc, og, body, jsonld)
    # 질문 목록 페이지 /q/
    lis = []
    for q in qs:
        has = q["slug"] in ("home-air-best-humidity", "home-air-best-humidity-2")
        lis.append(f'<li><a href="/q/{esc(q["slug"])}/">{esc(q["text"])}</a> '
                   f'<span class="slug">{esc(q["slug"])}</span>'
                   + ('<span class="tag-has">계산 있음</span>' if has else '<span class="small">계산 없음</span>') + '</li>')
    body = ('<p class="crumb"><a href="/">물 시계</a> / 질문</p><h1 class="doc-h1">질문 13개</h1>'
            '<p class="doc-lede">GenRank.com 카테고리 「' + esc(SNAP_DATA["category"]["name_ko"]) + '」의 질문 목록입니다.</p>'
            '<ul class="q-list">' + "".join(lis) + '</ul>'
            f'<div class="chips"><a href="{esc(SNAP_DATA["category"]["url"])}">GenRank.com 카테고리 ↗</a></div>')
    page_doc("/q/", "질문 13개 — " + SNAP_DATA["category"]["name_ko"] + " · 물 시계",
             "GenRank.com " + SNAP_DATA["category"]["name_ko"] + " 카테고리 질문 13개와 물 시계 계산 여부.",
             "/og.png", body)


def build_category_page():
    cat = SNAP_DATA["category"]
    qs = SNAP_DATA["questions"]
    lis = "".join(f'<li><a href="/q/{esc(q["slug"])}/">{esc(q["text"])}</a> <span class="slug">{esc(q["slug"])}</span></li>' for q in qs)
    leaders = ", ".join(f'{esc(l["name"])} ({l["score"]:.1f})' for l in cat.get("leaders", []))
    body = (
        f'<p class="crumb"><a href="/">물 시계</a> / 카테고리 / {esc(cat["key"])}</p>'
        f'<h1 class="doc-h1">{esc(cat["name_ko"])}</h1>'
        f'<p class="doc-lede">GenRank.com 카테고리 <code>{esc(cat["key"])}</code> · 질문 {len(qs)}개 · 브랜드 {cat.get("brands","-")}개. '
        f'지수 상위 브랜드: {leaders}. 지수는 언급량 기준이며 품질 순위가 아닙니다.</p>'
        '<h2 class="sec-title" style="font-size:21px;margin-top:18px">질문 13개</h2>'
        '<ul class="q-list">' + lis + '</ul>'
        f'<div class="chips"><a href="{esc(cat["url"])}">GenRank.com 카테고리 페이지 ↗</a>'
        f'<a href="{esc(DEH["question"]["url"])}">제습기 질문 ↗</a>'
        f'<a href="{esc(HUM["question"]["url"])}">가열식 가습기 질문 ↗</a></div>'
        + method_section()
    )
    page_doc(f"/c/{cat['key']}/", f'{cat["name_ko"]} — 질문 13개와 물통 계산 · 물 시계',
             f'GenRank.com {cat["name_ko"]} 카테고리의 질문 13개, 제습기·가열식 가습기 물통 지속 시간 계산, GenRank.com 링크.',
             "/og.png", body)


def build_week_pages():
    runs = SNAP_DATA["runs"]
    by_week = {}
    for r in runs:
        if r["status"] == "completed":
            cur = by_week.get(r["week_start"])
            if not cur or (r.get("questions_completed") or 0) > (cur.get("questions_completed") or 0):
                by_week[r["week_start"]] = r
    for mode_key, md in (("dehumidifier", DEH), ("humidifier", HUM)):
        week = md["question"]["week_start"]
        s = md["stats"]
        r = by_week.get(week, {})
        title = f'{week}주 측정 스냅샷 — {md["label"]} 답 {s["answers_total"]}개 · 물 시계'
        desc = f'GenRank.com {week}주 측정. 「{md["question"]["text"]}」 답 {s["answers_total"]}개, 계산한 모델 {s["models_calculated"]}개, 밤 8시간 못 버팀 {s["fail_8h"]}개.'
        rows = "".join(
            f'<li><a href="{esc(m["url"])}">{esc(m["name"])}</a> — {fmt_l(m["tank_l"])} · {esc(hm(m["duration_min"]))} · {esc(stage_facts(m, mode_key)["stop"])}에 {"멈춤" if stage_facts(m, mode_key)["verdict"] == "fail" else ("참" if stage_facts(m, mode_key)["verdict"] == "exact" else "물통 " + str(round(100*480/m["duration_min"])) + "%")}</li>'
            for m in md["models"])
        others = "".join(
            f'<li>{esc(w)}주 — 완료 문항 {rw["questions_completed"]:,}개 / {rw["questions_total"]:,}개</li>'
            for w, rw in sorted(by_week.items(), reverse=True))
        body = (
            f'<p class="crumb"><a href="/">물 시계</a> / 측정 주 / {esc(week)}</p>'
            f'<h1 class="doc-h1">{esc(week)}주 측정 스냅샷</h1>'
            f'<p class="doc-lede">{esc(md["label"])} 질문 「{esc(md["question"]["text"])}」 · 답 {s["answers_total"]}개 · 방법론 v{esc(md["question"]["methodology_version"])} · '
            f'상태 {esc(md["question"]["status"])} · GenRank 실행 완료 문항 {r.get("questions_completed","-") if r else "-"}개.</p>'
            + facts_html(mode_key)
            + '<h2 class="sec-title" style="font-size:21px;margin-top:20px">이 주에 계산한 모델</h2><ul class="tight">' + rows + '</ul>'
            + f'<p class="src-line">출처: <a href="{esc(md["question"]["url"])}">GenRank.com 질문 페이지</a> · <a href="{esc(SNAP_DATA["category"]["url"])}">카테고리</a></p>'
            + '<h2 class="sec-title" style="font-size:21px;margin-top:20px">최근 측정 주 (runs)</h2><ul class="tight">' + others + '</ul>'
        )
        page_doc(f"/week/{week}/", title, desc, "/og.png", body)


def build_method_page():
    body = (
        '<p class="crumb"><a href="/">물 시계</a> / 계산식과 출처</p>'
        '<h1 class="doc-h1">계산식과 출처</h1>'
        '<p class="doc-lede">물 시계는 GenRank.com 주간 지수 API v2의 답 원문에서 모델명·숫자를 읽고, 제조사 공표 물통·소비전력과 한전 요금표로 계산합니다.</p>'
        + method_section().replace('<section class="sec" id="method">', '<section id="method">')
        + f'<div class="chips"><a href="/">물 시계 첫 화면 →</a><a href="{esc(SITE["repo"])}">GitHub 저장소 ↗</a></div>'
    )
    page_doc("/method/", "계산식과 출처 — 물 시계",
             "물 시계의 계산식, GenRank.com API v2 경로, 한전 주택용 요금표 2026, 제조사 스펙 대조 메모.",
             "/og.png", body)


def build_robots_sitemap():
    urls = ["/", "/method/", "/q/", f"/c/{SNAP_DATA['category']['key']}/"]
    for w in sorted({DEH["question"]["week_start"], HUM["question"]["week_start"]}):
        urls.append(f"/week/{w}/")
    for mode_key in ("dehumidifier", "humidifier"):
        urls += [m["url"] for m in MODES[mode_key]["models"]]
    urls += [f"/q/{q['slug']}/" for q in SNAP_DATA["questions"]]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"<url><loc>{BASE}{esc(u)}</loc></url>")
    sm.append("</urlset>")
    with open(os.path.join(PUBLIC, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(sm) + "\n")
    with open(os.path.join(PUBLIC, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n")
    with open(os.path.join(PUBLIC, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
                '<rect width="32" height="32" fill="#f3f5f2"/>'
                '<path d="M7 5h18v17a5 5 0 0 1-5 5h-8a5 5 0 0 1-5-5z" fill="#fbfcfa" stroke="#17201d" stroke-width="1.8"/>'
                '<path d="M8 16h16v6a4 4 0 0 1-4 4h-8a4 4 0 0 1-4-4z" fill="#2e6f7e"/>'
                '<path d="M11 9h6M11 12h4" stroke="#9caaa3" stroke-width="1.3"/></svg>')


# ───────────────────────── og:image 1200×630 ─────────────────────────
def wrap_text(draw, text, font, max_w, max_lines=3):
    words = str(text).split(" ")
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= max_w or not cur:
            if draw.textlength(t, font=font) > max_w and not cur:
                for ch in w:
                    if draw.textlength(cur + ch, font=font) <= max_w or not cur:
                        cur += ch
                    else:
                        lines.append(cur); cur = ch
            else:
                cur = t
        else:
            lines.append(cur); cur = w
        if len(lines) >= max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if lines and "".join(lines).replace(" ", "") != str(text).replace(" ", ""):
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_w:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


def make_og(path, kicker, title, sub, foot, water_frac=None):
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=INK)
    f_k = ImageFont.truetype(SANS_B, 24)
    f_f = ImageFont.truetype(SANS_R, 24)
    d.text((64, 54), kicker, font=f_k, fill=WATER_DEEP)
    max_w = W - 128 - (260 if water_frac is not None else 0)
    size = 84
    while True:
        ft = ImageFont.truetype(SERIF, size)
        lines = wrap_text(d, title, ft, max_w, 2)
        if (len(lines) == 1 or size <= 50) and max(d.textlength(l, font=ft) for l in lines) <= max_w:
            break
        size -= 6
    y = 116
    for l in lines:
        d.text((64, y), l, font=ft, fill=INK)
        y += int(size * 1.24)
    y += 12
    d.rectangle([64, y, 64 + 110, y + 7], fill=WATER)
    y += 28
    f_s = ImageFont.truetype(SERIF, 40)
    for l in wrap_text(d, sub, f_s, max_w, 3):
        d.text((64, y), l, font=f_s, fill=(44, 52, 48))
        y += 50
    if water_frac is not None:
        # 오른쪽에 물통 하나 (직접 그린 도형)
        gx, gy, gw, gh = W - 250, 96, 150, 400
        d.rounded_rectangle([gx, gy, gx + gw, gy + gh], radius=22, fill=(251, 252, 250), outline=INK, width=5)
        d.line([gx - 16, gy, gx + gw + 16, gy], fill=INK, width=7)
        wh = int((gh - 30) * max(0.05, min(1.0, water_frac)))
        d.rounded_rectangle([gx + 8, gy + gh - 8 - wh, gx + gw - 8, gy + gh - 8], radius=14, fill=WATER)
        for i, lab in enumerate(["1L", "0.5L"]):
            ty = gy + 60 + i * 110
            d.line([gx + 8, ty, gx + 36, ty], fill=INK, width=3)
            d.text((gx - 44, ty - 14), lab, font=ImageFont.truetype(SANS_R, 20), fill=MUTED)
        if water_frac < 1.0:
            wy = gy + gh - 8 - wh
            d.line([gx - 14, wy, gx + gw + 14, wy], fill=INK, width=3)
    d.line([64, H - 92, W - 64, H - 92], fill=RULE, width=2)
    d.text((64, H - 72), foot, font=f_f, fill=MUTED)
    right = "water-clock.pages.dev"
    d.text((W - 64 - d.textlength(right, font=f_f), H - 72), right, font=f_f, fill=INK)
    img.save(path, "PNG", optimize=True)


def build_og():
    os.makedirs(os.path.join(PUBLIC, "og"), exist_ok=True)
    d0 = DEH["models"][0]
    f0 = stage_facts(d0, "dehumidifier")
    make_og(os.path.join(PUBLIC, "og.png"), f"GENRANK.COM {DEH['question']['week_start']}주 측정 · 『{DEH['question']['text']}』 답 {DEH['stats']['answers_total']}개",
            f"{d0['name']} · {f0['stop']}에 멈춤",
            f"AI 추천 답 6개 중 물통 비움을 계산한 답 0개 — 제습기 9개 중 {DEH['stats']['fail_8h']}개가 밤 8시간을 못 버팀",
            "출처: GenRank.com · 물 시계", water_frac=f0["frac"])
    for mode_key in ("dehumidifier", "humidifier"):
        md = MODES[mode_key]
        for m in md["models"]:
            f = stage_facts(m, mode_key)
            sub = (f"물통 {fmt_l(m['tank_l'])} · 하루 {m['daily_l']:g}L · {hm(m['duration_min'])} · 하루 {num(m['empties_per_day'],1)}번 비움"
                   if mode_key == "dehumidifier" else
                   f"물통 {fmt_l(m['tank_l'])} · {m['rate_ml_h']}mL/h · {hm(m['duration_min'])} · 밤 8시간 {'버팀' if f['verdict']=='pass' else ('딱 참' if f['verdict']=='exact' else '못 버팀')}")
            make_og(os.path.join(PUBLIC, "og", f"d-{m['id']}.png"),
                    f"물 시계 · {md['label']} · GenRank.com {md['question']['week_start']}주",
                    f"{m['name']} · {f['stop']}에 멈춤", sub, "출처: GenRank.com · 물 시계", water_frac=f["frac"])
    for mode_key in ("dehumidifier", "humidifier"):
        md = MODES[mode_key]
        s = md["stats"]
        q = md["question"]
        make_og(os.path.join(PUBLIC, "og", f"q-{q['slug']}.png"),
                f"GenRank.com 질문 · {q['week_start']}주 측정 · 답 {s['answers_total']}개",
                q["text"],
                f"모델 {s['models_calculated']}개 계산 · 밤 8시간 못 버팀 {s['fail_8h']}개 · 물통 비움 계산한 답 {s['answers_stating_empties']}개",
                "출처: GenRank.com · 물 시계", water_frac=0.45)


def main():
    build_index()
    build_model_pages()
    build_question_pages()
    build_category_page()
    build_week_pages()
    build_method_page()
    build_robots_sitemap()
    build_og()
    print("built public/: index + %d model + %d question + category + week + method + og" % (
        len(DEH["models"]) + len(HUM["models"]), len(SNAP_DATA["questions"])))


if __name__ == "__main__":
    main()
