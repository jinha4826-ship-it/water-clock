# 물 시계 — AI가 추천한 제습기 9개 중 7개는 밤 8시간에 물통이 먼저 찹니다

**폰이 제습기 물통이 됩니다.** 겨울 밤 빨래를 방에 널고 AI가 추천한 제습기를 23:00에 켜 두려는 사람이 잠들기 전에 여는 화면입니다. 물이 차오르고, 물통이 차서 기기가 스스로 멈추는 시각이 물통 옆에 찍힙니다 — **`신일 슬림 13L · 02:41에 멈춤`**. 버튼 하나 `[밤 8시간 켜기]`를 누르면 물이 23:00부터 차오릅니다.

- **라이브** <https://water-clock.pages.dev> (Cloudflare Pages `water-clock`, 배포 `f6cc9d1d`, 66파일) · **저장소** <https://github.com/jinha4826-ship-it/water-clock> (MIT) · **측정 주** 제습기 `2026-12-27` · 가열식 가습기 `2026-10-25`
- **발견**: GenRank.com 「제습기 어디 브랜드가 좋아?」 **답 6개 중 물통 비움 횟수(하루 제습량 ÷ 물통)나 밤새 버팀을 계산한 답 0개**. 물통과 하루 제습량을 둘 다 숫자로 말한 답은 2개(Google AI Overviews, Naver AI Tab)에서 모델 9개가 나왔고 **밤 8시간(23:00→07:00)을 못 버티는 모델 7개**, 딱 8.0시간에 참 1개(삼성 인버터 18L), 넘겨 버티는 모델 1개(쿠첸 퓨어슬립 20L, 10시간 48분). 답 6개 모두 에너지 효율을 말했지만 원 단위 월 전기요금을 말한 답은 0개.
- **AI 답과 제조사 공표 대조**: 위닉스 12L(DXTH120-NEK)은 AI 답(네이버 AI탭)이 물통 4L라고 했지만 제조사 사용설명서는 전체 3.0L·만수 2.2L입니다(6.0시간에 참). AI 답 숫자 그대로면 못 버팀 6개, 제조사 공표 물통으로 바로잡으면 7개. 나머지 8개 모델은 AI 답과 제조사 공표 물통이 같습니다.
- **계산식**: 지속(분) `⌊24×60×물통(L) ÷ 하루 제습량(L)⌋` · 멈추는 시각 `취침+지속` · 하루 비움 `제습량÷물통` · 월 전기요금 `W×밤(h)×30÷1000 kWh → 한전 주택용(저압) 2026 누진표(120/214.6/307.3원, 기본 910/1,600/7,300원, 기후 9원, 연료비 +5원, 부가세 10%, 기금 2.7%, 10원 절사)` · 겨울 가열식 가습기 모드 `물통×1000 ÷ 가습량(mL/h)`.
- **기능**: 모델 9개(제습기)·9개(가열식 가습기) 선택/줄눈 비교 · 취침 시각·밤 길이 6/8/10시간 저장(localStorage) · 물통 채우기 애니메이션 · **물통 참 15분 전 `.ics` 캘린더 알림 다운로드** · 겨울 가습기 모드 전환 · 기존 집 사용량별 누진 전기요금 장부 · 모델 18쪽·질문 13쪽·카테고리·주차 페이지 프리렌더.
- **데이터**: GenRank.com 한국어 주간 지수 API v2(<https://www.genrank.com/api/v2/docs.md>) 답 원문 + 제조사·다나와 공표 물통/소비전력 + 한전 2026 주택용 요금표. 키(`GENRANK_API_KEY`)는 저장소·화면에 없고 GitHub Actions 시크릿으로 빌드 타임에만 씁니다.

## 로컬 실행 방법 — 설치 없는 정적 사이트 + Python 3.12 (2027-01-01 확인)

```bash
git clone https://github.com/jinha4826-ship-it/water-clock.git && cd water-clock
python3 -m http.server 8787 --directory public            # ① 첫 화면 → http://localhost:8787 (프리렌더 + 스냅샷)
python3 scripts/snapshot.py                               # ② data/raw → public/data/water-clock.json (--fetch 는 API 호출)
python3 scripts/build.py                                  # ③ 페이지 37쪽 + og 21장 + sitemap 재생성 (Pillow)
python3 scripts/qa_phone.py [--live]                      # ④ 9개 폭 × 5쪽 QA (Playwright Chromium)
CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=... python3 scripts/deploy_pages.py   # ⑤ Pages 배포
```
(Playwright 라이브러리 경로가 기본과 다르면 `LD_LIBRARY_PATH=/workspace/.chromelibs/root/usr/lib/x86_64-linux-gnu:/workspace/.chlibs/lib python3 scripts/qa_phone.py`.)
**실측(2027-01-01)**: `GET https://water-clock.pages.dev/` **200 · 54,881B** · `/data/water-clock.json` 200 · py 3.12 + Pillow(og) + Playwright(QA·캡처). `python3 scripts/snapshot.py` 수치 100% 재현(답 6개 → 모델 9개 → 7/1/1).

## 호출하는 GenRank.com API 경로 — 전부 6개 (API v2, `GET`)

`scripts/snapshot.py --fetch` 가 `https://www.genrank.com/api/v2` 에 `Authorization: Bearer $GENRANK_API_KEY` 로 부릅니다. 브라우저(app.js)는 정적 스냅샷 `/data/water-clock.json` 만 읽습니다.

| # | `GET https://www.genrank.com/api/v2` + 경로 | 응답 → 화면 | API 문서 |
|---|---|---|---|
| 1 | `/questions/home-air-best-humidity/results?language=ko` | 답 6개·모델 9개 → 제습기 표·`/q/home-air-best-humidity/` | Questions |
| 2 | `/questions/home-air-best-humidity-2/results?language=ko` | 답 8개·모델 9개(2026-10-25주) → 가습기 모드 | Questions |
| 3 | `/categories/products-home-air/questions?language=ko&limit=100` | 질문 13개 → `/q/{slug}/` 13쪽 | Categories |
| 4 | `/categories/products-home-air?language=ko` | 카테고리 이름·상위 브랜드 → `/c/products-home-air/` | Categories |
| 5 | `/runs?language=ko&weeks=6` | 측정 주·완료 문항(2,939) → `/week/{week}/` | Runs |
| 6 | `/models?language=ko` | 모델 6곳 목록 → 답별 AI 이름 표시 | Models |

**갱신**: `.github/workflows/snapshot.yml` `cron: "10 0 * * 1"`(월 09:10 KST) → `snapshot.py --fetch` → `build.py` → 스냅샷·페이지 커밋. 키는 `secrets.GENRANK_API_KEY` 참조(저장소에 값 없음; Actions 시크릿 등록은 저장소 관리자 권한 필요).

## 안정성 — 느림 1.2초/6초 · 오류 `다시 시도` · 빈 결과 (실제 코드 원문 + 실측 캡처 3장)

`public/app.js:407–466` 원문 발췌 — 느림 배너(1.2초/6초) · `state=error` → 오류 배너 + `다시 시도` · `state=empty`/빈 배열 → 빈 결과 배너:

```js
var slowT = setTimeout(function () { if (token !== state.fetchToken) return; setNote("불러오는 중… 첫 화면에 포함된 이번 주 스냅샷을 먼저 보여 드립니다."); }, 1200);
var verySlowT = setTimeout(function () { if (token !== state.fetchToken) return; setNote("응답이 느립니다 — 첫 화면에 포함된 이번 주 스냅샷으로 계속 표시합니다 (측정 주 " + (modeData() && modeData().question ? modeData().question.week_start : "—") + ").", { retry: true }); }, 6000);
var ok = j && j.modes && j.modes.dehumidifier && j.modes.dehumidifier.models && j.modes.dehumidifier.models.length;
if (!ok) { state.empty = true; setNote("이번 주 스냅샷에 계산할 모델이 아직 없습니다(빈 결과). 첫 화면의 지난 스냅샷 기준(신일 슬림 13L · 02:41)을 그대로 보여 드립니다. …", { retry: true }); render(); return; }
}).catch(function (err) { … setNote("실시간 스냅샷 최신화에 응답이 없어 첫 화면에 포함된 정적 스냅샷으로 표시합니다 (수집 " + stamp + " · " + msg + ").", { error: true, retry: true }); });
// setNote() = n.innerHTML = "<span>" + esc(msg) + "</span>" + (opts.retry ? ' <button type="button" data-act="retry">다시 시도</button>' : "");
```

캡처 3장(2027-01-01 배포본 실측, `?state=slow` 1.2초→6초 · `?state=error` · `?state=empty`): [느린 응답](docs/stability-slow.png) · [API 오류 + 다시 시도](docs/stability-error.png) · [빈 결과](docs/stability-empty.png) — `data-act="retry"` → 상태 파라미터를 지우고 `loadData()` 재시도, 성공 시 배너 해제.

| 모바일 375×812 첫 화면 (`docs/mobile-first.png`) | PC 1280×720 첫 화면 (`docs/desktop.png`) |
|---|---|
| ![모바일 375×812 첫 화면](docs/mobile-first.png) | ![PC 1280×720 첫 화면](docs/desktop.png) |

**첫 화면 한 화면 수용(375×812 실측)**: 머리글 57px · 안내 훅 top 65px · 모델 셀렉트 · `[밤 8시간 켜기]` bottom **584px** · `.ics` 줄 bottom **654px** — 모두 뷰포트 812px 안. 물통(128×262 SVG) + 모델명 + `02:41에 멈춤` + 버튼 하나가 첫 화면에 들어옵니다.

## 디자인과 만듦새 — 종이·먹·물색 3색 · 자체 호스팅 명조 · 물통 하나 · 9개 폭 QA 실측

색은 3색 + 회색 1개: 종이 `#f3f5f2` · 먹 `#17201d` · 안내 회색 `#56645e` · 규칙선 `#c7d0ca` · 물색 `#2e6f7e`(진한 물 `#1f5360`) — CSS 토큰 `public/styles.css:7–20`. **그라데이션 0 · `box-shadow` 0 · 이모지 0 · 색 띠 카드 0 · 카드 격자 0**, 모서리 2px·1px 규칙선. 제목·숫자는 **Noto Serif CJK KR 한국어 서브셋(2.4MB, SIL OFL 1.1)을 `WC Serif KR`로 자체 호스팅**(`public/fonts/serif-ko.woff`, `styles.css:1–5`), 본문은 시스템 고딕 15.5px·1.6. 물통은 직접 그린 인라인 SVG(눈금 0.5L 간격·점선 멈춤 표시·물방울 1개), 비교는 표가 아닌 **가로 물통 9개의 높이 그림**(`docs/mobile-rack.png`), 전기요금은 장부 표(`docs/mobile-bill.png`), 겨울 모드는 `docs/mobile-humid.png`. 글꼴·숫자·여백 computed style: `.stop-time` = `WC Serif KR` 700, 375px에서 54.4px(42px~62px clamp), `.model-name` 18px, `.hook` 12.5px/18.1px line-height, 본문 15.5px/24.8px.

**9개 폭 실측 QA** — `scripts/qa_phone.py --live`(2027-01-01, 배포 `f6cc9d1d`, Playwright Chromium) 결과 5쪽 × 9폭 = **45회 로드**, `docs/qa-live.json`:

| 잰 항목 | 실측 결과 (9개 폭: 320·360·375·390·414·768·1024·1280·1440px × 5쪽) |
|---|---|
| 가로 넘침 | `scrollWidth == innerWidth` **45/45** · 320px까지 넘침 **0** (`.method-table` 줄바꿈·긴 링크 `overflow-wrap:anywhere`) |
| 콘솔 오류 | **0** (pageerror·console.error, 45회 로드) |
| 글자 대비 (WCAG) | 최소 **5.67:1** (안내 회색 `#56645e` on 종이 `#f3f5f2`: `.hook`·`.small`·`.src-line`) · 본문 잉크 15.19:1 · 물색 안내 `#1f5360` 7.77:1 · 4.5:1 미만 **0** |
| 조작 칸 터치 높이 | 최소 **36px** (`.night-chips button`·`#icsBtn`·`.rack-row`·`.chips a`·`#baseUse`) · 36px 미만 **0** |
| 글꼴 | `document.fonts.check('700 20px "WC Serif KR"') = true` |

## 주간 스냅샷 — 계산 원문과 워크플로 (키는 시크릿만)

`scripts/snapshot.py` 원문 발췌 — 답 원문 인용은 부분문자열로 대조해 없으면 빌드를 멈추고, 지속 시간·비움·전기요금을 계산합니다:

```python
if sp["quote"] not in all_text: sys.exit("quote not found in %s answers: %r" % (kind, sp["quote"]))
dur_min = int(24 * 60 * m["tank_l"] / m["daily_l"] + 1e-9)        # 제습기 지속(분)
m["ai_duration_min"] = int(24 * 60 * m["ai_tank_l"] / m["daily_l"] + 1e-9)
m["empties_per_day"] = round(m["daily_l"] / m["tank_l"], 1)
stats["fail_8h"] = sum(1 for m in out_models if m["duration_min"] < 480)
```

`.github/workflows/snapshot.yml` 원문 발췌(전문 37줄은 저장소 파일) — 매주 월요일 09:10 KST:

```yaml
on: { schedule: [{ cron: "10 0 * * 1" }], workflow_dispatch: null }   # 월 09:10 KST
permissions: { contents: write }
# steps: checkout@v4 → setup-python 3.12 → pillow + fonts-noto-cjk·fonts-nanum
      - name: Fetch weekly snapshot from GenRank API v2
        env: { GENRANK_API_KEY: "${{ secrets.GENRANK_API_KEY }}" }
        run: python3 scripts/snapshot.py --fetch
      - name: Rebuild static pages and og images
        run: python3 scripts/build.py
# → git add data/raw public/data public/index.html public/d public/q public/c public/week public/method public/og public/og.png public/sitemap.xml → commit → push
```

---

## 실측 표 — 제습기 9개 (2026-12-27주 답 6개, 23:00에 켜면)

| 모델 | 하루 제습량 | 물통(공표) | 지속 | 멈추는 시각 | 하루 비움 | 소비전력 → 월(밤 8h×30일) | GenRank 답 원문 |
|---|---:|---:|---:|---|---:|---|---|
| 신일 슬림 13L (SDH-S167IM(N)) | 13L | 2.0L | 3시간 41분 (3.7h) | **02:41** | 6.5번 | 227W → 9,250원 | 네이버 AI탭 |
| 캐리어 20L (CDHB-200AXLWLXH) | 20L | 4.0L | 4시간 48분 (4.8h) | 03:48 | 5.0번 | 300W → 11,890원 | 네이버 AI탭 |
| LG 휘센 23L (DQ235MWGA) | 23L | 5.0L (만수 4.1L) | 5시간 13분 (5.2h) | 04:13 | 4.6번 | 365W → 14,250원 | 네이버 AI탭 |
| 캐리어 16L (YCDHM-C016LROW) | 16L | 4.0L | 6시간 00분 (6.0h) | 05:00 | 4.0번 | 320W → 12,620원 | 네이버 AI탭 |
| LG 휘센 20L (DQ205PBBC·DQ205PSVA) | 20L | 5.0L (만수 4.2L) | 6시간 00분 (6.0h) | 05:00 | 4.0번 | 320W → 12,620원 | 네이버 AI탭 |
| 위닉스 12L (DXTH120-NEK) | 12L | 3.0L (만수 2.2L) | 6시간 00분 (6.0h) | 05:00 | 4.0번 | 315W → 12,440원 | 네이버 AI탭(AI 답은 4L) |
| 위닉스 뽀송 인버터 24L (DXWH248-PEK) | 24L | 6.3L (만수 5.5L) | 6시간 18분 (6.3h) | 05:18 | 3.8번 | 380W → 14,790원 | 네이버 AI탭 |
| 삼성 인버터 18L (AY18CG7500GGD) | 18L | 6.0L (만수 5.0L) | 8시간 00분 (8.0h) | 07:00 | 3.0번 | 280W → 11,170원 | 구글 AI 개요 |
| 쿠첸 퓨어슬립 20L (CDH-BF200W) | 20L | 9.0L | 10시간 48분 (10.8h) | 09:48 | 2.2번 | 300W → 11,890원 | 네이버 AI탭 |

- 이름만 있고 물통 숫자가 없어 계산에서 빠진 모델: LG 휘센 오브제컬렉션 21L(DQ214MWGA), 위닉스 17L(DN3E170-LWK) — 구글 AI 개요 답.
- **가열식 가습기 9개(2026-10-25주, 답 8개)**: 르젠 퓨어미스트 2세대 4L·510mL/h → 7시간 50분(06:50, 못 버팀) · 조지루시 EE-DCH35K 3.1L·370 → 8시간 22분(버팀) · 주코 포그니 4.3L·800 → 5시간 22분 · 웰포트 STi500 5.1L·600 → 8시간 30분(버팀) · 르젠 퓨어드롭 2L 2L·400 → 5시간 00분 · 디디오랩 워터팟 3.3L 3.3L·580 → 5시간 41분 · 보아르 더글라스프로 3L 3L·600 → 5시간 00분 · 끌리젠 6L 6L·550 → 10시간 54분(버팀) · 조지루시 하이파워 4L 4L·550 → 7시간 16분. 이 질문은 2026-10-25주가 마지막 측정(상태 retired).
- 제조사 물통 공표와 AI 답이 다른 모델은 위닉스 12L 하나(네이버 AI탭 4L vs 위닉스 사용설명서 전체 3.0L·만수 2.2L). AI 답 숫자 기준이면 못 버팀 6개, 제조사 공표 기준 7개. 페이지에는 두 값과 출처를 함께 적었습니다.
- 캐리어 16L은 AI 답끼리 에너지등급이 1등급(네이버 AI탭)·2등급(Claude)으로 엇갈려 등급은 화면에 쓰지 않았고, 물통·제습량·소비전력(320W, 클라윈드 YCDHM-C016LROW 공표)만 계산에 썼습니다.

## 주소 구조 (총 37쪽 HTML + og 21장)

| 경로 | 내용 |
|---|---|
| `/` | 첫 화면(물통·`02:41`·`밤 8시간 켜기`) + 발견 + 물통 9개 비교 + 전기요금 장부 + 겨울 가습기 안내 + 계산식·출처 |
| `/d/{id}/` × 18 | 모델별 페이지: 지속·멈추는 시각·하루 비움·소비전력·월 요금·답 원문 인용·제조사 스펙·GenRank 질문 링크 |
| `/q/{slug}/` × 13 | 질문별 페이지: 측정된 2개는 답 6/8곳 목록과 계산 모델 9개, 나머지 11개는 빈 결과 안내 + GenRank.com 링크 |
| `/q/` · `/c/products-home-air/` | 질문 목록 13개 · 카테고리(질문 13개·상위 브랜드 LG전자·위닉스·Samsung Electronics) |
| `/week/2026-12-27/` · `/week/2026-10-25/` | 측정 주 스냅샷 요약 + 최근 runs 완료 문항 |
| `/method/` | 계산식·API 경로·요금표·제조사 스펙 대조 메모 |
| `/og.png` · `/og/d-*.png` × 18 · `/og/q-*.png` × 2 | 1200×630 공유 그림(직접 그린 물통 + 명조 제목) · `/sitemap.xml`(37) · `/robots.txt`(Allow, 차단 없음) |

## 저장소 구조

```
scripts/snapshot.py    GenRank API v2 → 원본(data/raw) → 계산 스냅샷(public/data/water-clock.json)
scripts/build.py       스냅샷 → 페이지 37쪽 + og 21장 + sitemap (첫 HTML에 본문·모델 목록·메타·og 포함, noindex 없음)
scripts/qa_phone.py    9개 폭(320~1440px) × 5쪽: 넘침 0 · 콘솔 오류 0 · 대비 4.5:1+ · 터치 36px+ · 첫 화면 수용
scripts/capture.py     docs/*.png · downloads/water-clock-{mobile,desktop}.png 실측 캡처
scripts/deploy_pages.py  Cloudflare Pages 직접 업로드(토큰은 환경변수)
public/                index.html · styles.css · app.js · fonts/serif-ko.woff(OFL) · data/water-clock.json · d/ · q/ · c/ · week/ · method/ · og/
data/raw/              GenRank API 응답 원본(question results 2 · questions 13 · category · runs · models)
.github/workflows/snapshot.yml  주간(월 09:10 KST) 스냅샷·재빌드·커밋
docs/                  mobile-first · desktop · mobile-{humid,rack,bill,model} · stability-{slow,error,empty} · qa-live.json
```

## 남의 자료·라이선스

- 데이터: GenRank.com 한국어 주간 지수 API v2(답 원문·질문·카테고리·측정 주). 화면의 모든 숫자 옆에 질문 페이지(`https://www.genrank.com/ko-kr/q/...`), 카테고리(`/ko-kr/c/products-home-air`) 링크와 측정 주를 붙였습니다. GenRank.com 지수 전체를 재배포하지 않고 이 질문의 모델 9개 계산값만 정적 스냅샷으로 씁니다.
- 제조사 스펙: LG전자 공식 제품 페이지(DQ205PBBC·DQ235MWGA), 위닉스 사용설명서(DXT*120 시리즈), 삼성전자 공표 스펙(AY18CG7500GGD), 다나와/판매처 공표(신일 SDH-S167IM·캐리어 CDHB-200AXLWLXH·YCDHM-C016LROW·쿠첸 CDH-BF200W·위닉스 DXWH248-PEK). 2026-12-31~2027-01-01 확인.
- 전기요금: 한국전력공사 주택용 전력(저압) 2026 요금표(한전 사이버지점 2026-08 확인·생활법령 기본공급약관)·2026년 4분기 연료비조정단가 +5.0원/kWh.
- 글꼴: Noto Serif CJK KR 한국어 서브셋(SIL OFL 1.1, `public/fonts/OFL-NotoSerifCJK.txt`).
- 코드: MIT(`LICENSE`). GenRank API 키는 저장소·클라이언트·로그 어디에도 없습니다.
- 쓴 도구: Python(Pillow·Playwright), Cloudflare Pages, GitHub, GenRank API v2.
