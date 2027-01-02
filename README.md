# 물 시계 — AI가 추천한 제습기가 밤 8시간을 버틸지, 물통이 차서 멈추는 시각을 계산합니다

**폰이 제습기 물통이 됩니다.** 겨울 밤 빨래를 방에 널고 AI가 추천한 제습기를 23:00에 켜 두려는 사람이 잠들기 전에 여는 화면입니다. 첫 화면 한 줄 그대로 — **"AI가 추천한 제습기가 밤 8시간을 버틸지, 물통이 차서 멈추는 시각을 계산합니다."** 버튼 하나 `[밤 8시간 켜기]`를 누르면 23:00부터 물이 차오르고, 물통이 차서 기기가 스스로 멈추는 시각이 물통 옆에 찍힙니다 — **`신일 슬림 13L · 02:41에 멈춤`**.

- **라이브** <https://water-clock.pages.dev> (Cloudflare Pages `water-clock` · Pages Function `/api/snapshot` · 공개 시연 영상 <https://water-clock.pages.dev/demo.mp4>) · **저장소** <https://github.com/jinha4826-ship-it/water-clock> (MIT) · **측정 주** 제습기 `2026-12-27` · 가열식 가습기 `2026-10-25` · **출처** GenRank.com
- **발견**: GenRank.com 「제습기 어디 브랜드가 좋아?」 **답 6개 중 물통 비움 횟수(하루 제습량 ÷ 물통)나 밤새 버팀을 계산한 답 0개**. 물통과 하루 제습량을 둘 다 숫자로 말한 답 2개(Google AI Overviews, Naver AI Tab)에서 모델 9개가 나왔고 **밤 8시간(23:00→07:00)을 못 버티는 모델 7개**, 딱 8.0시간에 참 1개(삼성 인버터 18L), 넘겨 버티는 모델 1개(쿠첸 퓨어슬립 20L, 10시간 48분). 답 6개 모두 에너지 효율을 말했지만 원 단위 월 전기요금을 말한 답은 0개. AI 답과 제조사 공표 대조: 위닉스 12L(DXTH120-NEK)은 AI 답(네이버 AI탭)이 물통 4L라고 했지만 제조사 사용설명서는 전체 3.0L·만수 2.2L입니다(6.0시간에 참). AI 숫자 그대로면 못 버팀 6개, 제조사 공표로 바로잡으면 7개.
- **계산식**: 지속(분) `⌊24×60×물통(L) ÷ 하루 제습량(L)⌋` · 멈추는 시각 `취침+지속` · 하루 비움 `제습량÷물통` · 월 전기요금 `W×밤(h)×30÷1000 kWh → 한전 주택용(저압) 2026 누진표` · 겨울 가열식 가습기 모드 `물통×1000 ÷ 가습량(mL/h)`.
- **다음 행동 흐름**: 멈춤 시각 바로 아래 `다음 행동` — ① **같은 밤 8시간 버티는 대안 모델**(삼성 인버터 18L · 8.0h / 쿠첸 퓨어슬립 20L · 10.8h) 버튼을 누르면 그 모델로 바로 바뀌고 `물통 9개 나란히 비교 ↓`(#rack)로 이동, ② **캘린더(.ics) 알림 내려받기**(물통 참 15분 전) + `제조사 제원·계산 근거 보기`(/d/{id}/) · `GenRank.com 질문 원문` · `물통 9개 비교표` 링크.

## GenRank.com API v2 를 실제로 호출하는 코드 — `worker/worker.js` (Cloudflare Pages Function, `/api/snapshot`)

브라우저는 같은 도메인의 **`/api/snapshot`** 을 부르고, Pages Function(`worker/worker.js` → Advanced Mode `_worker.js`)이 **`https://www.genrank.com/api/v2/...`** 를 `Authorization: Bearer env.GENRANK_API_KEY` 로 대신 호출해 응답 원문에서 숫자를 읽고 계산합니다. 키 값은 저장소·화면·로그 어디에도 없고 Pages 프로젝트의 `secret_text` 환경변수(`env.GENRANK_API_KEY`)로만 읽습니다.

`worker/worker.js:17` · `worker/worker.js:461–498` — 실제 `fetch("https://www.genrank.com/api/v2/...")` 호출 원문:

```js
const API_BASE = "https://www.genrank.com/api/v2";
// worker/worker.js:461  GET https://www.genrank.com/api/v2{path} — Bearer env.GENRANK_API_KEY, 429/503 한 번 재시도
async function genrankGet(env, path) {
  if (!env.GENRANK_API_KEY) throw new ApiError(500, "KEY_MISSING", "GENRANK_API_KEY 가 설정되지 않았습니다.");
  const target = API_BASE + path;                      // 예: https://www.genrank.com/api/v2/questions/home-air-best-humidity/results?language=ko
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      res = await fetch(target, {                      // ← GenRank.com API v2 실제 요청
        headers: { Authorization: "Bearer " + env.GENRANK_API_KEY, Accept: "application/json", "User-Agent": "water-clock-api/1.0" },
        signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
      });
    } catch (e) { if (attempt === 0) { await sleep(500); continue; } throw new ApiError(503, "UPSTREAM_UNREACHABLE", "GenRank API 에 연결하지 못했습니다(느린 응답·시간 초과)."); }
    if (res.ok) return await res.json();
    if ((res.status === 429 || res.status === 503) && attempt === 0) { await sleep(700); continue; }
    throw new ApiError(res.status === 429 ? 429 : 502, "UPSTREAM_HTTP_" + res.status, "GenRank API 가 HTTP " + res.status + " 로 응답했습니다.");
  }
}

// worker/worker.js:490  한 번의 /api/snapshot 요청에서 6개 경로를 병렬로 호출
async function buildSnapshotFromApi(env) {
  const [dehRaw, humRaw, qsRaw, catRaw, runsRaw, modelsRaw] = await Promise.all([
    genrankGet(env, "/questions/home-air-best-humidity/results?language=ko"),   // 제습기 답 6개 원문
    genrankGet(env, "/questions/home-air-best-humidity-2/results?language=ko"), // 가열식 가습기 답 8개 원문
    genrankGet(env, "/categories/products-home-air/questions?language=ko&limit=100"),
    genrankGet(env, "/categories/products-home-air?language=ko"),
    genrankGet(env, "/runs?language=ko&weeks=6"),
    genrankGet(env, "/models?language=ko"),
  ]);
```

`worker/worker.js:630–669` — API 응답 `response_text` 에서 답 문장(quote)을 확인하고 그 안의 숫자로 지속 시간·멈춤 시각·못 버팀 개수를 계산하는 원문:

```js
if (!allText.includes(sp.quote)) throw new ApiError(502, "QUOTE_NOT_FOUND", "GenRank 답 원문에서 인용 문장을 찾지 못했습니다: " + sp.id);
const fromNamed = responses.some((r) => r.model_id === sp.ai_model && (r.response_text || "").includes(sp.quote));
if (!fromNamed) throw new ApiError(502, "QUOTE_SOURCE_MISMATCH", "인용 문장이 지정한 AI 답(" + sp.ai_model + ")에 없습니다: " + sp.id);
const nums = quoteNumbers(kind, sp.quote);            // ② API 답 원문 quote 안에서 읽은 숫자 (예: 하루 제습량 13L · 물통 2L)
m.daily_l = nums.daily_l || sp.daily_l; m.ai_tank_l = nums.tank_l || sp.tank_l; m.tank_l = sp.tank_l;
m.duration_min = Math.floor(24 * 60 * m.tank_l / m.daily_l + 1e-9);   // 지속(분) = 24×60×물통 ÷ 하루 제습량
m.ai_duration_min = Math.floor(24 * 60 * m.ai_tank_l / m.daily_l + 1e-9);
stats.fail_8h = outModels.filter((m) => m.duration_min < 480).length;  // 밤 8시간 못 버팀
```

## 응답 저장·주간 갱신 원문 — Cache API 1시간 · KV `v1:snapshot` 6시간 신선/8일 TTL · 매주 월요일 09:10 KST

`worker/worker.js:379–434` — Cache API 에 1시간, KV(`env.WATER_CLOCK_KV`)에 6시간 신선·8일 TTL 로 저장하고 6시간이 지나면 GenRank API 를 다시 읽어 새 측정 주로 갱신합니다. API 오류·느림이면 KV 의 지난 스냅샷(stale)을 계속 내려줍니다:

```js
const hit = await cache.match(cacheKey);                                   // ⓪ Cache API 1시간(EDGE_TTL_SECONDS = 3600)
if (hit) { const headers = new Headers(hit.headers); headers.set("X-Water-Clock-Cache", "edge"); return new Response(hit.body, { status: 200, headers }); }
const saved = await kv.get("v1:snapshot", "json");                         // ① KV 캐시
if (saved && saved.savedAt && Date.now() - saved.savedAt < KV_FRESH_MS) {  // KV_FRESH_MS = 6시간
  const res = snapshotResponse(saved.payload, { cache: "kv", savedAt: saved.savedAt });
  if (cache) ctx.waitUntil(cache.put(cacheKey, res.clone()).catch(() => {}));
  return res;
}
snapshot = await buildSnapshotFromApi(env);                                // ② GenRank.com API v2 실시간 호출 → 변환
ctx.waitUntil(kv.put("v1:snapshot", JSON.stringify({ savedAt: savedAt, week: snapshot.site.weeks, payload: snapshot }),
  { expirationTtl: KV_TTL_SECONDS }).catch(() => {}));                     // KV_TTL_SECONDS = 8일
const res = snapshotResponse(snapshot, { cache: "api", savedAt: savedAt });
if (cache) ctx.waitUntil(cache.put(cacheKey, res.clone()).catch(() => {}));
// 실패 시: const stale = await kv.get("v1:snapshot", "json"); → snapshotResponse(stale.payload, { cache: "kv-stale", ... }) 로 계속 제공
```

주간 갱신 — `scripts/refresh_week.sh`(로컬·수동) 와 `.github/workflows/snapshot.yml` `cron: "10 0 * * 1"`(월 09:10 KST) 원문:

```bash
# scripts/refresh_week.sh
python3 scripts/snapshot.py --fetch     # GET https://www.genrank.com/api/v2/... (Bearer $GENRANK_API_KEY) → data/raw → public/data/water-clock.json
python3 scripts/build.py                # 정적 페이지 37쪽 + og 21장 재생성
git add data/raw public/data ... && git commit -m "data: weekly GenRank snapshot $(date -u +%Y-%m-%d)"
```

## 브라우저 코드 — `/api/snapshot` 호출 → 실패 시 정적 스냅샷 폴백 · 느림 1.2초/6초 · 오류 `다시 시도` · 빈 결과 (`public/app.js:431–515`)

```js
var API_URL = "/api/snapshot";                    // GenRank.com API v2 를 실시간으로 부르는 Pages Function
var STATIC_URL = "/data/water-clock.json";        // 폴백: 첫 HTML에 들어 있는 주간 스냅샷
setTimeout(function () { setNote("불러오는 중… 첫 화면에 포함된 이번 주 스냅샷을 먼저 보여 드립니다."); }, 1200);   // 느림 1.2초
setTimeout(function () { setNote("응답이 느립니다 — 첫 화면에 포함된 이번 주 스냅샷으로 계속 표시합니다 (측정 주 " +
  (modeData() && modeData().question ? modeData().question.week_start : "—") + ").", { retry: true }); }, 6000);  // 느림 6초
return fetchJson(API_URL, ctrl.signal).then(function (j) { state.source = "live"; return j; })   // ① /api/snapshot 호출
  .catch(function (apiErr) {                                                                     
    state.source = "static"; state.fallbackReason = String((apiErr && apiErr.message) || apiErr).slice(0, 60);
    return fetchJson(STATIC_URL, ctrl.signal).then(function (j) { j.live = null; return j; });   // ② 실패 시 정적 폴백
  });
// 성공(live): setNote("GenRank.com API v2 실시간 응답으로 방금 계산했습니다 · 측정 주 " + week + " · 출처 GenRank.com", {});
// 빈 결과: if (!ok) { state.empty = true; setNote("이번 주 스냅샷에 계산할 모델이 아직 없습니다(빈 결과). …", { retry: true }); render(); return; }
// 오류:    .catch(function (err) { setNote("실시간 스냅샷 최신화에 응답이 없어 첫 화면에 포함된 정적 스냅샷으로 표시합니다 (수집 " + stamp + " · " + msg + ").", { error: true, retry: true }); });
// setNote() = n.innerHTML = "<span>" + esc(msg) + "</span>" + (opts.retry ? ' <button type="button" data-act="retry">다시 시도</button>' : "");
```

실측 캡처 3장(2027-01-01 배포본, `?state=slow` 1.2초→6초 · `?state=error` · `?state=empty`): [느린 응답](docs/stability-slow.png) · [API 오류 + 다시 시도](docs/stability-error.png) · [빈 결과](docs/stability-empty.png). 함수가 API 오류(HTTP 429/502/503)를 내면 화면은 그 응답을 받아 정적 스냅샷으로 폴백하고 배너에 `다시 시도` 버튼을 띄웁니다.

## 디자인과 만듦새 — `public/styles.css` 토큰 원문 + 모바일 375×812 · PC 1280×720 실측 캡처

`public/styles.css:1–21` 원문 — 종이·먹·물색 3색, 자체 호스팅 명조 `WC Serif KR`(Noto Serif CJK KR 한국어 서브셋, `public/fonts/serif-ko.woff`), 본문 시스템 고딕 15.5px/1.6, 그라데이션 0 · `box-shadow` 0 · 이모지 0 · 카드 격자 0, 모서리 2px:

```css
@font-face { font-family: "WC Serif KR"; src: url("/fonts/serif-ko.woff") format("woff"); font-weight: 400 900; font-display: swap; }
:root {
  --paper: #f3f5f2; --paper-2: #fbfcfa; --ink: #17201d; --muted: #56645e; --rule: #c7d0ca; --rule-2: #9caaa3;
  --water: #2e6f7e; --water-deep: #1f5360; --water-pale: #dbe8e7;
  --serif: "WC Serif KR", "Noto Serif CJK KR", "Noto Serif KR", "AppleMyungjo", "Nanum Myeongjo", Batang, Georgia, serif;
  --sans: "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", "Malgun Gothic", system-ui, -apple-system, sans-serif;
}
body { background: var(--paper); color: var(--ink); font-family: var(--sans); font-size: 15.5px; line-height: 1.6; }
.stop-time { font-size: clamp(42px, 14.5vw, 62px); font-weight: 700; font-variant-numeric: tabular-nums; }   /* 375px 에서 54.4px */
.model-name { font-family: var(--serif); font-weight: 700; font-size: 18px; } .hook { font-size: 12.5px; line-height: 1.45; color: var(--muted); }
@media (min-width: 700px) { .tank-col { flex-basis: 168px; } svg.tank { width: 168px; height: 320px; } .stop-time { font-size: 72px; } .controls { grid-template-columns: 1fr 1fr; } }
@media (max-width: 359px) { .tank-col { flex-basis: 104px; } svg.tank { width: 104px; height: 232px; } .stop-time { font-size: 38px; } }
```

| 모바일 375×812 첫 화면 (`docs/mobile-first.png`) | PC 1280×720 첫 화면 (`docs/desktop.png`) |
|---|---|
| ![모바일 375×812 첫 화면](docs/mobile-first.png) | ![PC 1280×720 첫 화면](docs/desktop.png) |

다른 실측 캡처: [가습기 모드](docs/mobile-humid.png) · [물통 9개 가로 비교](docs/mobile-rack.png) · [전기요금 장부](docs/mobile-bill.png) · [모델 페이지](docs/mobile-model.png) · [PC 물통 비교](docs/desktop-rack.png). **첫 화면 한 화면 수용(375×812 실측)**: 머리글 57px · 첫 화면 한 줄 top 65px · `다음 행동`(.ics 줄) bottom **559px** · `[밤 8시간 켜기]` bottom **777px** — 모두 뷰포트 812px 안. 물통(128×262 SVG) + 모델명 + `02:41에 멈춤` + `다음 행동` + 버튼 하나가 첫 화면에 들어옵니다.

**9개 폭 실측 QA** — `scripts/qa_phone.py --live`(Playwright Chromium, 5쪽 × 9폭 = 45회 로드, `docs/qa-live.json`): 가로 넘침 `scrollWidth == innerWidth` **45/45(320px까지 0)** · 콘솔 오류 **0** · 글자 대비 최소 **5.67:1**(4.5:1 미만 0) · 조작 칸 터치 높이 최소 **36px** · `WC Serif KR` 로딩 true.

## 로컬 실행 방법 — 설치 없는 정적 사이트 + Python 3.12 (2027-01-02 확인)

```bash
git clone https://github.com/jinha4826-ship-it/water-clock.git && cd water-clock
python3 -m http.server 8787 --directory public            # ① 첫 화면 → http://localhost:8787 (프리렌더 + 정적 폴백; /api/snapshot 은 404 → 자동 폴백)
python3 scripts/snapshot.py                               # ② data/raw → public/data/water-clock.json (--fetch 는 API 호출)
python3 scripts/build.py                                  # ③ 페이지 37쪽 + og 21장 + sitemap 재생성 (Pillow)
python3 scripts/qa_phone.py [--live]                      # ④ 9개 폭 × 5쪽 QA (Playwright Chromium)
CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=... python3 scripts/deploy_pages.py   # ⑤ public/ + worker/worker.js(Pages Function) 배포
```

- `/api/snapshot` 도 로컬에서 돌려 보려면: `GENRANK_API_KEY` 를 Pages 프로젝트 secret 에 둔 상태로 배포본(`--live`)에서 확인하거나, `npx wrangler pages dev public` 로 Pages Function을 띄웁니다. 정적 서버만이면 화면은 `/data/water-clock.json` 으로 폴백하고 배너에 그 사실을 적습니다.
- **실측**: `GET https://water-clock.pages.dev/` 200 · `GET /api/health` 200(`hasKey:true, hasKV:true`) · `GET /api/snapshot` 200(`X-Water-Clock-Cache: api|kv|edge`, `X-Water-Clock-Fetched-At`, `ETag`, `live.source: "GenRank.com API v2"`). `python3 scripts/snapshot.py` 수치 100% 재현(답 6개 → 모델 9개 → 7/1/1).

## 호출하는 GenRank.com API 경로 — 전부 6개 (API v2, `GET`, `Authorization: Bearer env.GENRANK_API_KEY`)

| # | `GET https://www.genrank.com/api/v2` + 경로 | 응답 → 화면 | 호출하는 코드 |
|---|---|---|---|
| 1 | `/questions/home-air-best-humidity/results?language=ko` | 답 6개·모델 9개 → 제습기 표·`/q/home-air-best-humidity/` | `worker/worker.js:492` · `scripts/snapshot.py` |
| 2 | `/questions/home-air-best-humidity-2/results?language=ko` | 답 8개·모델 9개(2026-10-25주) → 가습기 모드 | `worker/worker.js:493` |
| 3 | `/categories/products-home-air/questions?language=ko&limit=100` | 질문 13개 → `/q/{slug}/` 13쪽 | `worker/worker.js:494` |
| 4 | `/categories/products-home-air?language=ko` | 카테고리 이름·상위 브랜드 → `/c/products-home-air/` | `worker/worker.js:495` |
| 5 | `/runs?language=ko&weeks=6` | 측정 주·완료 문항(2,939) → `/week/{week}/` | `worker/worker.js:496` |
| 6 | `/models?language=ko` | 모델 6곳 목록 → 답별 AI 이름 표시 | `worker/worker.js:497` |

- **브라우저 → `/api/snapshot` → GenRank API v2** 가 기본 경로이고, 실패하면 **`/data/water-clock.json`** 정적 스냅샷으로 폴백합니다.
- **키**: `env.GENRANK_API_KEY` 는 Pages secret(`secret_text`)·GitHub Actions 시크릿에만 있고 저장소·화면·응답·로그에 값이 없습니다. `GET /api/health` 는 `hasKey`/`hasKV` 불리언만 돌려줍니다.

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

## 주소 구조 (총 37쪽 HTML + og 21장) · 저장소 구조

| 경로 | 내용 |
|---|---|
| `/` | 첫 화면(물통·`02:41`·`다음 행동`·`밤 8시간 켜기`) + 발견 + 물통 9개 비교 + 전기요금 장부 + 겨울 가습기 안내 + 계산식·출처 |
| `/d/{id}/` × 18 | 모델별 페이지: 지속·멈추는 시각·하루 비움·소비전력·월 요금·답 원문 인용·제조사 스펙·GenRank 질문 링크 |
| `/q/{slug}/` × 13 | 질문별 페이지: 측정된 2개는 답 6/8곳 목록과 계산 모델 9개, 나머지 11개는 빈 결과 안내 + GenRank.com 링크 |
| `/q/` · `/c/products-home-air/` | 질문 목록 13개 · 카테고리(질문 13개·상위 브랜드 LG전자·위닉스·Samsung Electronics) |
| `/week/2026-12-27/` · `/week/2026-10-25/` | 측정 주 스냅샷 요약 + 최근 runs 완료 문항 |
| `/method/` | 계산식·API 경로·요금표·제조사 스펙 대조 메모 |
| `/api/health` · `/api/snapshot` | Pages Function: 키·KV 유무, GenRank API v2 실시간 스냅샷(Cache 1h · KV 6h 신선/8d TTL · stale 폴백) |
| `/demo.mp4` · `/demo-poster.png` | 공개 시연 영상(38초, 7.3MB, HTTP 200 video/mp4 · 로그인 불필요) |
| `/og.png` · `/og/d-*.png` × 18 · `/og/q-*.png` × 2 | 1200×630 공유 그림 · `/sitemap.xml`(37) · `/robots.txt`(Allow, 차단 없음) |

```
worker/worker.js       Pages Function(_worker.js): GET https://www.genrank.com/api/v2 6경로 → 계산 → Cache API + KV, /api/health · /api/snapshot
worker/routes.json     /api/* 만 함수로 보내는 _routes.json
scripts/snapshot.py    GenRank API v2 → 원본(data/raw) → 계산 스냅샷(public/data/water-clock.json)  (--fetch 가 같은 6경로 호출)
scripts/refresh_week.sh  GENRANK_API_KEY=... bash scripts/refresh_week.sh — snapshot --fetch → build → commit
scripts/build.py       스냅샷 → 페이지 37쪽 + og 21장 + sitemap (첫 HTML에 본문·모델 목록·메타·og 포함, noindex 없음)
scripts/qa_phone.py    9개 폭(320~1440px) × 5쪽: 넘침 0 · 콘솔 오류 0 · 대비 4.5:1+ · 터치 36px+ · 첫 화면 수용
scripts/capture.py     docs/*.png · downloads/water-clock-{mobile,desktop}.png 실측 캡처
scripts/deploy_pages.py  Cloudflare Pages 직접 업로드(public/ + _worker.bundle + _routes.json, 토큰은 환경변수)
public/                index.html · styles.css · app.js · fonts/serif-ko.woff(OFL) · data/water-clock.json · demo.mp4 · d/ · q/ · c/ · week/ · method/ · og/
data/raw/              GenRank API 응답 원본(question results 2 · questions 13 · category · runs · models)
.github/workflows/snapshot.yml  주간(월 09:10 KST) 스냅샷·재빌드·커밋
docs/                  mobile-first · desktop · mobile-{humid,rack,bill,model} · stability-{slow,error,empty} · qa-live.json
```

## 남의 자료·라이선스

- 데이터: GenRank.com 한국어 주간 지수 API v2(답 원문·질문·카테고리·측정 주). 화면의 모든 숫자 옆에 질문 페이지(`https://www.genrank.com/ko-kr/q/...`), 카테고리(`/ko-kr/c/products-home-air`) 링크와 측정 주를 붙였습니다. GenRank.com 지수 전체를 재배포하지 않고 이 질문의 모델 9개 계산값만 씁니다.
- 제조사 스펙: LG전자 공식 제품 페이지(DQ205PBBC·DQ235MWGA), 위닉스 사용설명서(DXT*120 시리즈), 삼성전자 공표 스펙(AY18CG7500GGD), 다나와/판매처 공표(신일 SDH-S167IM·캐리어 CDHB-200AXLWLXH·YCDHM-C016LROW·쿠첸 CDH-BF200W·위닉스 DXWH248-PEK). 2026-12-31~2027-01-01 확인.
- 전기요금: 한국전력공사 주택용 전력(저압) 2026 요금표(한전 사이버지점 2026-08 확인·생활법령 기본공급약관)·2026년 4분기 연료비조정단가 +5.0원/kWh.
- 글꼴: Noto Serif CJK KR 한국어 서브셋(SIL OFL 1.1, `public/fonts/OFL-NotoSerifCJK.txt`).
- 코드: MIT(`LICENSE`). GenRank API 키는 저장소·클라이언트·로그 어디에도 없습니다.
- 쓴 도구: AI 코딩 도구(Pickle AI 어시스턴트), Python(Pillow·Playwright), Cloudflare Pages Functions·KV, GitHub, GenRank API v2.
