#!/usr/bin/env python3
"""휴대폰 화면 QA — 9개 폭(320~1440px)에서 실제 페이지를 Playwright Chromium으로 재고 검증한다.

재는 것
  · 가로 넘침: document.documentElement.scrollWidth <= innerWidth (0px)
  · 콘솔 오류(pageerror·console.error) 0
  · 글자 대비(WCAG): 주요 글자/버튼의 대비가 4.5:1 이상 (4.5 미만 목록 출력)
  · 조작 칸 터치 높이: 주요 버튼·셀렉트·링크 36px 이상
  · 375×812 첫 화면: [밤 8시간 켜기] 버튼과 .ics 줄까지 한 화면에 들어오는지
  · 자체 호스팅 명조(WC Serif KR) 로딩 여부

사용:
  python3 scripts/qa_phone.py                 # public/ 을 로컬 서버로 열어 잰다
  python3 scripts/qa_phone.py --live          # https://water-clock.pages.dev 배포본으로 잰다
  python3 scripts/qa_phone.py --json qa.json

Playwright Chromium이 필요한 라이브러리 경로가 기본과 다르면:
  LD_LIBRARY_PATH=/workspace/.chromelibs/root/usr/lib/x86_64-linux-gnu:/workspace/.chlibs/lib python3 scripts/qa_phone.py
"""
import argparse
import functools
import http.server
import json
import os
import socketserver
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")
WIDTHS = [320, 360, 375, 390, 414, 768, 1024, 1280, 1440]
PAGES = ["/", "/d/shinil-slim-13l/", "/q/home-air-best-humidity/", "/q/home-air-best-humidity-2/", "/c/products-home-air/"]
CONTROL_SEL = ["#modelSel", "#bedtime", ".night-chips button", "#runBtn", "#icsBtn", ".rack-row", ".chips a", "#baseUse", ".link-btn"]
SAMPLES = [".hook", ".model-name", ".stop-time", ".stop-suffix", ".sub-line", ".sub-line .muted", ".progress-line",
           ".badge", ".btn-primary", ".ics-row .muted", ".sec-kicker", ".lede", ".facts li", ".small", ".rack-dur", ".rack-name",
           ".rack-dur .stop", ".src-line", ".mode-switch button[aria-pressed='true']", ".mode-switch button[aria-pressed='false']",
           ".night-chips button[aria-pressed='true']", ".night-chips button[aria-pressed='false']", ".foot", ".doc-lede", ".crumb"]

MEASURE_JS = r"""
(arg) => {
  const sel = arg.sel, samples = arg.samples;
  function lum(rgb) {
    const m = rgb.match(/[\d.]+/g).map(Number).slice(0, 3).map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2];
  }
  function ratio(a, b) { const la = lum(a), lb = lum(b); const hi = Math.max(la, lb), lo = Math.min(la, lb); return Math.round((hi + 0.05) / (lo + 0.05) * 100) / 100; }
  function bgOf(e) { let n = e; while (n && n.nodeType === 1) { const c = getComputedStyle(n).backgroundColor; const m = c.match(/rgba?\(([^)]+)\)/); if (m) { const parts = m[1].split(',').map(Number); const a = parts.length < 4 ? 1 : parts[3]; if (a >= 0.95) return c; } n = n.parentElement; } return 'rgb(255,255,255)'; }
  const ctrl = [];
  sel.forEach(s => document.querySelectorAll(s).forEach(e => {
    const r = e.getBoundingClientRect(); if (!r.width || !r.height) return;
    const st = getComputedStyle(e); if (st.display === 'none' || st.visibility === 'hidden') return;
    if (e.closest('[hidden]')) return;
    ctrl.push({ sel: s, h: Math.round(r.height * 10) / 10 });
  }));
  const minH = ctrl.length ? Math.min(...ctrl.map(c => c.h)) : null;
  const under36 = ctrl.filter(c => c.h < 35.5).slice(0, 5);
  const contrast = {};
  samples.forEach(s => {
    document.querySelectorAll(s).forEach(e => {
      const r = e.getBoundingClientRect(); if (!r.width || !r.height) return;
      const st = getComputedStyle(e); if (st.visibility === 'hidden' || e.closest('[hidden]')) return;
      if (!e.textContent.trim()) return;
      if (contrast[s]) return;
      contrast[s] = { ratio: ratio(st.color, bgOf(e)), color: st.color, bg: bgOf(e), size: st.fontSize };
    });
  });
  const fold = {};
  const stage = document.querySelector('#stage');
  if (stage) {
    const r = stage.getBoundingClientRect();
    fold.scene = Math.round(r.top + window.scrollY);
    const btn = document.querySelector('#runBtn'); const ics = document.querySelector('.ics-row');
    const h1 = document.querySelector('.hook');
    fold.btnBottom = btn ? Math.round(btn.getBoundingClientRect().bottom + window.scrollY) : null;
    fold.icsBottom = ics ? Math.round(ics.getBoundingClientRect().bottom + window.scrollY) : null;
    fold.hookTop = h1 ? Math.round(h1.getBoundingClientRect().top + window.scrollY) : null;
  }
  return {
    scrollW: document.documentElement.scrollWidth, innerW: innerWidth, innerH: innerHeight,
    controls: ctrl.length, minControlH: minH, under36: under36,
    contrast, fontSerif: document.fonts.check('700 20px "WC Serif KR"'),
    h1: (document.querySelector('h1, .stop-time') || {}).innerText || '', fold,
    docH: document.documentElement.scrollHeight,
  };
}
"""


def serve(public_dir):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()
    handler = functools.partial(Quiet, directory=public_dir)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="https://water-clock.pages.dev 배포본으로 잰다")
    ap.add_argument("--json", default="")
    ap.add_argument("--pages", default="", help="쉼표 구분 경로로 바꿔 잰다")
    args = ap.parse_args()
    httpd = None
    if args.live:
        base = "https://water-clock.pages.dev"
    else:
        httpd, base = serve(PUBLIC)
    pages = [p for p in args.pages.split(",") if p] or PAGES

    out = {"base": base, "widths": WIDTHS, "pages": {}}
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for path in pages:
                rows = []
                for w in WIDTHS:
                    mobile = w <= 480
                    ctx = b.new_context(viewport={"width": w, "height": 812 if mobile else 720}, device_scale_factor=1,
                                        is_mobile=mobile, has_touch=mobile, locale="ko-KR")
                    pg = ctx.new_page()
                    errs = []
                    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)[:160]))
                    pg.on("console", lambda m: errs.append("console: " + m.text[:160]) if m.type == "error" else None)
                    pg.goto(base + path, wait_until="networkidle", timeout=45000)
                    pg.wait_for_timeout(500)
                    m = pg.evaluate(MEASURE_JS, {"sel": CONTROL_SEL, "samples": SAMPLES})
                    m["width"] = w
                    m["errors"] = errs[:3]
                    rows.append(m)
                    ctx.close()
                out["pages"][path] = rows
            b.close()
    finally:
        if httpd:
            httpd.shutdown()

    for path, rows in out["pages"].items():
        print("==", path)
        for r in rows:
            cmin = min([v["ratio"] for v in r["contrast"].values()] or [0])
            print("  %4dpx  scrollW=%-4s innerW=%-4s  minCtrlH=%-5s under36=%-2d  minContrast=%-5s  font=%-5s errors=%d" %
                  (r["width"], r["scrollW"], r["innerW"], r["minControlH"], len(r["under36"]), cmin, r["fontSerif"], len(r["errors"])))
            if path == "/" and r["width"] == 375:
                f = r["fold"]
                print("       375×812 첫 화면: hookTop=%s  [밤 8시간 켜기] bottom=%s  .ics bottom=%s  (viewport 812) pageH=%s" %
                      (f.get("hookTop"), f.get("btnBottom"), f.get("icsBottom"), r["docH"]))
    over = [(p, r["width"], r["scrollW"], r["innerW"]) for p, rows in out["pages"].items() for r in rows if r["scrollW"] > r["innerW"]]
    lowc = [(p, r["width"], k, v["ratio"]) for p, rows in out["pages"].items() for r in rows for k, v in r["contrast"].items() if v["ratio"] < 4.5]
    errs = [(p, r["width"], r["errors"]) for p, rows in out["pages"].items() for r in rows if r["errors"]]
    under = [(p, r["width"], r["under36"]) for p, rows in out["pages"].items() for r in rows if r["under36"]]
    fold = [r["fold"] for r in out["pages"].get("/", []) if r["width"] == 375]
    print("OVERFLOW:", over or "0")
    print("CONTRAST<4.5:", lowc[:10] or "0")
    print("CONSOLE ERRORS:", errs[:5] or "0")
    print("UNDER36:", under[:5] or "0")
    print("FOLD375:", fold[0] if fold else "-")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print("wrote", args.json)


if __name__ == "__main__":
    main()
