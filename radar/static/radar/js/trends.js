/* PolicyRadar — policy issue trend analysis */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const fmt = (n) => Number(n).toLocaleString("ko-KR");
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const LINE_COLORS = ["#0d2b6b", "#ef5e8a", "#06b894", "#f2b705", "#8b5cf6", "#0ea5e9"];
  const T = window.POLICYRADAR_TRENDS || {};

  const state = {
    gran: "year",
    selected: [],          // keywords shown on the line chart
    activeKw: null,
  };

  function kwByName(term) { return (T.keywords || []).find((k) => k.term === term); }

  function renderKpis() {
    const kws = T.keywords || [];
    const topTerm = kws[0] ? `${kws[0].term}` : "-";
    const topCount = kws[0] ? kws[0].docs : 0;
    const rising = T.rising || [];
    const fields = T.field_trend || [];
    const newE = T.new_entrants || [];
    const tiles = [
      ["분석 법안", fmt(T.n_bills), "건", `표결일 확보 ${fmt(T.n_dated)}건 · 미확보 ${T.n_undated}건`],
      ["추적 키워드", fmt(kws.length), "개", `최다 키워드 "${topTerm}" (${fmt(topCount)}건)`],
      ["급상승 키워드", fmt(rising.length), "개", rising[0] ? `1위 "${rising[0].term}" (${rising[0].growth > 0 ? "+" : ""}${rising[0].growth})` : "-"],
      ["신규 등장 이슈", fmt(newE.length), "개", newE[0] ? `대표 "${newE[0].term}" (${newE[0].first_year})` : "-"],
      ["최다 증가 분야", fields[0] ? fields[0].field.split("·")[0] : "-", "", fields[0] ? `전년 대비 비중 ${fields[0].growth > 0 ? "+" : ""}${fields[0].growth} (${fields[0].shares ? fields[0].shares.slice(-2).join("% → ") + "%" : ""})` : "-"],
    ];
    $("#trend-kpis").innerHTML = tiles.map((t) => `<div class="kpi-tile"><div class="lbl">${t[0]}</div><div class="val">${t[1]}<small>${t[2]}</small></div><div class="sub">${t[3]}</div></div>`).join("");
  }

  function renderChips() {
    const chips = state.selected.map((term, i) => `<button class="kw-chip on" data-term="${esc(term)}" style="background:${LINE_COLORS[i % LINE_COLORS.length]};border-color:${LINE_COLORS[i % LINE_COLORS.length]}">${esc(term)} ×</button>`).join("");
    const pool = (T.keywords || []).slice(0, 40).filter((k) => !state.selected.includes(k.term)).slice(0, 14);
    const add = pool.map((k) => `<button class="kw-chip" data-add="${esc(k.term)}">+ ${esc(k.term)}</button>`).join("");
    $("#kw-chips").innerHTML = chips + add;
    document.querySelectorAll("#kw-chips [data-term]").forEach((b) => b.addEventListener("click", () => {
      state.selected = state.selected.filter((t) => t !== b.dataset.term);
      drawLine();
      renderChips();
    }));
    document.querySelectorAll("#kw-chips [data-add]").forEach((b) => b.addEventListener("click", () => {
      if (state.selected.length < 5) state.selected.push(b.dataset.add);
      drawLine();
      renderChips();
    }));
  }

  function drawLine() {
    const svg = d3.select("#trend-line");
    svg.selectAll("*").remove();
    const W = 800, H = 360, m = { t: 18, r: 18, b: 34, l: 46 };
    const g = svg.append("g");
    const series = state.selected.map((term) => kwByName(term)).filter(Boolean);
    if (!series.length) {
      g.append("text").attr("x", W / 2).attr("y", H / 2).attr("text-anchor", "middle").attr("fill", "#889").attr("font-size", 13).text("위 칩에서 키워드를 선택해 추이를 확인하세요");
      return;
    }
    const isMonth = state.gran === "month";
    const xs = isMonth ? (T.months || []) : (T.years || []).map(String);
    const n = xs.length;
    const x = d3.scalePoint().domain(xs).range([m.l, W - m.r]).padding(0.2);
    const yMax = d3.max(series, (s) => d3.max(isMonth ? s.monthly : s.yearly)) || 1;
    const y = d3.scaleLinear().domain([0, yMax * 1.12]).range([H - m.b, m.t]);
    y.ticks(5).forEach((t) => {
      g.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(t)).attr("y2", y(t)).attr("stroke", "#eef1f6");
      g.append("text").attr("x", m.l - 7).attr("y", y(t) + 4).attr("text-anchor", "end").attr("font-size", 10.5).attr("fill", "#7c8598").text(fmt(t));
    });
    // x labels: for months, show every ~6th
    const step = isMonth ? Math.max(1, Math.ceil(n / 12)) : 1;
    xs.forEach((v, i) => {
      if (i % step !== 0 && i !== n - 1) return;
      g.append("text").attr("x", x(v)).attr("y", H - 12).attr("text-anchor", "middle").attr("font-size", 10.5).attr("fill", "#7c8598").text(isMonth ? v : v + "년");
    });
    series.forEach((s, idx) => {
      const vals = isMonth ? s.monthly : s.yearly;
      const color = LINE_COLORS[idx % LINE_COLORS.length];
      const line = d3.line().x((d, i) => x(xs[i])).y((d) => y(d)).curve(d3.curveMonotoneX);
      g.append("path").datum(vals).attr("d", line).attr("fill", "none").attr("stroke", color).attr("stroke-width", 2.4);
      g.selectAll(`circle.pt${idx}`).data(vals).join("circle").attr("class", `pt${idx}`)
        .attr("cx", (d, i) => x(xs[i])).attr("cy", (d) => y(d)).attr("r", isMonth ? 2.4 : 3.6)
        .attr("fill", color).attr("stroke", "#fff").attr("stroke-width", 1.2)
        .append("title").text((d, i) => `${s.term} · ${xs[i]} · ${fmt(d)}건`);
    });
    // legend
    series.forEach((s, idx) => {
      g.append("rect").attr("x", m.l + idx * 110).attr("y", 2).attr("width", 10).attr("height", 10).attr("rx", 2).attr("fill", LINE_COLORS[idx % LINE_COLORS.length]);
      g.append("text").attr("x", m.l + idx * 110 + 14).attr("y", 11).attr("font-size", 11).attr("fill", "#334").text(s.term);
    });
  }

  function renderRising() {
    const rows = (T.rising || []).map((r) => `
      <div class="bar-row" data-kw="${esc(r.term)}" style="cursor:pointer">
        <span class="n" style="width:96px;text-align:left"><b>${esc(r.term)}</b></span>
        <div class="track"><div class="fill" style="width:${Math.max(4, Math.min(100, r.c2024 / Math.max(...(T.rising || []).map((x) => x.c2024)) * 100)).toFixed(1)}%;background:#06b894"></div></div>
        <span class="v" style="width:150px">${r.c2023} → ${r.c2024}건 <span class="growth-up">${r.growth > 0 ? "+" : ""}${r.growth}</span></span>
      </div>`).join("");
    $("#trend-rising").innerHTML = rows || '<div class="empty-state">데이터 없음</div>';
    document.querySelectorAll("#trend-rising [data-kw]").forEach((el) => el.addEventListener("click", () => selectKeyword(el.dataset.kw)));
  }

  function renderNew() {
    const rows = (T.new_entrants || []).map((r, i) => `
      <div class="row" data-kw="${esc(r.term)}" style="display:flex;gap:8px;align-items:center;padding:5px 2px;border-bottom:1px solid var(--line-2);font-size:12.5px;cursor:pointer">
        <span class="rank" style="font-size:13px">${i + 1}</span>
        <b>${esc(r.term)}</b>
        <span class="badge teal">${r.first_year}년 첫 등장</span>
        <span class="muted small" style="margin-left:auto">${fmt(r.total)}건 · ${r.yearly.map((v) => v || "·").join(" ")}</span>
      </div>`).join("");
    $("#trend-new").innerHTML = rows || '<div class="empty-state">데이터 없음</div>';
    document.querySelectorAll("#trend-new [data-kw]").forEach((el) => el.addEventListener("click", () => selectKeyword(el.dataset.kw)));
  }

  function renderKwList() {
    const maxDocs = (T.keywords || [])[0] ? T.keywords[0].docs : 1;
    const rows = (T.keywords || []).slice(0, 40).map((k, i) => {
      const fld = Object.keys(k.fields || {})[0] || "";
      return `<div class="row ${state.activeKw === k.term ? "on" : ""}" data-kw="${esc(k.term)}">
        <span class="muted small" style="width:22px">${i + 1}</span>
        <span class="t">${esc(k.term)}</span>
        <span class="mini-bar" style="width:${Math.max(3, k.docs / maxDocs * 120).toFixed(0)}px"></span>
        <span class="v">${fmt(k.docs)}건 ${fld ? "· " + esc(fld) : ""}</span>
      </div>`;
    }).join("");
    $("#trend-kw-list").innerHTML = rows;
    document.querySelectorAll("#trend-kw-list [data-kw]").forEach((el) => el.addEventListener("click", () => selectKeyword(el.dataset.kw)));
  }

  function renderFieldTrend() {
    const rows = (T.field_trend || []).slice(0, 10);
    const maxTotal = Math.max(...rows.map((r) => r.total), 1);
    const html = rows.map((r, i) => `
      <div class="bar-row">
        <span class="n" style="width:150px">${esc(r.field)}</span>
        <div class="track" style="height:16px"><div class="fill" style="width:${(r.total / maxTotal * 100).toFixed(1)}%;background:#0f5fd7"></div></div>
        <span class="v" style="width:170px">${fmt(r.total)}건 <span class="${r.growth >= 0 ? "growth-up" : "muted"}">${r.growth > 0 ? "+" : ""}${r.growth}</span></span>
      </div>
      <div class="hint" style="margin:-4px 0 6px 160px">연도별 비중: ${(r.shares || []).join("% → ")}%</div>`).join("");
    $("#trend-fields").innerHTML = html;
  }

  async function selectKeyword(term) {
    state.activeKw = term;
    if (!state.selected.includes(term) && state.selected.length < 5) {
      state.selected.push(term);
      renderChips();
      drawLine();
    }
    renderKwList();
    $("#trend-bills-title").textContent = `「${term}」 언급 가결 법안`;
    $("#trend-bills-meta").textContent = "불러오는 중…";
    $("#trend-bills-link").href = `/bills/?q=${encodeURIComponent(term)}`;
    const res = await fetch(`/api/trends/keyword/?kw=${encodeURIComponent(term)}`);
    const data = await res.json();
    const stats = data.stats;
    $("#trend-bills-meta").textContent = `전체 ${fmt(data.count)}건` + (stats ? ` · 연도별 ${stats.yearly.map((v, i) => (T.years[i] || "") + ":" + v).filter((s) => !s.endsWith(":0")).join(" ")}` : "");
    const items = (data.results || []).map((b) => `
      <div class="item"><span class="tag-age">${b.age}대</span>
        <a href="/bills/${b.bill_id}/">${esc(b.title || ("의안번호 " + b.bill_no))}</a>
        <span class="muted small">${esc(b.field)} · ${b.vote_date || "표결일 미확인"} · 찬성률 ${b.yes_rate == null ? "-" : b.yes_rate + "%"}</span>
        <span class="meta">${esc(b.summary_short || "")}</span></div>`).join("");
    $("#trend-bills-list").innerHTML = items ? `<div style="max-height:360px;overflow:auto">${items}</div>` : '<div class="empty-state">해당 키워드가 포함된 법안이 없습니다.</div>';
  }

  function init() {
    renderKpis();
    const params = new URLSearchParams(location.search);
    const pre = params.get("kw");
    state.selected = (T.keywords || []).slice(0, 3).map((k) => k.term);
    if (pre) {
      if (!state.selected.includes(pre)) { state.selected = [pre].concat(state.selected.slice(0, 4)); }
      state.activeKw = pre;
    }
    renderChips();
    drawLine();
    renderRising();
    renderNew();
    renderKwList();
    renderFieldTrend();
    document.querySelectorAll("#trend-gran button").forEach((b) => b.addEventListener("click", () => {
      state.gran = b.dataset.g;
      document.querySelectorAll("#trend-gran button").forEach((x) => x.classList.toggle("on", x === b));
      drawLine();
    }));
    if (pre) selectKeyword(pre);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
