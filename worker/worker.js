/**
 * 「물 시계」 API 함수 — Cloudflare Pages Function (Advanced Mode `_worker.js`)
 *
 * GenRank.com API v2 는 브라우저에서 직접 부를 수 없다(CORS 없음 + 키 비공개).
 * 이 함수가 같은 도메인의 /api/snapshot 요청을 받아
 *   https://www.genrank.com/api/v2/...  (Authorization: Bearer env.GENRANK_API_KEY)
 * 를 대신 호출하고, 응답 원문(response_text)에서 모델별 답 문장(quote)을 확인해
 * 물통 지속 시간·멈추는 시각·하루 비움·월 전기요금을 계산한다.
 * 결과는 Cache API(1시간)와 KV(WATER_CLOCK_KV, 6시간 신선·8일 TTL)에 저장하고,
 * 새 측정 주가 나오면 다시 읽어 갱신한다.
 *
 * - env.GENRANK_API_KEY : Pages 프로젝트 secret_text (저장소·화면·로그에 값 없음)
 * - env.WATER_CLOCK_KV  : KV 네임스페이스 바인딩 (없어도 Cache API 만으로 동작)
 * - env.ASSETS          : 정적 자산(public/)
 */

const API_BASE = "https://www.genrank.com/api/v2";
const SITE = "https://water-clock.pages.dev";
const GR_KO = "https://www.genrank.com/ko-kr";
const SOURCE = "GenRank.com";
const EDGE_TTL_SECONDS = 3600;          // Cache API 응답 캐시 1시간
const KV_FRESH_MS = 6 * 60 * 60 * 1000; // KV 스냅샷을 그대로 쓸 시간 6시간
const KV_TTL_SECONDS = 8 * 24 * 3600;   // KV 만료 8일 (새 주가 오면 다시 씀)
const UPSTREAM_TIMEOUT_MS = 6000;

const TARIFF = {
  "name": "한국전력 주택용 전력(저압) 2026",
  "blocks": [
    {
      "up_to": 200,
      "rate": 120.0
    },
    {
      "up_to": 400,
      "rate": 214.6
    },
    {
      "up_to": null,
      "rate": 307.3
    }
  ],
  "basic": [
    {
      "up_to": 200,
      "won": 910
    },
    {
      "up_to": 400,
      "won": 1600
    },
    {
      "up_to": null,
      "won": 7300
    }
  ],
  "climate_rate": 9.0,
  "fuel_rate": 5.0,
  "vat": 0.1,
  "fund": 0.027,
  "super_user_over_kwh": 1000,
  "super_user_rate": 736.2,
  "super_user_months": [
    12,
    1,
    2
  ],
  "round_down_won": 10
};

const DEHUM_SPECS = [
  {
    "id": "shinil-slim-13l",
    "name": "신일 슬림 13L",
    "brand": "신일",
    "model_no": "SDH-S167IM(N)",
    "daily_l": 13.0,
    "tank_l": 2.0,
    "watt": 227,
    "full_l": null,
    "tank_source": "제조사·판매 상세(SDH-S167IM): 물탱크 2L · 227W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "하루 제습량은 13L이고, 물통은 2L입니다",
    "note": "물통이 9개 중 가장 작습니다(2L). AI 답과 제조사 공표값이 같습니다."
  },
  {
    "id": "carrier-20l",
    "name": "캐리어 20L",
    "brand": "캐리어",
    "model_no": "CDHB-200AXLWLXH",
    "daily_l": 20.0,
    "tank_l": 4.0,
    "watt": 300,
    "full_l": null,
    "tank_source": "다나와 공표 스펙(CDHB-200AXLWLXH): 물통 4L · 300W (자매 모델 315W)",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "물통은 4L이고, 내부 건조와",
    "note": "같은 20L인 쿠첸(물통 9L)보다 물통이 5L 작아 4.8시간 만에 찹니다."
  },
  {
    "id": "lg-whisen-23l",
    "name": "LG 휘센 23L",
    "brand": "LG전자",
    "model_no": "DQ235MWGA",
    "daily_l": 23.0,
    "tank_l": 5.0,
    "watt": 365,
    "full_l": 4.1,
    "tank_source": "LG전자 공식 스펙: 물통 5.0L(만수 4.1L) · 365W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "하루 제습량은 23L이고, 물통은 5L입니다",
    "note": "물통은 5L지만 만수 자동정지 용량은 4.1L라 실제로는 3시간 30분쯤에 먼저 멈출 수 있습니다."
  },
  {
    "id": "carrier-16l",
    "name": "캐리어 16L",
    "brand": "캐리어",
    "model_no": "YCDHM-C016LROW",
    "daily_l": 16.0,
    "tank_l": 4.0,
    "watt": 320,
    "full_l": null,
    "tank_source": "다나와 공표 스펙(클라윈드 16L YCDHM-C016LROW): 물통 4L · 320W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "물통은 4L이고, 에너지효율 1등급에",
    "note": "AI 답에서 이 모델의 에너지등급이 1등급(네이버 AI탭)과 2등급(Claude)으로 엇갈립니다."
  },
  {
    "id": "lg-whisen-20l",
    "name": "LG 휘센 20L",
    "brand": "LG전자",
    "model_no": "DQ205PBBC · DQ205PSVA",
    "daily_l": 20.0,
    "tank_l": 5.0,
    "watt": 320,
    "full_l": 4.2,
    "tank_source": "LG전자 공식 스펙: 물통 5.0L(만수 4.2L) · 320W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "하루 제습량은 20L이고, 물통은 5L입니다",
    "note": "블루(DQ205PBBC)와 실버(DQ205PSVA)는 제습량·물통·소비전력이 같아 한 줄로 묶었습니다."
  },
  {
    "id": "winix-12l",
    "name": "위닉스 12L",
    "brand": "위닉스",
    "model_no": "DXTH120-NEK",
    "daily_l": 12.0,
    "tank_l": 3.0,
    "watt": 315,
    "full_l": 2.2,
    "ai_tank_l": 4.0,
    "tank_source": "위닉스 사용설명서: 물통 전체 3.0L(만수 2.2L) · 315W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "하루 제습량은 12L이고, 물통은 4L입니다",
    "note": "AI 답(네이버 AI탭)은 물통을 4L라고 했지만 제조사 사용설명서는 전체 3.0L·만수 2.2L입니다. 이 모델은 AI 답 숫자로는 8.0시간(07:00)이지만 제조사 공표 3L로 계산하면 6.0시간(05:00)에 찹니다."
  },
  {
    "id": "winix-24l",
    "name": "위닉스 뽀송 인버터 24L",
    "brand": "위닉스",
    "model_no": "DXWH248-PEK",
    "daily_l": 24.0,
    "tank_l": 6.3,
    "watt": 380,
    "full_l": 5.5,
    "tank_source": "제조사·판매 표기(DXWH248-PEK): 물통 6.3L(만수 5.5L) · 380W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "하루 제습량은 24L이고, 물통은 6.3L입니다",
    "note": "하루 제습량이 가장 커서(24L) 물통 6.3L로도 6시간 18분 만에 찹니다."
  },
  {
    "id": "samsung-18l",
    "name": "삼성 인버터 18L",
    "brand": "삼성전자",
    "model_no": "AY18CG7500GGD",
    "daily_l": 18.0,
    "tank_l": 6.0,
    "watt": 280,
    "full_l": 5.0,
    "tank_source": "삼성전자 공식 스펙: 물통 6L(만수 5L) · 280W",
    "ai_model": "serpapi/google-ai-overview",
    "ai_answer": "구글 AI 개요",
    "quote": "18L 대용량 제습과 6L 넉넉한 물통 용량",
    "note": "물통 6L로 딱 8.0시간(07:00)을 채웁니다. 만수 자동정지 용량 5L 기준으로는 6시간 40분에 먼저 멈춥니다."
  },
  {
    "id": "cuchen-20l",
    "name": "쿠첸 퓨어슬립 20L",
    "brand": "쿠첸",
    "model_no": "CDH-BF200W",
    "daily_l": 20.0,
    "tank_l": 9.0,
    "watt": 300,
    "full_l": null,
    "tank_source": "다나와·제조사 표기(CDH-BF200W): 물통 9L · 300W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "하루 제습량은 20L인데 물통은 9L이고",
    "note": "9개 중 유일하게 밤 8시간을 넘겨 버팁니다(10시간 48분)."
  }
];
const HUMID_SPECS = [
  {
    "id": "rezen-puremist-h05",
    "name": "르젠 퓨어미스트 2세대",
    "brand": "르젠",
    "model_no": "LZHD-H05",
    "tank_l": 4.0,
    "rate_ml_h": 510,
    "watt": 800,
    "source": "다나와·제조사 표기(LZHD-H05): 수조 4.0L · 최대분무량 510mL/h · 800W",
    "ai_model": "serpapi/google-ai-overview",
    "ai_answer": "구글 AI 개요",
    "quote": "수조 용량 4L / 가습량 510ml/h"
  },
  {
    "id": "zojirushi-eedch35k",
    "name": "조지루시 EE-DCH35K",
    "brand": "조지루시",
    "model_no": "EE-DCH35K",
    "tank_l": 3.1,
    "rate_ml_h": 370,
    "watt": 680,
    "source": "구글 AI 개요·Copilot 답: 수조 3.1L · 가습량 370mL/h · 680W",
    "ai_model": "serpapi/google-ai-overview",
    "ai_answer": "구글 AI 개요",
    "quote": "수조 용량 3.1L / 가습량 370ml/h"
  },
  {
    "id": "juko-fogni-zhlg901g",
    "name": "주코 포그니",
    "brand": "주코",
    "model_no": "ZH-LG901G",
    "tank_l": 4.3,
    "rate_ml_h": 800,
    "watt": null,
    "source": "구글 AI 개요 답: 수조 4.3L · 가습량 800mL/h",
    "ai_model": "serpapi/google-ai-overview",
    "ai_answer": "구글 AI 개요",
    "quote": "수조 용량 4.3L / 가습량 800ml/h"
  },
  {
    "id": "wellport-sti500",
    "name": "웰포트 티타늄 STi500",
    "brand": "웰포트",
    "model_no": "STi500",
    "tank_l": 5.1,
    "rate_ml_h": 600,
    "watt": null,
    "source": "구글 AI 개요 답: 수조 5.1L · 가습량 600mL/h",
    "ai_model": "serpapi/google-ai-overview",
    "ai_answer": "구글 AI 개요",
    "quote": "수조 용량 5.1L / 가습량 600ml/h"
  },
  {
    "id": "rezen-puredrop-2l",
    "name": "르젠 퓨어드롭 2L",
    "brand": "르젠",
    "model_no": "LZHD-200Y",
    "tank_l": 2.0,
    "rate_ml_h": 400,
    "watt": null,
    "source": "네이버 AI탭 답: 물통 2L · 가습량 400cc(400mL/h)",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "르젠 퓨어드롭 2L | 2L, 가습량 400cc"
  },
  {
    "id": "ddiolab-waterpot-33",
    "name": "디디오랩 워터팟 3.3L",
    "brand": "디디오랩",
    "model_no": "워터팟 3.3L",
    "tank_l": 3.3,
    "rate_ml_h": 580,
    "watt": null,
    "source": "네이버 AI탭 답: 물통 3.3L · 가습량 580cc(580mL/h)",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "디디오랩 워터팟 3.3L | 3.3L, 가습량 580cc"
  },
  {
    "id": "boare-douglaspro-3l",
    "name": "보아르 더글라스프로 3L",
    "brand": "보아르",
    "model_no": "더글라스프로 3L",
    "tank_l": 3.0,
    "rate_ml_h": 600,
    "watt": null,
    "source": "네이버 AI탭 답: 물통 3L · 가습량 600mL/h",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "보아르 더글라스프로 3L | 3L, 가습량 600ml"
  },
  {
    "id": "klizen-6l",
    "name": "끌리젠 6L",
    "brand": "끌리젠",
    "model_no": "끌리젠 6L",
    "tank_l": 6.0,
    "rate_ml_h": 550,
    "watt": null,
    "source": "네이버 AI탭 답: 물통 6L · 가습량 550cc(550mL/h)",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "끌리젠 6L | 6L, 가습량 550cc"
  },
  {
    "id": "zojirushi-eetah60k",
    "name": "조지루시 하이파워 4L",
    "brand": "조지루시",
    "model_no": "EE-TAH60K",
    "tank_l": 4.0,
    "rate_ml_h": 550,
    "watt": 895,
    "source": "네이버 AI탭 답: 물통 4L · 가습량 550cc(550mL/h) · 895W",
    "ai_model": "serpapi/naver-ai-mode",
    "ai_answer": "네이버 AI탭",
    "quote": "조지루시 하이파워 4L | 4L, 가습량 550cc"
  }
];
const DEHUM_NAMED_NO_TANK = [
  {
    "name": "LG 휘센 오브제컬렉션 21L",
    "model_no": "DQ214MWGA",
    "from": "구글 AI 개요"
  },
  {
    "name": "위닉스 17L",
    "model_no": "DN3E170-LWK",
    "from": "구글 AI 개요"
  }
];

const MODE_CONFIGS = [
  { kind: "dehumidifier", path: "/questions/home-air-best-humidity/results?language=ko", slug: "home-air-best-humidity", label: "제습기" },
  { kind: "humidifier", path: "/questions/home-air-best-humidity-2/results?language=ko", slug: "home-air-best-humidity-2", label: "가열식 가습기" },
];

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/")) {
      return env.ASSETS.fetch(request);
    }
    if (request.method !== "GET") {
      return json({ ok: false, code: "METHOD_NOT_ALLOWED", message: "GET 요청만 지원합니다." }, 405);
    }
    try {
      if (url.pathname === "/api/health") return handleHealth(env);
      if (url.pathname === "/api/snapshot") return await handleSnapshot(request, env, ctx, url);
      return json({ ok: false, code: "NOT_FOUND", message: "알 수 없는 API 경로입니다. /api/snapshot · /api/health" }, 404);
    } catch (err) {
      console.error("water-clock worker error", err && err.message ? err.message : String(err));
      return json({ ok: false, code: "WORKER_ERROR", message: "서버에서 스냅샷을 만드는 중 문제가 생겼습니다. 잠시 후 다시 시도해 주세요." }, 500);
    }
  },
};

function handleHealth(env) {
  return json({
    ok: true,
    service: "water-clock-api",
    source: SOURCE,
    api_base: API_BASE,
    hasKey: typeof env.GENRANK_API_KEY === "string" && env.GENRANK_API_KEY.length > 0,
    hasKV: !!env.WATER_CLOCK_KV,
    time: new Date().toISOString(),
  });
}

/* ───────────────────────── /api/snapshot : Cache + KV + live API ───────────────────────── */

async function handleSnapshot(request, env, ctx, url) {
  const cache = typeof caches !== "undefined" && caches.default ? caches.default : null;
  const cacheKey = new Request(new URL("/api/snapshot", url.origin).toString(), { method: "GET" });

  // 0) Cache API — 같은 엣지에 1시간 저장한 응답이 있으면 바로 돌려준다
  if (cache) {
    const hit = await cache.match(cacheKey);
    if (hit) {
      const headers = new Headers(hit.headers);
      headers.set("X-Water-Clock-Cache", "edge");
      return new Response(hit.body, { status: 200, headers });
    }
  }

  // 1) KV — 6시간 안에 저장한 스냅샷이 있으면 그대로 쓴다 (주가 바뀌면 다시 읽는다)
  const kv = env.WATER_CLOCK_KV;
  if (kv) {
    try {
      const saved = await kv.get("v1:snapshot", "json");
      if (saved && saved.savedAt && Date.now() - saved.savedAt < KV_FRESH_MS) {
        const res = snapshotResponse(saved.payload, { cache: "kv", savedAt: saved.savedAt });
        if (cache) ctx.waitUntil(cache.put(cacheKey, res.clone()).catch(() => {}));
        return res;
      }
    } catch (e) {
      /* KV 오류는 무시하고 API 로 간다 */
    }
  }

  // 2) GenRank.com API v2 실시간 호출 → 변환
  let snapshot;
  try {
    snapshot = await buildSnapshotFromApi(env);
  } catch (err) {
    // API 오류·느림: KV 에 남아 있는 지난 스냅샷이 있으면 stale 로 계속 보여 준다
    if (kv) {
      try {
        const stale = await kv.get("v1:snapshot", "json");
        if (stale && stale.payload) {
          return snapshotResponse(stale.payload, { cache: "kv-stale", savedAt: stale.savedAt });
        }
      } catch (e) {}
    }
    const status = err && err.status ? err.status : 502;
    const code = err && err.code ? err.code : "UPSTREAM_ERROR";
    return json({ ok: false, code: code, message: (err && err.message) || "GenRank API 응답을 받지 못했습니다." }, status);
  }

  const savedAt = Date.now();
  if (kv) {
    ctx.waitUntil(kv.put("v1:snapshot", JSON.stringify({ savedAt: savedAt, week: snapshot.site.weeks, payload: snapshot }),
      { expirationTtl: KV_TTL_SECONDS }).catch(() => {}));
  }
  const res = snapshotResponse(snapshot, { cache: "api", savedAt: savedAt });
  if (cache) ctx.waitUntil(cache.put(cacheKey, res.clone()).catch(() => {}));
  return res;
}

function snapshotResponse(snapshot, meta) {
  return json(snapshot, 200, {
    "Cache-Control": "public, max-age=" + EDGE_TTL_SECONDS,
    "X-Water-Clock-Cache": meta.cache,
    "X-Water-Clock-Fetched-At": new Date(meta.savedAt).toISOString(),
    "ETag": '"' + snapshot.week_key + '"',
  });
}

/* ───────────────────────── GenRank API v2 호출 ───────────────────────── */

class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** GET https://www.genrank.com/api/v2{path} — Bearer env.GENRANK_API_KEY, 429/503 한 번 재시도 */
async function genrankGet(env, path) {
  if (!env.GENRANK_API_KEY) {
    throw new ApiError(500, "KEY_MISSING", "GENRANK_API_KEY 가 설정되지 않았습니다.");
  }
  const target = API_BASE + path;
  for (let attempt = 0; attempt < 2; attempt++) {
    let res;
    try {
      res = await fetch(target, {
        headers: {
          Authorization: "Bearer " + env.GENRANK_API_KEY,
          Accept: "application/json",
          "User-Agent": "water-clock-api/1.0",
        },
        signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
      });
    } catch (e) {
      if (attempt === 0) { await sleep(500); continue; }
      throw new ApiError(503, "UPSTREAM_UNREACHABLE", "GenRank API 에 연결하지 못했습니다(느린 응답·시간 초과).");
    }
    if (res.ok) return await res.json();
    if ((res.status === 429 || res.status === 503) && attempt === 0) { await sleep(700); continue; }
    throw new ApiError(res.status === 429 ? 429 : 502,
      res.status === 429 ? "RATE_LIMITED" : "UPSTREAM_HTTP_" + res.status,
      "GenRank API 가 HTTP " + res.status + " 로 응답했습니다.");
  }
  throw new ApiError(503, "UPSTREAM_UNREACHABLE", "GenRank API 에 연결하지 못했습니다.");
}

async function buildSnapshotFromApi(env) {
  const [dehRaw, humRaw, qsRaw, catRaw, runsRaw, modelsRaw] = await Promise.all([
    genrankGet(env, "/questions/home-air-best-humidity/results?language=ko"),
    genrankGet(env, "/questions/home-air-best-humidity-2/results?language=ko"),
    genrankGet(env, "/categories/products-home-air/questions?language=ko&limit=100"),
    genrankGet(env, "/categories/products-home-air?language=ko"),
    genrankGet(env, "/runs?language=ko&weeks=6"),
    genrankGet(env, "/models?language=ko"),
  ]);
  const raws = { dehumidifier: dehRaw, humidifier: humRaw };
  const modes = {};
  for (const cfg of MODE_CONFIGS) {
    modes[cfg.kind] = buildMode(cfg.kind, raws[cfg.kind]);
    modes[cfg.kind].label = cfg.label;
  }
  const weeks = Array.from(new Set(Object.keys(modes).map((k) => modes[k].question.week_start))).sort();
  const fetchedAt = new Date().toISOString();
  const cat = catRaw.category || {};
  return {
    site: {
      name: "물 시계",
      tagline: "폰이 제습기 물통이 된다 — 밤 8시간, 물이 어디까지 차나",
      url: SITE,
      genrank: "https://www.genrank.com/",
      genrank_ko: GR_KO,
      repo: "https://github.com/jinha4826-ship-it/water-clock",
      generated_at: fetchedAt,
      weeks: weeks,
    },
    tariff: TARIFF,
    category: {
      key: cat.key || "products-home-air",
      name_ko: cat.name_ko || "홈에어",
      name_en: cat.name_en || null,
      url: GR_KO + "/c/" + (cat.key || "products-home-air"),
      leaders: cat.leaders || [],
      brands: cat.brands === undefined ? null : cat.brands,
    },
    questions: (qsRaw.questions || []).map((q) => ({ slug: q.slug, text: q.text, status: q.status })),
    runs: (runsRaw.runs || []).map((r) => ({ week_start: r.week_start, status: r.status, questions_completed: r.questions_completed, questions_total: r.questions_total })),
    models_ai: (modelsRaw.models || []).map((m) => ({ id: m.model_id, name: m.name, provider: m.provider, weight: m.weight })),
    modes: modes,
    week_key: modes.dehumidifier.question.week_start + "_" + modes.humidifier.question.week_start,
    live: {
      source: SOURCE + " API v2",
      api_base: API_BASE,
      endpoints: [
        "/questions/home-air-best-humidity/results?language=ko",
        "/questions/home-air-best-humidity-2/results?language=ko",
        "/categories/products-home-air/questions?language=ko&limit=100",
        "/categories/products-home-air?language=ko",
        "/runs?language=ko&weeks=6",
        "/models?language=ko",
      ],
      fetched_at: fetchedAt,
    },
  };
}

/* ───────────────────────── 계산 (snapshot.py 와 같은 식) ───────────────────────── */

function round1(x) { return Math.round(x * 10) / 10; }

function wonBill(kwh) {
  kwh = Math.max(0, Number(kwh));
  if (!kwh) return 0;
  const t = TARIFF;
  let energy = 0, prev = 0;
  for (const b of t.blocks) {
    const up = b.up_to === null || b.up_to === undefined ? kwh : Math.min(kwh, b.up_to);
    if (up > prev) { energy += (up - prev) * b.rate; prev = up; }
  }
  let basic = 910;
  for (const b of t.basic) {
    if (b.up_to === null || b.up_to === undefined || kwh <= b.up_to) { basic = b.won; break; }
  }
  const sub = basic + energy + kwh * t.climate_rate + kwh * t.fuel_rate;
  const total = sub * (1 + t.vat) + sub * t.fund;
  return Math.floor(total / t.round_down_won) * t.round_down_won;
}

/** API 답 원문에서 확인한 quote 안의 숫자를 읽는다 (지속 시간 계산의 입력). */
function quoteNumbers(kind, quote) {
  const out = {};
  if (kind === "dehumidifier") {
    const d = quote.match(/하루 제습량(?:은|\s)*([0-9.]+)\s*L/) || quote.match(/([0-9.]+)\s*L\s*대용량 제습/);
    const tk = quote.match(/물통은\s*([0-9.]+)\s*L/) || quote.match(/([0-9.]+)\s*L\s*넉넉한 물통/);
    if (d) out.daily_l = parseFloat(d[1]);
    if (tk) out.tank_l = parseFloat(tk[1]);
  } else {
    const tk = quote.match(/([0-9.]+)\s*L/);
    const rt = quote.match(/가습량\s*([0-9.]+)/);
    if (tk) out.tank_l = parseFloat(tk[1]);
    if (rt) out.rate_ml_h = parseFloat(rt[1]);
  }
  return out;
}

function answerStats(responses, kind) {
  const total = responses.length;
  const both = [], empties = [], energy = [], won = [];
  for (const r of responses) {
    const t = r.response_text || "";
    const name = r.model_name || r.model_id;
    if (kind === "dehumidifier") {
      const hasTank = /물통[^.\n]{0,18}?\d+(?:\.\d+)?\s*(?:L|리터)|수조[^.\n]{0,10}?\d/.test(t);
      const hasCap = /(?:제습량|제습능력|대용량 제습|리터 제습|\d+\s*L\s*대용량)/.test(t) && /\d+(?:\.\d+)?\s*(?:L|l|리터)/.test(t);
      if (hasTank && hasCap) both.push(name);
    } else {
      const hasTank = /(?:물통|수조|용량)[^.\n]{0,16}?\d+(?:\.\d+)?\s*(?:L|리터)|\d+(?:\.\d+)?\s*L\s*(?:물통|수조|대용량|용량)/.test(t);
      const hasRate = /\d+(?:\.\d+)?\s*(?:ml|mL|cc)\s*\/?\s*(?:h|시간)?/.test(t);
      if (hasTank && hasRate) both.push(name);
    }
    if (/비[우움][^.\n]{0,25}\d+\s*(?:번|회)|\d+\s*(?:번|회)[^.\n]{0,20}비[우움]/.test(t)) empties.push(name);
    if (/효율/.test(t)) energy.push(name);
    if (/전기(?:세|요금)[^.\n]{0,30}\d[\d,]*\s*원|월[^.\n]{0,10}전기요금[^.\n]{0,16}\d[\d,]*\s*원/.test(t)) won.push(name);
  }
  return {
    answers_total: total,
    answers_calculating_both: both.length,
    answers_calculating_both_names: both,
    answers_stating_empties: empties.length,
    answers_stating_empties_names: empties,
    answers_mentioning_efficiency: energy.length,
    answers_mentioning_efficiency_names: energy,
    answers_giving_won_bill: won.length,
    answers_giving_won_bill_names: won,
  };
}

function buildMode(kind, raw) {
  const responses = (raw.responses || []).map((r) => Object.assign({}, r));
  const names = {};
  for (const m of raw.models || []) names[m.model_id] = m.name;
  for (const r of responses) r.model_name = names[r.model_id] || r.model_id;
  const allText = responses.map((r) => r.response_text || "").join("\n");
  const specs = kind === "dehumidifier" ? DEHUM_SPECS : HUMID_SPECS;
  const outModels = [];
  for (const sp of specs) {
    // ① GenRank API 응답 원문에 이 모델의 답 문장(quote)이 실제로 있는지 확인
    if (!allText.includes(sp.quote)) {
      throw new ApiError(502, "QUOTE_NOT_FOUND", "GenRank 답 원문에서 인용 문장을 찾지 못했습니다: " + sp.id);
    }
    const fromNamed = responses.some((r) => r.model_id === sp.ai_model && (r.response_text || "").includes(sp.quote));
    if (!fromNamed) {
      throw new ApiError(502, "QUOTE_SOURCE_MISMATCH", "인용 문장이 지정한 AI 답(" + sp.ai_model + ")에 없습니다: " + sp.id);
    }
    const m = Object.assign({}, sp);
    delete m.ai_model;
    const nums = quoteNumbers(kind, sp.quote); // ② 원문에서 읽은 숫자
    if (kind === "dehumidifier") {
      m.daily_l = nums.daily_l || sp.daily_l;
      m.ai_tank_l = nums.tank_l || sp.tank_l;
      m.tank_l = sp.tank_l; // 제조사 공표 물통(위닉스 12L 는 설명서 3.0L 로 바로잡음)
      m.duration_min = Math.floor(24 * 60 * m.tank_l / m.daily_l + 1e-9);
      m.ai_duration_min = Math.floor(24 * 60 * m.ai_tank_l / m.daily_l + 1e-9);
      m.empties_per_day = round1(m.daily_l / m.tank_l);
      m.kwh_month_8h = round1(m.watt * 8 * 30 / 1000);
      m.bill_month_8h = wonBill(m.kwh_month_8h);
    } else {
      m.tank_l = nums.tank_l || sp.tank_l;
      m.rate_ml_h = nums.rate_ml_h || sp.rate_ml_h;
      m.duration_min = Math.floor(m.tank_l * 1000 / m.rate_ml_h * 60 + 1e-9);
      m.empties_per_day = round1(24 * 60 / m.duration_min);
      if (m.watt) {
        m.kwh_month_8h = round1(m.watt * 8 * 30 / 1000);
        m.bill_month_8h = wonBill(m.kwh_month_8h);
      }
    }
    m.duration_h = round1(m.duration_min / 60);
    m.refills_for_8h = Math.max(0, Math.ceil(480 / m.duration_min) - 1);
    m.url = "/d/" + m.id + "/";
    m.tank_verified = !(m.ai_tank_l && Math.abs(m.ai_tank_l - m.tank_l) > 1e-6);
    outModels.push(m);
  }
  const stats = answerStats(responses, kind);
  stats.models_calculated = outModels.length;
  stats.models_named = outModels.length + (kind === "dehumidifier" ? DEHUM_NAMED_NO_TANK.length : 0);
  stats.fail_8h = outModels.filter((m) => m.duration_min < 480).length;
  stats.exact_8h = outModels.filter((m) => m.duration_min === 480).length;
  stats.pass_8h = outModels.filter((m) => m.duration_min > 480).length;
  stats.fail_8h_ai_numbers = outModels.filter((m) => (m.ai_duration_min || m.duration_min) < 480).length;
  stats.mismatched_tank_models = outModels.filter((m) => !m.tank_verified).map((m) => m.name);
  stats.measured_week = raw.week_start;
  stats.measured_at = (raw.meta || {}).measured_at;
  stats.methodology_version = raw.methodology_version;
  const q = raw.question || {};
  const responsesPub = responses.map((r) => ({
    model_id: r.model_id, model_name: r.model_name, measured_at: r.measured_at, route: r.route,
  }));
  return {
    kind: kind,
    question: {
      slug: q.slug, text: q.text, status: q.status,
      url: GR_KO + "/q/" + q.slug + "/",
      week_start: raw.week_start,
      measured_at: stats.measured_at,
      methodology_version: stats.methodology_version,
    },
    responses: responsesPub,
    stats: stats,
    models: outModels,
    named_without_numbers: kind === "dehumidifier" ? DEHUM_NAMED_NO_TANK : [],
  };
}

/* ───────────────────────── 응답 유틸 ───────────────────────── */

function json(obj, status = 200, headers = {}) {
  return new Response(JSON.stringify(obj), {
    status: status,
    headers: Object.assign({
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    }, headers),
  });
}
