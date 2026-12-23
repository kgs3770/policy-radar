/* PolicyRadar — pyLDAvis-style topic distance map (reference #3) */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const fmt = (n) => Number(n).toLocaleString("ko-KR");
  const state = {
    k: (window.POLICYRADAR_TOPICS && window.POLICYRADAR_TOPICS.defaultK) || 12,
    model: null,
    selected: 1,       // 1-based topic id, or null (cleared)
    lambda: 0.69,
  };
  const BAR_OVERALL = "#a6cee3";
  const BAR_TOPIC = "#e31a1c";
  const BUBBLE = "#b3cde3";
  const BUBBLE_SEL = "#ff8a8a";

  function relevance(c, lam) {
    const p_w_t = Math.max(c.p_w_t, 1e-12);
    const p_w = Math.max(c.p_w, 1e-12);
    return lam * Math.log(p_w_t) + (1 - lam) * Math.log(p_w_t / p_w);
  }

  async function loadModel(k) {
    $("#topic-status").textContent = "토픽 모델링 실행 중…";
    const res = await fetch(`/api/topics/?k=${encodeURIComponent(k)}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      $("#topic-status").textContent = err.error || "모델을 찾을 수 없습니다.";
      return;
    }
    const model = await res.json();
    state.model = model;
    state.k = model.k;
    state.selected = 1;
    $("#topic-k").value = model.k;
    setTimeout(() => { $("#topic-status").textContent = "분석 완료!"; }, 260);
    renderSummary();
    renderMap();
    renderBars();
    renderTopicBills();
    updateSelectedInput();
  }

  function renderSummary() {
    const m = state.model;
    const t = state.selected ? m.topics[state.selected - 1] : null;
    $("#map-title").textContent = `Intertopic Distance Map (via multidimensional scaling) · k=${m.k}, ${fmt(m.n_docs)}개 법안`;
    const list = m.topics.map((tp) => `<div style="display:flex;gap:6px;align-items:baseline;cursor:pointer;padding:2px 0;color:${tp.id === state.selected ? "#1478c8" : "#445"};font-weight:${tp.id === state.selected ? 700 : 400}" data-topic="${tp.id}">
        <span style="min-width:16px">${tp.id}</span>
        <span style="flex:1">${escapeHtml(tp.label)}</span>
        <span style="color:#879;font-size:11px">${(tp.share * 100).toFixed(1)}%</span></div>`).join("");
    const el = $("#topic-summary-list");
    el.innerHTML = list;
    el.querySelectorAll("[data-topic]").forEach((d) => d.addEventListener("click", () => selectTopic(Number(d.dataset.topic))));
    if (t) $("#bars-title").textContent = `Top-30 Most Relevant Terms for Topic ${t.id} (${(t.share * 100).toFixed(1)}% of bills)`;
  }

  function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

  // ------------------------------------------------------------ distance map
  function renderMap() {
    const m = state.model;
    const W = 600, H = 500, cx = 308, cy = 240;
    const svg = d3.select("#lda-map");
    svg.selectAll("*").remove();
    const g = svg.append("g");
    const lim = 1.12;
    const spread = (v) => Math.sign(v) * Math.pow(Math.abs(v), 0.72);
    const x = d3.scaleLinear().domain([-lim, lim]).range([cx - 252, cx + 252]);
    const y = d3.scaleLinear().domain([-lim, lim]).range([cy + 208, cy - 208]);

    // axes cross
    g.append("line").attr("x1", x(-lim)).attr("x2", x(lim)).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", "#cfd5df").attr("stroke-width", 1);
    g.append("line").attr("x1", x(0)).attr("x2", x(0)).attr("y1", y(-lim)).attr("y2", y(lim)).attr("stroke", "#cfd5df").attr("stroke-width", 1);
    g.append("text").attr("x", x(lim) - 26).attr("y", y(0) - 6).attr("font-size", 11).attr("fill", "#889").text("PC1");
    g.append("text").attr("x", x(0) + 6).attr("y", y(-lim) + 14).attr("font-size", 11).attr("fill", "#889").text("PC2");

    // bubble radius: area ~ share (pyLDAvis marginal distribution legend uses same scale)
    const radius = (share) => 11 + Math.sqrt(Math.max(share, 0)) * 115;

    const tip = document.createElement("div");
    tip.className = "map-tip";
    document.body.appendChild(tip);

    const bubbleG = g.selectAll("g.topic").data(m.topics, (d) => d.id).join("g").attr("class", "topic")
      .attr("transform", (d) => `translate(${x(spread(d.x))},${y(spread(d.y))})`)
      .style("cursor", "pointer");

    bubbleG.append("circle")
      .attr("r", (d) => radius(d.share))
      .attr("fill", (d) => d.id === state.selected ? BUBBLE_SEL : BUBBLE)
      .attr("fill-opacity", 0.72)
      .attr("stroke", (d) => d.id === state.selected ? "#e05a5a" : "#9fb6d4")
      .attr("stroke-width", (d) => d.id === state.selected ? 1.6 : 1)
      .on("mousemove", (event, d) => {
        tip.style.display = "block";
        tip.innerHTML = `<b>토픽 ${d.id}</b> · ${fmt(d.size)}건 (${(d.share * 100).toFixed(1)}%)<br>${escapeHtml(d.label)}`;
        tip.style.left = (event.pageX + 14) + "px";
        tip.style.top = (event.pageY + 14) + "px";
      })
      .on("mouseleave", () => { tip.style.display = "none"; })
      .on("click", (event, d) => selectTopic(d.id));

    bubbleG.append("text")
      .attr("text-anchor", "middle").attr("dy", "0.35em")
      .attr("font-size", (d) => radius(d.share) > 50 ? 15 : 12)
      .attr("font-weight", 700)
      .attr("fill", (d) => d.id === state.selected ? "#5a1616" : "#1f2f46")
      .style("pointer-events", "none")
      .text((d) => d.id);

    // caption only for the selected topic (keeps the map readable) — above the bubble
    const sel = m.topics.find((t) => t.id === state.selected);
    if (sel) {
      const sx = x(spread(sel.x)), sy = y(spread(sel.y)) - radius(sel.share) - 8;
      g.append("text").attr("x", sx).attr("y", sy).attr("text-anchor", "middle")
        .attr("font-size", 10).attr("font-weight", 700).attr("fill", "#7a2b2b")
        .text(`토픽 ${sel.id} · ${(sel.share * 100).toFixed(1)}% · ${sel.centroid_terms.slice(0, 3).join(", ")}`);
    }
  }

  // ------------------------------------------------------------ top-30 bars
  function renderBars() {
    const m = state.model;
    const svg = d3.select("#lda-bars");
    svg.selectAll("*").remove();
    if (!state.selected) {
      svg.append("text").attr("x", 320).attr("y", 260).attr("text-anchor", "middle").attr("font-size", 14).attr("fill", "#777").text("토픽을 선택해 주세요. (지도에서 버블 클릭, 또는 Previous / Next)");
      $("#bars-title").textContent = "Top-30 Most Relevant Terms — 토픽 미선택";
      return;
    }
    const topic = m.topics[state.selected - 1];
    const ranked = [...topic.candidates].sort((a, b) => relevance(b, state.lambda) - relevance(a, state.lambda)).slice(0, 30);
    const W = 660, H = 500, mTop = 16, mBottom = 32, mLeft = 104, mRight = 18;
    const band = (H - mTop - mBottom) / ranked.length;
    const maxV = Math.max(...ranked.map((d) => Math.max(d.overall, d.topic_count)), 1);
    const x = d3.scaleLinear().domain([0, maxV * 1.04]).range([mLeft, W - mRight]);
    const g = svg.append("g");

    // x grid + axis
    const ticks = x.ticks(6);
    ticks.forEach((t) => {
      g.append("line").attr("x1", x(t)).attr("x2", x(t)).attr("y1", mTop - 4).attr("y2", H - mBottom).attr("stroke", "#eef0f5");
      g.append("text").attr("x", x(t)).attr("y", H - mBottom + 16).attr("text-anchor", "middle").attr("font-size", 10.5).attr("fill", "#667").text(fmt(t));
    });
    g.append("line").attr("x1", mLeft).attr("x2", W - mRight).attr("y1", H - mBottom).attr("y2", H - mBottom).attr("stroke", "#cbd1dc");

    // bars: overall (light blue) behind, topic frequency (red) in front
    ranked.forEach((d, i) => {
      const y0 = mTop + i * band;
      const hOverall = Math.max(band * 0.68, 1.5);
      const hTopic = Math.max(band * 0.44, 1.2);
      g.append("rect").attr("x", mLeft).attr("y", y0 + (band - hOverall) / 2).attr("width", Math.max(x(d.overall) - mLeft, 0.8)).attr("height", hOverall)
        .attr("fill", BAR_OVERALL)
        .append("title").text(`${d.term}: 전체 ${fmt(d.overall)}회 (전체 어휘 빈도)`);
      g.append("rect").attr("x", mLeft).attr("y", y0 + (band - hTopic) / 2 + 1).attr("width", Math.max(x(d.topic_count) - mLeft, 0.8)).attr("height", hTopic)
        .attr("fill", BAR_TOPIC)
        .append("title").text(`${d.term}: 토픽 ${topic.id} ${fmt(d.topic_count)}회 (relevance ${relevance(d, state.lambda).toFixed(2)})`);
      g.append("text").attr("x", mLeft - 6).attr("y", y0 + band / 2 + 3.5).attr("text-anchor", "end").attr("font-size", 11).attr("fill", "#333").text(d.term);
    });
    $("#bars-title").textContent = `Top-30 Most Relevant Terms for Topic ${topic.id} (${(topic.share * 100).toFixed(1)}% of bills)`;
  }

  // ------------------------------------------------------------ bills of topic
  async function renderTopicBills() {
    if (!state.selected) {
      $("#topic-bills-title").textContent = "토픽 미선택";
      $("#topic-bills-meta").textContent = "";
      $("#topic-bills-list").innerHTML = '<div class="empty-state">토픽을 선택하면 해당 클러스터의 실제 법안 목록이 표시됩니다.</div>';
      return;
    }
    const topic = state.model.topics[state.selected - 1];
    $("#topic-bills-title").textContent = `토픽 ${topic.id} 관련 법안 — ${topic.label}`;
    $("#topic-bills-meta").textContent = `${fmt(topic.size)}건 (${(topic.share * 100).toFixed(1)}%)`;
    $("#topic-bills-link").href = `/bills/?topic=${topic.id - 1}`;
    const res = await fetch(`/api/topics/${state.k}/${topic.id}/bills/`);
    const data = await res.json();
    const items = (data.results || []).slice(0, 60).map((b) => `
      <div class="item"><span class="tag-age">${b.age}대</span>
        <a href="/bills/${b.bill_id}/">${escapeHtml(b.title || ("의안번호 " + b.bill_no))}</a>
        <span class="meta">${b.vote_date || "표결일 미수집"} · 찬성률 ${b.yes_rate == null ? "-" : b.yes_rate + "%"} · ${escapeHtml(b.field)}</span></div>`).join("");
    $("#topic-bills-list").innerHTML = items || '<div class="empty-state">법안이 없습니다.</div>';
  }

  function updateSelectedInput() {
    $("#topic-selected").value = state.selected ? state.selected : "";
  }

  function selectTopic(id) {
    state.selected = id;
    if (state.model) {
      renderSummary();
      renderMap();
      renderBars();
      renderTopicBills();
      updateSelectedInput();
    }
  }

  function init() {
    loadModel(state.k);
    $("#topic-start").addEventListener("click", () => {
      const k = Number($("#topic-k").value);
      loadModel(k);
    });
    $("#topic-prev").addEventListener("click", () => {
      const k = state.model.k;
      selectTopic(state.selected <= 1 ? k : state.selected - 1);
    });
    $("#topic-next").addEventListener("click", () => {
      const k = state.model.k;
      selectTopic(state.selected >= k ? 1 : state.selected + 1);
    });
    $("#topic-clear").addEventListener("click", () => {
      state.selected = null;
      updateSelectedInput();
      renderSummary();
      renderMap();
      renderBars();
      renderTopicBills();
    });
    $("#lambda-slider").addEventListener("input", (e) => {
      state.lambda = Number(e.target.value);
      $("#lambda-val").textContent = "λ = " + state.lambda.toFixed(2);
      if (state.selected) renderBars();
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
