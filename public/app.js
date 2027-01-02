/* 「물 시계」 — 첫 화면 물통 애니메이션·모델 전환·저장·.ics·전기요금.
   정적 HTML(첫 화면 기본값 = 신일 슬림 13L · 02:41)을 그대로 두고, 이 파일이 상호작용만 맡는다.
   데이터는 같은 도메인의 Pages Function /api/snapshot(worker/worker.js → GenRank.com API v2 실시간 호출)을
   먼저 부르고, 실패하면 정적 스냅샷 /data/water-clock.json 으로 폴백한다. 느림·오류·빈 결과는 배너와 '다시 시도'로 처리한다. */
(function () {
  "use strict";
  var PREFS_KEY = "water-clock-prefs-v1";
  var bootEl = document.getElementById("wc-boot");
  var BOOT = null;
  try { BOOT = JSON.parse(bootEl ? bootEl.textContent : "null"); } catch (e) { BOOT = null; }

  var state = {
    data: BOOT,
    mode: "dehumidifier",
    modelId: { dehumidifier: null, humidifier: null },
    bedtime: "23:00",
    nightH: 8,
    baseKwh: 0,
    running: false,
    fetchToken: 0,
    fetchedWeek: null,
    empty: false
  };
  var DEFAULTS = {
    dehumidifier: (BOOT && BOOT.modes.dehumidifier.models[0] && BOOT.modes.dehumidifier.models[0].id) || "shinil-slim-13l",
    humidifier: (BOOT && BOOT.modes.humidifier.models[0] && BOOT.modes.humidifier.models[0].id) || "rezen-puremist-h05"
  };
  state.modelId.dehumidifier = DEFAULTS.dehumidifier;
  state.modelId.humidifier = DEFAULTS.humidifier;

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function loadPrefs() {
    try {
      var p = JSON.parse(localStorage.getItem(PREFS_KEY) || "null");
      if (!p) return;
      if (p.mode === "dehumidifier" || p.mode === "humidifier") state.mode = p.mode;
      if (p.modelId) {
        if (p.modelId.dehumidifier) state.modelId.dehumidifier = p.modelId.dehumidifier;
        if (p.modelId.humidifier) state.modelId.humidifier = p.modelId.humidifier;
      }
      if (/^\d{2}:\d{2}$/.test(p.bedtime || "")) state.bedtime = p.bedtime;
      if ([6, 8, 10].indexOf(p.nightH) >= 0) state.nightH = p.nightH;
      if ([0, 150, 250, 350, 450].indexOf(p.baseKwh) >= 0) state.baseKwh = p.baseKwh;
    } catch (e) {}
  }
  function savePrefs() {
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify({
        mode: state.mode, modelId: state.modelId, bedtime: state.bedtime, nightH: state.nightH, baseKwh: state.baseKwh
      }));
    } catch (e) {}
  }

  function modes() { return state.data && state.data.modes ? state.data.modes : null; }
  function modeData(k) { var m = modes(); return m ? m[k || state.mode] : null; }
  function models(k) { var md = modeData(k); return md && md.models ? md.models : []; }
  function currentModel() {
    var list = models(state.mode);
    for (var i = 0; i < list.length; i++) if (list[i].id === state.modelId[state.mode]) return list[i];
    return list[0];
  }
  function tariff() { return (state.data && state.data.tariff) || (BOOT && BOOT.tariff); }

  // ── 시각·계산 ──
  function parseStart(s) { var a = String(s || "23:00").split(":"); return (parseInt(a[0], 10) || 0) * 60 + (parseInt(a[1], 10) || 0); }
  function fmtClock(total) {
    total = ((total % 1440) + 1440) % 1440;
    var h = Math.floor(total / 60), m = Math.floor(total % 60);
    return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m;
  }
  function hm(min) {
    min = Math.round(min);
    var h = Math.floor(min / 60), m = min % 60;
    if (h && m) return h + "시간 " + m + "분";
    if (h) return h + "시간";
    return m + "분";
  }
  function fmtL(v) { return (Math.round(v * 100) / 100) + "L"; }
  function num1(v) { return (Math.round(v * 10) / 10).toFixed(1); }
  function won(n) { return Math.round(n).toLocaleString("ko-KR") + "원"; }

  function facts(model) {
    var dur = model.duration_min;
    var nightMin = state.nightH * 60;
    var startMin = parseStart(state.bedtime);
    var stop = fmtClock(startMin + dur);
    var wake = fmtClock(startMin + nightMin);
    var frac = Math.min(nightMin, dur) / dur;
    var verdict, badge, progress, sub1, sub2;
    if (dur < nightMin) {
      verdict = "fail";
      badge = "밤 " + state.nightH + "시간 못 버팀 · " + hm(nightMin - dur) + " 일찍";
      progress = "밤이 끝나는 " + wake + " 전에 " + stop + "에 멈춥니다 — " + hm(nightMin - dur) + " 일찍.";
      sub1 = esc(state.bedtime) + "에 켜면 <span class=\"em\">" + esc(hm(dur)) + "</span> 뒤, 물통 " + esc(fmtL(model.tank_l)) + "가 찹니다.";
    } else if (dur === nightMin) {
      verdict = "exact";
      badge = "밤 " + state.nightH + "시간에 딱 참";
      progress = "밤이 끝나는 " + wake + "와 같은 시각에 물통이 찹니다.";
      sub1 = esc(state.bedtime) + "에 켜면 <span class=\"em\">" + esc(hm(dur)) + "</span> 뒤 물통이 가득 찹니다.";
    } else {
      verdict = "pass";
      badge = "밤새 버팀 · " + hm(dur - nightMin) + " 더 남음";
      progress = "밤이 끝나는 " + wake + "에 물통이 <b>" + Math.round(frac * 100) + "%</b> 차 있습니다 — 밤새 버팀.";
      sub1 = esc(state.bedtime) + "에 켜면 물통은 <span class=\"em\">" + esc(stop) + "</span>에 차고, 밤 " + state.nightH +
        "시간(" + esc(wake) + ")이 끝날 때 <span class=\"em\">" + Math.round(frac * 100) + "%</span> 차 있습니다.";
    }
    sub2 = "하루 " + num1(model.empties_per_day) + "번 비움 · 지속 " + hm(dur) +
      (model.watt ? " · 월 전기요금 " + won(bill(model.watt * state.nightH * 30 / 1000 + state.baseKwh) - bill(state.baseKwh)) : "");
    return { stop: stop, wake: wake, frac: frac, verdict: verdict, badge: badge, progress: progress, sub1: sub1, sub2: sub2, dur: dur, nightMin: nightMin };
  }

  // ── 한전 주택용(저압) 2026 — build.py 와 같은 식 ──
  function bill(kwh) {
    var t = tariff();
    if (!t || kwh <= 0) return 0;
    var energy = 0, prev = 0;
    for (var i = 0; i < t.blocks.length; i++) {
      var b = t.blocks[i];
      var up = b.up_to == null ? kwh : Math.min(kwh, b.up_to);
      if (up > prev) { energy += (up - prev) * b.rate; prev = up; }
    }
    var basic = 910;
    for (var j = 0; j < t.basic.length; j++) {
      if (t.basic[j].up_to == null || kwh <= t.basic[j].up_to) { basic = t.basic[j].won; break; }
    }
    var sub = basic + energy + kwh * t.climate_rate + kwh * t.fuel_rate;
    var total = sub + sub * t.vat + sub * t.fund;
    return Math.floor(total / t.round_down_won) * t.round_down_won;
  }
  function billBreakdown(kwh) {
    var t = tariff();
    var out = { kwh: kwh, blocks: [], basic: 0, energy: 0, climate: 0, fuel: 0, vatfund: 0, total: 0 };
    if (!t || kwh <= 0) return out;
    var energy = 0, prev = 0;
    for (var i = 0; i < t.blocks.length; i++) {
      var b = t.blocks[i];
      var up = b.up_to == null ? kwh : Math.min(kwh, b.up_to);
      if (up > prev) { out.blocks.push({ from: prev, to: up, rate: b.rate, won: (up - prev) * b.rate }); energy += (up - prev) * b.rate; prev = up; }
    }
    var basic = 910;
    for (var j = 0; j < t.basic.length; j++) { if (t.basic[j].up_to == null || kwh <= t.basic[j].up_to) { basic = t.basic[j].won; break; } }
    var sub = basic + energy + kwh * t.climate_rate + kwh * t.fuel_rate;
    out.basic = basic; out.energy = energy; out.climate = kwh * t.climate_rate; out.fuel = kwh * t.fuel_rate;
    out.vatfund = sub * t.vat + sub * t.fund;
    out.total = Math.floor((sub + sub * t.vat + sub * t.fund) / t.round_down_won) * t.round_down_won;
    return out;
  }

  // ── 물통 SVG (build.py 와 같은 도형) ──
  var GX = 26, GW = 84, GTOP = 12, GBOT = 248, WTOP = 20, WBOT = 248, GH = WBOT - WTOP;
  function niceStep(tankL) {
    var cands = [0.25, 0.5, 1, 1.5, 2, 2.5, 3, 4, 5];
    for (var i = 0; i < cands.length; i++) if (tankL / cands[i] <= 5.0) return cands[i];
    return 5;
  }
  function tankMarkup(model, frac, stopLabel, uid) {
    var tankL = model.tank_l;
    frac = Math.max(0, Math.min(1, frac));
    var wy = WBOT - frac * GH;
    var wh = Math.max(0, frac * GH);
    var clip = "clip-" + uid;
    var glass = "M" + GX + " " + GTOP + " H" + (GX + GW) + " V" + (GBOT - 12) + " A12 12 0 0 1 " + (GX + GW - 12) + " " + GBOT +
      " H" + (GX + 12) + " A12 12 0 0 1 " + GX + " " + (GBOT - 12) + " Z";
    var step = niceStep(tankL), ticks = "", v = 0;
    while (v <= tankL + 1e-6) {
      var y = WBOT - (v / tankL) * GH;
      var major = Math.abs(v - Math.round(v)) < 1e-6 || (Math.abs(v * 2 - Math.round(v * 2)) < 1e-6 && step >= 1);
      ticks += '<line class="tick' + (major ? " major" : "") + '" x1="' + GX + '" y1="' + y.toFixed(1) + '" x2="' + (GX + (major ? 12 : 7)) + '" y2="' + y.toFixed(1) + '"/>';
      if (major) {
        var lab = (Math.abs(v - Math.round(v)) < 1e-6 ? String(Math.round(v)) : String(Math.round(v * 100) / 100)) + "L";
        ticks += '<text class="tick-label" x="' + (GX - 4) + '" y="' + (y + 3.2).toFixed(1) + '" text-anchor="end">' + esc(lab) + '</text>';
      }
      v += step;
    }
    var tagW = Math.max(30, stopLabel.length * 6.2 + 8);
    var tagY = (wy - 18 > WTOP + 4) ? wy - 18 : wy + 4;
    var stop = "";
    if (frac > 0.01) {
      stop = '<line class="stop-mark" x1="' + (GX - 4) + '" y1="' + wy.toFixed(1) + '" x2="' + (GX + GW + 4) + '" y2="' + wy.toFixed(1) + '"/>' +
        '<rect x="' + (GX + 6) + '" y="' + tagY.toFixed(1) + '" width="' + tagW.toFixed(1) + '" height="14" fill="rgb(243,245,242)" stroke="none" opacity="0.92"/>' +
        '<text class="stop-tag" x="' + (GX + 10) + '" y="' + (tagY + 10.5).toFixed(1) + '">' + esc(stopLabel) + '</text>';
    }
    var aria = esc(model.name + " 물통 " + tankL.toFixed(1) + "L, 지금 수위 " + Math.round(frac * 100) + "%, " + stopLabel);
    return '<svg class="tank" viewBox="0 0 132 262" role="img" aria-label="' + aria + '">' +
      '<defs><clipPath id="' + clip + '"><path d="' + glass + '"/></clipPath></defs>' +
      '<path class="glass" d="' + glass + '"/>' +
      '<line class="rim" x1="' + (GX - 10) + '" y1="' + GTOP + '" x2="' + (GX + GW + 10) + '" y2="' + GTOP + '"/>' +
      '<g clip-path="url(#' + clip + ')">' +
      '<rect class="water" id="' + uid + '-water" x="' + GX + '" y="' + wy.toFixed(1) + '" width="' + GW + '" height="' + wh.toFixed(1) + '"/>' +
      '<line class="surface" id="' + uid + '-surface" x1="' + GX + '" y1="' + wy.toFixed(1) + '" x2="' + (GX + GW) + '" y2="' + wy.toFixed(1) + '"/>' +
      '</g><circle class="drop" cx="' + (GX + GW / 2) + '" cy="' + (WTOP - 30) + '" r="3"/>' + ticks + stop + '</svg>';
  }
  function paintTank(model, frac, stopLabel) {
    var col = document.querySelector(".tank-col");
    if (!col) return;
    var old = col.querySelector("svg.tank");
    if (!old) return;
    var tmp = document.createElement("div");
    tmp.innerHTML = tankMarkup(model, frac, stopLabel, "main");
    var svg = tmp.firstChild;
    if (state.running) svg.classList.add("is-running");
    old.parentNode.replaceChild(svg, old);
  }
  function setWater(svg, frac) {
    if (!svg) return;
    var wy = WBOT - Math.max(0, Math.min(1, frac)) * GH;
    var wh = Math.max(0, Math.min(1, frac)) * GH;
    var w = svg.querySelector("#main-water"), s = svg.querySelector("#main-surface");
    if (w) { w.setAttribute("y", wy.toFixed(1)); w.setAttribute("height", wh.toFixed(1)); }
    if (s) { s.setAttribute("y1", wy.toFixed(1)); s.setAttribute("y2", wy.toFixed(1)); }
  }
  function stopLabelOf(f) {
    return f.verdict === "fail" ? f.stop + " 멈춤" : f.wake + " 밤 끝";
  }

  // ── 배너 ──
  function setNote(msg, opts) {
    var n = $("note");
    if (!n) return;
    opts = opts || {};
    if (!msg) { n.hidden = true; n.innerHTML = ""; n.className = "note"; return; }
    n.hidden = false;
    n.className = "note" + (opts.error ? " is-error" : "");
    n.innerHTML = "<span>" + esc(msg) + "</span>" +
      (opts.retry ? ' <button type="button" data-act="retry">다시 시도</button>' : "");
  }

  // ── 렌더 ──
  function render(opts) {
    opts = opts || {};
    var md = modeData();
    var model = currentModel();
    if (!model || !md) return;
    var f = facts(model);
    var stats = md.stats || {};
    var hook = $("hook");
    if (hook) {
      hook.innerHTML = state.mode === "dehumidifier"
        ? "AI가 추천한 제습기가 밤 8시간을 버틸지, 물통이 차서 멈추는 시각을 계산합니다."
        : "AI가 추천한 가열식 가습기 물통이 몇 시에 비는지 계산합니다.";
    }
    if ($("modelName")) $("modelName").textContent = model.name;
    if ($("modelNo")) $("modelNo").textContent = model.model_no || "";
    if ($("stopTime")) $("stopTime").textContent = f.stop;
    if ($("subLine")) $("subLine").innerHTML = f.sub1 + '<span class="muted" id="subLine2">' + esc(f.sub2) + "</span>";
    var badge = $("verdictBadge");
    if (badge) { badge.textContent = f.badge; badge.className = "badge" + (f.verdict === "fail" ? " fail" : ""); }
    if (!opts.keepProgress && $("progressLine")) $("progressLine").innerHTML = f.progress;
    if ($("tankCap")) $("tankCap").textContent = "물통 " + fmtL(model.tank_l) + " · " + (md.label || "");
    paintTank(model, f.frac, stopLabelOf(f));
    renderNextActions(model, f);
    var sel = $("modelSel");
    if (sel) {
      if (opts.rebuildSelect !== false) {
        sel.innerHTML = models(state.mode).map(function (m) {
          return '<option value="' + esc(m.id) + '"' + (m.id === model.id ? " selected" : "") + ">" + esc(m.name) + " — " + m.duration_h.toFixed(1) + "h</option>";
        }).join("");
      }
      sel.value = model.id;
      sel.disabled = state.empty;
    }
    var bt = $("bedtime");
    if (bt && bt.value !== state.bedtime) bt.value = state.bedtime;
    var chips = document.querySelectorAll(".night-chips button");
    for (var i = 0; i < chips.length; i++) chips[i].setAttribute("aria-pressed", String(parseInt(chips[i].getAttribute("data-night"), 10) === state.nightH));
    if ($("runBtn")) $("runBtn").textContent = "밤 " + state.nightH + "시간 켜기";
    var icsNote = $("icsNote");
    if (icsNote) {
      var alarmMin = parseStart(state.bedtime) + f.dur - 15;
      icsNote.textContent = fmtClock(alarmMin) + "에 울림 · 기기 캘린더에 추가";
    }
    // 모드별 블록 표시/숨김
    var blocks = document.querySelectorAll("[data-mode-block]");
    for (var b = 0; b < blocks.length; b++) blocks[b].hidden = blocks[b].getAttribute("data-mode-block") !== state.mode;
    var rackBlocks = document.querySelectorAll("[data-rack-block]");
    for (var r = 0; r < rackBlocks.length; r++) rackBlocks[r].hidden = state.empty || rackBlocks[r].getAttribute("data-rack-block") !== state.mode;
    var rows = document.querySelectorAll(".rack-row");
    for (var q = 0; q < rows.length; q++) {
      var on = rows[q].getAttribute("data-model") === model.id && rows[q].getAttribute("data-rack") === state.mode;
      rows[q].setAttribute("aria-pressed", String(on));
    }
    var mBtns = document.querySelectorAll(".mode-switch button");
    for (var k = 0; k < mBtns.length; k++) mBtns[k].setAttribute("aria-pressed", String(mBtns[k].getAttribute("data-mode") === state.mode));
    renderLedger(model);
    if (state.empty) {
      var rb = document.querySelector('[data-rack-block="' + state.mode + '"]');
      if (rb) rb.hidden = true;
    }
  }

  // ── 다음 행동: 같은 밤 버티는 대안 모델 · 비교표 · 제조사 제원 · GenRank 질문 ──
  function renderNextActions(model, f) {
    var alt = $("naAlt");
    if (!alt) return;
    var nightMin = state.nightH * 60;
    var list = models(state.mode);
    var alts = list.filter(function (m) { return m.duration_min >= nightMin && m.id !== model.id; });
    var html = '<span class="na-label">같은 밤 ' + state.nightH + '시간 버티는 대안:</span> ';
    if (alts.length) {
      html += alts.map(function (m) {
        return '<button type="button" class="na-chip" data-pick-model="' + esc(m.id) + '">' + esc(m.name) + ' · ' + m.duration_h.toFixed(1) + 'h</button>';
      }).join(" ");
    } else if (f.verdict !== "fail") {
      html += '<span class="muted">이 모델이 밤 ' + state.nightH + '시간을 버팁니다</span>';
    } else {
      html += '<span class="muted">이 목록에서 밤 ' + state.nightH + '시간을 버티는 모델이 없습니다</span>';
    }
    html += ' <a class="na-more" href="#rack">물통 ' + list.length + '개 나란히 비교 ↓</a>';
    alt.innerHTML = html;
    var spec = $("naSpec");
    if (spec) spec.setAttribute("href", "/d/" + model.id + "/");
    var src = $("naSrc");
    if (src && modeData() && modeData().question) src.setAttribute("href", modeData().question.url);
    var rack = $("naRack");
    if (rack) rack.textContent = "물통 " + list.length + "개 비교표";
  }

  function renderLedger(model) {
    var body = $("ledgerBody"), title = $("ledgerTitle");
    if (!body) return;
    if (title) title.textContent = model.name + (model.watt ? " · " + model.watt + "W" : " · 소비전력 스펙 없음");
    if (!model.watt) {
      body.innerHTML = '<tr><td style="color:var(--muted)">이 모델은 공개된 소비전력 스펙이 없어 전기요금을 계산하지 않습니다.</td></tr>';
      return;
    }
    var kwh = model.watt * state.nightH * 30 / 1000;
    var b0 = billBreakdown(state.baseKwh);
    var b = billBreakdown(state.baseKwh + kwh);
    var rows = "";
    rows += "<tr><th>소비전력 × 밤 " + state.nightH + "시간 × 30일</th><td>" + model.watt + "W → " + num1(kwh) + " kWh</td></tr>";
    if (state.baseKwh) rows += "<tr><th>집 전체 월 사용량(다른 가전 포함)</th><td>" + state.baseKwh + " kWh + " + num1(kwh) + " kWh = " + num1(state.baseKwh + kwh) + " kWh</td></tr>";
    rows += "<tr><th>기본요금</th><td>" + won(b.basic) + "</td></tr>";
    b.blocks.forEach(function (blk) {
      rows += "<tr><th>전력량요금 (" + blk.from + "~" + blk.to + " kWh × " + blk.rate.toFixed(1) + "원)</th><td>" + won(blk.won) + "</td></tr>";
    });
    rows += "<tr><th>기후환경요금 (" + num1(kwh) + " kWh × 9원)</th><td>" + won(b.climate) + "</td></tr>";
    rows += "<tr><th>연료비조정 (" + num1(kwh) + " kWh × 5원)</th><td>" + won(b.fuel) + "</td></tr>";
    rows += "<tr><th>부가세 10% + 전력산업기반기금 2.7%</th><td>" + won(b.vatfund) + "</td></tr>";
    if (state.baseKwh) {
      rows += '<tr class="total"><th>다른 가전과 합친 달 전체 요금</th><td>' + won(b.total) + "</td></tr>";
      rows += '<tr class="total"><th>이 기기 몫 (합친 요금 − 기존 요금)</th><td>+' + won(b.total - b0.total) + "</td></tr>";
    } else {
      rows += '<tr class="total"><th>이 기기만 쓴 달 월 전기요금</th><td>' + won(b.total) + "</td></tr>";
    }
    body.innerHTML = rows;
  }

  // ── 물통 채우기 애니메이션 ──
  function runTank() {
    var model = currentModel();
    if (!model) return;
    var f = facts(model);
    var svg = document.querySelector(".tank-col svg.tank");
    var btn = $("runBtn"), pl = $("progressLine");
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!svg || reduce || state.running) { if (pl) pl.innerHTML = f.progress; return; }
    paintTank(model, 0, stopLabelOf(f));
    svg = document.querySelector(".tank-col svg.tank");
    svg.classList.add("is-running");
    if (btn) btn.classList.add("is-running");
    state.running = true;
    var total = state.nightH === 6 ? 1900 : (state.nightH === 10 ? 3000 : 2400);
    var t0 = (window.performance && performance.now) ? performance.now() : Date.now();
    var startMin = parseStart(state.bedtime);
    function frame(now) {
      var p = Math.min(1, (now - t0) / total);
      var tMin = p * f.nightMin;
      var filledMin = Math.min(tMin, f.dur);
      setWater(svg, filledMin / f.dur);
      if (pl) {
        var pct = Math.round(filledMin / f.dur * 100);
        var clock = fmtClock(startMin + tMin);
        pl.textContent = state.bedtime + " → " + clock + " · 물통 " + pct + "%" + (tMin >= f.dur ? " · 여기서 멈춤" : " · 차는 중");
      }
      if (p < 1) {
        requestAnimationFrame(frame);
      } else {
        state.running = false;
        if (btn) btn.classList.remove("is-running");
        render();
      }
    }
    requestAnimationFrame(frame);
  }

  // ── .ics 캘린더 파일 ──
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function icsStamp(date) {
    return date.getFullYear() + pad2(date.getMonth() + 1) + pad2(date.getDate()) + "T" + pad2(date.getHours()) + pad2(date.getMinutes()) + "00";
  }
  function buildIcs(model) {
    var f = facts(model);
    var now = new Date();
    var startMin = parseStart(state.bedtime) + f.dur;
    var ev = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0);
    ev.setMinutes(startMin);
    if (ev.getTime() <= now.getTime()) ev.setDate(ev.getDate() + 1);
    var end = new Date(ev.getTime() + 15 * 60000);
    var uid = "water-clock-" + model.id + "-" + ev.getTime() + "@water-clock.pages.dev";
    var title = "물통 참 15분 전 — " + model.name;
    var desc = state.bedtime + "에 켜면 " + hm(f.dur) + " 뒤 " + f.stop + "에 물통(" + fmtL(model.tank_l) + ")이 찹니다. 미리 비우세요.";
    var lines = [
      "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//water-clock//mul-sigye//KO", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
      "BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z"),
      "DTSTART:" + icsStamp(ev), "DTEND:" + icsStamp(end),
      "SUMMARY:" + title, "DESCRIPTION:" + desc,
      "BEGIN:VALARM", "TRIGGER:-PT15M", "ACTION:DISPLAY", "DESCRIPTION:" + model.name + " 물통이 15분 뒤 찹니다 (" + f.stop + ")",
      "END:VALARM", "END:VEVENT", "END:VCALENDAR"
    ];
    return { text: lines.join("\r\n") + "\r\n", filename: "water-clock-" + model.id + "-" + f.stop.replace(":", "") + ".ics", stop: f.stop };
  }
  function downloadIcs() {
    var model = currentModel();
    if (!model) return;
    var ics = buildIcs(model);
    var blob = new Blob(["\uFEFF" + ics.text], { type: "text/calendar;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url; a.download = ics.filename; a.rel = "noopener";
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1500);
    setNote("캘린더 파일을 내려받았습니다 — " + model.name + " 물통이 " + ics.stop + "에 찹니다. 알림은 15분 전(" + fmtClock(parseStart(state.bedtime) + model.duration_min - 15) + ")에 울립니다. 받은 .ics를 열어 캘린더에 추가하세요.", {});
  }

  // ── 스냅샷 불러오기: /api/snapshot(실시간 API v2) → 실패 시 /data/water-clock.json 정적 폴백 ──
  var API_URL = "/api/snapshot";
  var STATIC_URL = "/data/water-clock.json";
  function fetchJson(url, signal) {
    return fetch(url, { cache: "no-store", signal: signal }).then(function (res) {
      if (!res || !res.ok) throw new Error("HTTP " + (res ? res.status : "?") + " " + url);
      return res.json();
    });
  }
  function loadData(silent) {
    var token = ++state.fetchToken;
    var params = new URLSearchParams(location.search);
    var forced = params.get("state");
    if (!("fetch" in window) || !/^https?:$/.test(location.protocol)) {
      if (forced === "error") { setNote("이번 주 스냅샷을 불러오지 못했습니다 (오류). 첫 화면에 포함된 기본값(신일 슬림 13L · 02:41)으로 계속 표시합니다.", { error: true, retry: true }); return; }
      return;
    }
    var slowT = setTimeout(function () {
      if (token !== state.fetchToken) return;
      setNote("불러오는 중… 첫 화면에 포함된 이번 주 스냅샷을 먼저 보여 드립니다.");
    }, 1200);
    var verySlowT = setTimeout(function () {
      if (token !== state.fetchToken) return;
      setNote("응답이 느립니다 — 첫 화면에 포함된 이번 주 스냅샷으로 계속 표시합니다 (측정 주 " +
        (modeData() && modeData().question ? modeData().question.week_start : "—") + ").", { retry: true });
    }, 6000);
    var ctrl = new AbortController();
    var hardT = setTimeout(function () { ctrl.abort(); }, 9000);
    var delay = (forced === "error")
      ? Promise.reject(new Error("HTTP 503 (state=error 재현)"))
      : (forced === "slow" ? new Promise(function (res) { setTimeout(res, 7200); }) : Promise.resolve());
    var fetcher = delay.then(function () {
      // ① GenRank.com API v2 를 실시간으로 부르는 Pages Function /api/snapshot
      return fetchJson(API_URL, ctrl.signal).then(function (j) {
        state.source = "live";
        state.fallbackReason = "";
        return j;
      }).catch(function (apiErr) {
        // ② 실패하면 첫 HTML에 들어 있는 정적 스냅샷으로 폴백 (다시 시도 버튼으로 재요청)
        state.source = "static";
        state.fallbackReason = String((apiErr && apiErr.message) || apiErr).slice(0, 60);
        return fetchJson(STATIC_URL, ctrl.signal).then(function (j) { j.live = null; return j; });
      });
    });
    fetcher.then(function (j) {
      clearTimeout(slowT); clearTimeout(verySlowT); clearTimeout(hardT);
      if (token !== state.fetchToken) return;
      if (forced === "empty") j = { modes: { dehumidifier: { models: [] }, humidifier: { models: [] } } };
      var ok = j && j.modes && j.modes.dehumidifier && j.modes.dehumidifier.models && j.modes.dehumidifier.models.length;
      if (!ok) {
        state.empty = true;
        setNote("이번 주 스냅샷에 계산할 모델이 아직 없습니다(빈 결과). 첫 화면의 지난 스냅샷 기준(신일 슬림 13L · 02:41)을 그대로 보여 드립니다. GenRank.com 질문 페이지에서 새 측정 주를 확인하세요.", { retry: true });
        render();
        return;
      }
      state.empty = false;
      state.data = j;
      var week = j.modes.dehumidifier.question.week_start;
      if (state.source === "live" && j.live && j.live.source) {
        setNote("GenRank.com API v2 실시간 응답으로 방금 계산했습니다 · 측정 주 " + week + " · 출처 GenRank.com", {});
      } else if (state.fetchedWeek && state.fetchedWeek !== week) {
        setNote("새 측정 주(" + week + ") 스냅샷을 불러왔습니다.", {});
      } else if (state.source === "static" && state.fallbackReason) {
        setNote("실시간 API(/api/snapshot) 응답이 없어 정적 스냅샷으로 표시합니다 (" + state.fallbackReason + ").", { retry: true });
      } else {
        setNote("");
      }
      state.fetchedWeek = week;
      var live = $("liveState");
      if (live) {
        var when = (state.source === "live" && j.live && j.live.fetched_at) ? String(j.live.fetched_at).slice(0, 16).replace("T", " ") + " UTC" : "";
        live.textContent = state.source === "live"
          ? "실시간 · GenRank.com API v2 응답으로 방금 계산 · 측정 주 " + week + " · " + when
          : "정적 스냅샷 · " + String((j.site && j.site.generated_at) || "").slice(0, 10) + " 생성 · 측정 주 " + week;
      }
      if (!currentModel() || models(state.mode).every(function (m) { return m.id !== state.modelId[state.mode]; })) {
        state.modelId[state.mode] = models(state.mode)[0].id;
      }
      render();
    }).catch(function (err) {
      clearTimeout(slowT); clearTimeout(verySlowT); clearTimeout(hardT);
      if (token !== state.fetchToken) return;
      var msg = String((err && err.message) || err).slice(0, 60);
      var stamp = (BOOT && BOOT.site && BOOT.site.generated_at) ? BOOT.site.generated_at.slice(0, 10) : "—";
      setNote("실시간 스냅샷 최신화에 응답이 없어 첫 화면에 포함된 정적 스냅샷으로 표시합니다 (수집 " + stamp + " · " + msg + ").", { error: true, retry: true });
    });
  }

  function saveAndRender(animate) {
    savePrefs();
    render();
    if (animate) runTank();
  }

  // ── 이벤트 연결 ──
  function bind() {
    document.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      var retry = t.closest('[data-act="retry"]');
      if (retry) {
        state.empty = false;
        try {
          var u = new URL(location.href);
          if (u.searchParams.has("state")) { u.searchParams.delete("state"); history.replaceState(null, "", u.pathname + u.search + u.hash); }
        } catch (err) {}
        setNote("");
        loadData(false);
        return;
      }
      var modeBtn = t.closest(".mode-switch button");
      if (modeBtn) {
        var m = modeBtn.getAttribute("data-mode");
        if (m === state.mode) return;
        state.mode = m;
        savePrefs();
        render();
        runTank();
        return;
      }
      var setMode = t.closest("[data-set-mode]");
      if (setMode) {
        state.mode = setMode.getAttribute("data-set-mode");
        savePrefs();
        render();
        var stage = $("stage");
        if (stage && stage.scrollIntoView) stage.scrollIntoView({ behavior: "smooth", block: "start" });
        runTank();
        return;
      }
      var chip = t.closest(".night-chips button");
      if (chip) {
        var n = parseInt(chip.getAttribute("data-night"), 10);
        if ([6, 8, 10].indexOf(n) >= 0 && n !== state.nightH) { state.nightH = n; saveAndRender(true); }
        return;
      }
      var pick = t.closest("[data-pick-model]");
      if (pick) {
        var pid = pick.getAttribute("data-pick-model");
        if (pid && models(state.mode).some(function (x) { return x.id === pid; })) {
          state.modelId[state.mode] = pid;
          savePrefs();
          render();
          var stg = $("stage");
          if (stg && stg.scrollIntoView) stg.scrollIntoView({ behavior: "smooth", block: "start" });
          runTank();
        }
        return;
      }
      var row = t.closest(".rack-row");
      if (row) {
        var rk = row.getAttribute("data-rack"), mid = row.getAttribute("data-model");
        if (rk && mid) {
          state.mode = rk;
          state.modelId[rk] = mid;
          savePrefs();
          render();
          var st = $("stage");
          if (st && st.scrollIntoView) st.scrollIntoView({ behavior: "smooth", block: "start" });
          runTank();
        }
        return;
      }
      if (t.closest("#icsBtn")) { downloadIcs(); return; }
      if (t.closest("#runBtn")) { runTank(); return; }
    });
    document.addEventListener("change", function (e) {
      var t = e.target;
      if (!t) return;
      if (t.id === "modelSel") {
        state.modelId[state.mode] = t.value;
        saveAndRender(true);
      } else if (t.id === "bedtime") {
        var v = String(t.value || "").replace(/[^0-9:]/g, "");
        var mm = v.match(/^(\d{1,2}):?(\d{2})$/);
        if (mm) {
          var hh = Math.min(23, parseInt(mm[1], 10)), mi = Math.min(59, parseInt(mm[2], 10));
          state.bedtime = (hh < 10 ? "0" : "") + hh + ":" + (mi < 10 ? "0" : "") + mi;
        }
        t.value = state.bedtime;
        saveAndRender(true);
      } else if (t.id === "baseUse") {
        state.baseKwh = parseInt(t.value, 10) || 0;
        savePrefs();
        render();
      }
    });
  }

  function applyUrl() {
    var params = new URLSearchParams(location.search);
    var m = params.get("mode");
    if (m === "dehumidifier" || m === "humidifier") state.mode = m;
    var id = params.get("m");
    if (id && models(state.mode).some(function (x) { return x.id === id; })) state.modelId[state.mode] = id;
  }

  function init() {
    loadPrefs();
    applyUrl();
    var bu = $("baseUse");
    if (bu) bu.value = String(state.baseKwh);
    bind();
    render();
    var params = new URLSearchParams(location.search);
    if (params.get("m") || params.get("mode")) {
      // 모델 페이지에서 넘어온 경우 물통을 채워 보여 준다
      setTimeout(runTank, 250);
    }
    loadData(true);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
