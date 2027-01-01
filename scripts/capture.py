#!/usr/bin/env python3
"""README·보고용 실측 캡처 — Playwright Chromium으로 실제 화면을 찍는다.

  python3 scripts/capture.py              # public/ 로컬 서버
  python3 scripts/capture.py --live       # https://water-clock.pages.dev 배포본

찍는 파일:
  docs/mobile-first.png     375×812 첫 화면 (신일 슬림 13L · 02:41)
  docs/desktop.png          1280×720 첫 화면
  docs/mobile-humid.png     375×812 가습기 모드 첫 화면
  docs/mobile-rack.png      375×812 물통 9개 비교(#rack)
  docs/mobile-bill.png      375×812 전기요금 장부(#bill)
  docs/mobile-model.png     375×812 모델 페이지(/d/shinil-slim-13l/)
  docs/stability-slow.png   375×812 느린 응답 배너 (1.2초 → 6초 문구, ?state=slow)
  docs/stability-error.png  375×812 오류 배너 + 다시 시도 (?state=error)
  docs/stability-empty.png  375×812 빈 결과 배너 (?state=empty)
  downloads/water-clock-mobile.png · downloads/water-clock-desktop.png (같은 그림 복사)
"""
import argparse
import functools
import http.server
import os
import shutil
import socketserver
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")
DOCS = os.path.join(ROOT, "docs")
DOWNLOADS = os.path.join(os.path.dirname(os.path.dirname(ROOT)), "downloads")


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
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    os.makedirs(DOCS, exist_ok=True)
    os.makedirs(DOWNLOADS, exist_ok=True)
    httpd = None
    if args.live:
        base = "https://water-clock.pages.dev"
    else:
        httpd, base = serve(PUBLIC)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            # 모바일 375×812
            ctx = b.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=1,
                                is_mobile=True, has_touch=True, locale="ko-KR")
            pg = ctx.new_page()
            pg.goto(base + "/", wait_until="networkidle")
            pg.wait_for_timeout(700)
            pg.screenshot(path=os.path.join(DOCS, "mobile-first.png"))
            pg.locator("#rack").scroll_into_view_if_needed()
            pg.wait_for_timeout(300)
            pg.locator("#rack [data-mode-block='dehumidifier']").screenshot(path=os.path.join(DOCS, "mobile-rack.png"))
            pg.locator("#bill").screenshot(path=os.path.join(DOCS, "mobile-bill.png"))
            pg.locator(".stage").scroll_into_view_if_needed()
            pg.click(".mode-switch button[data-mode='humidifier']")
            pg.wait_for_timeout(3000)
            pg.evaluate("window.scrollTo(0,0)")
            pg.wait_for_timeout(300)
            pg.screenshot(path=os.path.join(DOCS, "mobile-humid.png"))
            ctx.close()

            # 모델 페이지
            ctx = b.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=1,
                                is_mobile=True, has_touch=True, locale="ko-KR")
            pg = ctx.new_page()
            pg.goto(base + "/d/shinil-slim-13l/", wait_until="networkidle")
            pg.wait_for_timeout(500)
            pg.screenshot(path=os.path.join(DOCS, "mobile-model.png"))
            ctx.close()

            # 안정성 3장 — 느림(6초 문구가 뜬 때) · 오류 · 빈 결과
            ctx = b.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=1,
                                is_mobile=True, has_touch=True, locale="ko-KR")
            pg = ctx.new_page()
            pg.goto(base + "/?state=slow", wait_until="domcontentloaded")
            pg.wait_for_timeout(6500)
            pg.locator("#note").scroll_into_view_if_needed()
            pg.wait_for_timeout(200)
            pg.screenshot(path=os.path.join(DOCS, "stability-slow.png"))
            pg.goto(base + "/?state=error", wait_until="networkidle")
            pg.wait_for_timeout(700)
            pg.locator("#note").scroll_into_view_if_needed()
            pg.wait_for_timeout(200)
            pg.screenshot(path=os.path.join(DOCS, "stability-error.png"))
            pg.goto(base + "/?state=empty", wait_until="networkidle")
            pg.wait_for_timeout(700)
            pg.locator("#note").scroll_into_view_if_needed()
            pg.wait_for_timeout(200)
            pg.screenshot(path=os.path.join(DOCS, "stability-empty.png"))
            ctx.close()

            # 데스크톱 1280×720
            ctx = b.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1, locale="ko-KR")
            pg = ctx.new_page()
            pg.goto(base + "/", wait_until="networkidle")
            pg.wait_for_timeout(700)
            pg.screenshot(path=os.path.join(DOCS, "desktop.png"))
            pg.locator("#rack").scroll_into_view_if_needed()
            pg.wait_for_timeout(300)
            pg.locator("#rack").screenshot(path=os.path.join(DOCS, "desktop-rack.png"))
            ctx.close()
            b.close()
    finally:
        if httpd:
            httpd.shutdown()
    shutil.copyfile(os.path.join(DOCS, "mobile-first.png"), os.path.join(DOWNLOADS, "water-clock-mobile.png"))
    shutil.copyfile(os.path.join(DOCS, "desktop.png"), os.path.join(DOWNLOADS, "water-clock-desktop.png"))
    for n in ["mobile-first.png", "desktop.png", "mobile-humid.png", "mobile-rack.png", "mobile-bill.png",
              "mobile-model.png", "stability-slow.png", "stability-error.png", "stability-empty.png"]:
        fp = os.path.join(DOCS, n)
        print("wrote", os.path.relpath(fp, os.path.dirname(ROOT)), os.path.getsize(fp), "B")


if __name__ == "__main__":
    main()
