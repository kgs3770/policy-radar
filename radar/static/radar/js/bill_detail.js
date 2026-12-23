/* PolicyRadar — bill detail radial reference network (reference #4) */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const fmt = (n) => (n === null || n === undefined ? "-" : Number(n).toLocaleString("ko-KR"));
  const pct = (n) => (n === null || n === undefined ? "-" : Number(n).toFixed(1) + "%");
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const short = (s, n) => (String(s || "").length > n ? String(s).slice(0, n - 1) + "…" : String(s || ""));

  const COLORS = {
    center: "#4a556c", similar: "#8b5cf6", topic: "#06b894", field: "#0f5fd7",
    year: "#f2b705", party: "#ef5e8a", keyword: "#7c8b5a",
  };

  const state = { bill: null, tab: "reason", threshold: 0.10, zoom: 1 };

  async function init() {
    const id = window.POLICYRADAR_BILL_ID;
    const res = await fetch(`/api/bills/${id}/`);
    state.bill = await res.json();
    state.threshold = Number($("#sim-threshold").value) || 0.10;
    renderMeta();
    renderRadial();
    renderTab("reason");
    bind();
  }

  function renderMeta() {
    const b = state.bill;
    $("#dr-meta").innerHTML =
      `${b.age}대 법률안 · 의안번호 ${b.bill_no || "-"} · 표결일 ${b.vote_date || "미수집"}<br>` +
      `정책 분야 <b>${esc(b.field || "-")}</b> · 토픽 ${b.topic !== null ? b.topic + 1 : "-"}` +
      (b.vote_total ? ` · 표결 ${fmt(b.vote_total)}건 (찬성 ${fmt(b.vote_yes)} · 반대 ${fmt(b.vote_no)}) · 찬성률 ${pct(b.yes_rate)}` : " · 본회의 표결 기록 없음");
    $("#dl-topic-info").textContent = b.topic_info ? `#${b.topic_info.id} ${b.topic_info.label} (${fmt(b.topic_info.size)}건, ${pct(b.topic_info.share * 100)})` : "-";
  }

  // ------------------------------------------------------------ radial graph
  function renderRadial() {
    const b = state.bill;
    const svg = d3.select("#radial");
    svg.selectAll("*").remove();
    const W = 960, H = 800, cx = W / 2, cy = H / 2 - 10;

    const defs = svg.append("defs");
    defs.append("marker").attr("id", "arrow").attr("viewBox", "0 0 10 10").attr("refX", 9).attr("refY", 5)
      .attr("markerWidth", 6).attr("markerHeight", 6).attr("orient", "auto-start-reverse")
      .append("path").attr("d", "M 0 0 L 10 5 L 0 10 z").attr("fill", "#9aa4b8");

    const root = svg.append("g").attr("id", "radial-root");
    const g = root.append("g");

    const similar = (b.similar || []).filter((s) => s.score >= state.threshold);
    const nodes = []; // {x, y, r, color, label, kind, href, tooltip}

    const polar = (angDeg, rad) => {
      const a = angDeg * Math.PI / 180;
      return [cx + Math.cos(a) * rad, cy + Math.sin(a) * rad];
    };
    const placeArc = (items, a0, a1, rad, rFn, color, kind, labelLen) => {
      const n = items.length;
      if (!n) return;
      items.forEach((it, i) => {
        const ang = n === 1 ? (a0 + a1) / 2 : a0 + (a1 - a0) * i / (n - 1);
        const radius = typeof rad === "function" ? rad(it, i) : rad;
        const [x, y] = polar(ang, radius);
        nodes.push({
          x, y, ang, r: rFn(it), color, kind,
          label: kind === "유사 법안" ? (it.bill_no ? `의안 ${it.bill_no}` : short(it.title || "", 12)) : short(it.title || "", labelLen || 14),
          href: `/bills/${it.bill_id}/`,
          tooltip: `${it.title || ""}\n${it.age}대 · ${it.field || ""}${it.score !== undefined ? " · 유사도 " + it.score.toFixed(3) : ""}${it.yes_rate != null ? " · 찬성률 " + it.yes_rate + "%" : ""}`,
          data: it,
        });
      });
    };

    // 1) similar bills: top arc (two rings to avoid label collisions)
    placeArc(similar.slice(0, 8), -110, -30, (it, i) => (i % 2 === 0 ? 250 : 295), (s) => 5.5 + s.score * 12, COLORS.similar, "유사 법안", 12);
    // 2) same topic: right sector
    placeArc((b.same_topic || []).slice(0, 5), -25, 25, 250, () => 8, COLORS.topic, "동일 토픽", 14);
    // 3) party votes: lower-right sector
    const parties = (b.party_votes || []).slice(0, 5);
    placeArc(parties.map((p) => ({
      bill_id: b.bill_id, title: p.party, age: b.age, field: p.party, score: undefined,
      yes_rate: p.yes_share, _party: p,
    })), 35, 95, 260, (p) => 6 + Math.sqrt(p._party.seats || 1) * 1.25, COLORS.party, "정당별 표결", 10);
    // 4) same field: bottom-left sector
    placeArc((b.same_field || []).slice(0, 5), 105, 155, 250, () => 8, COLORS.field, "동일 정책 분야", 14);
    // 5) years: left arc
    const years = (b.years || []);
    placeArc(years.map((y) => ({
      bill_id: b.bill_id, title: y.year + "년", age: b.age, field: `${fmt(y.count)}건`, yes_rate: null,
      _year: y, _isCur: y.year === b.vote_date?.slice(0, 4) * 1,
    })), 170, 228, 262, (y) => 4 + Math.sqrt(y._year.count) * 0.36, COLORS.year, "처리 연도", 8);
    // 6) keywords: inner upper-left arc
    placeArc((b.keywords || []).slice(0, 4).map((k) => ({ bill_id: b.bill_id, title: k, age: b.age, field: "", yes_rate: null })), -152, -112, 140, () => 6, COLORS.keyword, "관련 키워드", 12);

    // draw links from centre
    g.selectAll("line.edge").data(nodes).join("line").attr("class", "edge")
      .attr("x1", cx).attr("y1", cy).attr("x2", (d) => d.x).attr("y2", (d) => d.y)
      .attr("stroke", (d) => d.kind === "유사 법안" ? "#a78bfa" : d.kind === "처리 연도" ? "#d9c25c" : "#b7c0d0")
      .attr("stroke-width", (d) => d.kind === "유사 법안" ? 0.8 + d.data.score * 1.6 : 0.8)
      .attr("opacity", 0.65)
      .attr("marker-end", "url(#arrow)");

    // nodes (wrap in <a> for navigation)
    const na = g.selectAll("a.node").data(nodes).join("a").attr("class", "node").attr("href", (d) => d.href)
      .style("cursor", "pointer");
    na.append("circle").attr("cx", (d) => d.x).attr("cy", (d) => d.y).attr("r", (d) => d.r)
      .attr("fill", (d) => d.color).attr("stroke", "#fff").attr("stroke-width", 1.2)
      .attr("opacity", (d) => d.kind === "유사 법안" ? 0.88 : 0.92);
    na.append("title").text((d) => d.tooltip);
    na.append("text").attr("x", (d) => d.x + (Math.cos(d.ang * Math.PI / 180) >= 0 ? d.r + 4 : -(d.r + 4)))
      .attr("y", (d) => d.y + 3.5)
      .attr("text-anchor", (d) => (Math.cos(d.ang * Math.PI / 180) >= 0 ? "start" : "end"))
      .attr("font-size", (d) => d.kind === "유사 법안" ? 10.5 : 10.5)
      .attr("font-weight", (d) => d.kind === "처리 연도" ? 700 : 500)
      .attr("fill", "#2a3448")
      .text((d) => d.kind === "유사 법안" ? `${d.label} (${d.data.score.toFixed(2)})` : d.label);
    // party labels: append share
    na.filter((d) => d.kind === "정당별 표결").append("text")
      .attr("x", (d) => d.x + (Math.cos(d.ang * Math.PI / 180) >= 0 ? d.r + 4 : -(d.r + 4)))
      .attr("y", (d) => d.y + 15)
      .attr("text-anchor", (d) => (Math.cos(d.ang * Math.PI / 180) >= 0 ? "start" : "end"))
      .attr("font-size", 9.5).attr("fill", "#8a4a63")
      .text((d) => `찬성 ${pct(d.data.yes_rate)}`);

    // centre node
    g.append("circle").attr("cx", cx).attr("cy", cy).attr("r", 42).attr("fill", "#fff").attr("stroke", COLORS.center).attr("stroke-width", 2.4);
    g.append("text").attr("x", cx).attr("y", cy - 4).attr("text-anchor", "middle").attr("font-size", 12).attr("font-weight", 800).attr("fill", "#2a3448").text(`${b.age}대`);
    g.append("text").attr("x", cx).attr("y", cy + 11).attr("text-anchor", "middle").attr("font-size", 10).attr("fill", "#667").text(`의안 ${b.bill_no || "-"}`);
    g.append("text").attr("x", cx).attr("y", cy + 62).attr("text-anchor", "middle").attr("font-size", 12.5).attr("font-weight", 700).attr("fill", "#1c2434").text(short(b.title, 26));

    // group captions
    const captions = [
      [-90, 330, `유사 법안 (코사인 상위 ${Math.min(similar.length, 8)})`],
      [0, 300, "동일 토픽"],
      [130, 300, "동일 정책 분야"],
      [-132, 102, "키워드"],
    ];
    captions.forEach(([ang, rad, text]) => {
      const [x, y] = polar(ang, rad);
      g.append("text").attr("x", x).attr("y", y).attr("text-anchor", "middle").attr("font-size", 10).attr("fill", "#8490a5").attr("font-weight", 700).text(text);
    });

    // center title
    g.append("title").text(b.title);
  }

  // ------------------------------------------------------------ right tabs
  function renderTab(tab) {
    state.tab = tab;
    const b = state.bill;
    document.querySelectorAll("#dr-tabs button").forEach((x) => x.classList.toggle("on", x.dataset.tab === tab));
    const body = $("#dr-body");
    const bannerLeft = $("#dr-banner-left");
    if (tab === "reason") {
      bannerLeft.textContent = `제안이유 · 의안번호 ${b.bill_no || "-"}`;
      const text = (b.full_text || "").trim();
      body.innerHTML = text
        ? `<h5>제안이유 원문 (원본 의안 상세)</h5><p>${esc(text).replace(/\n/g, "<br>")}</p>
           ${b.url ? `<p><a href="${esc(b.url)}" target="_blank" rel="noopener">국회 의안정보시스템에서 전체 원문 보기 ↗</a></p>` : ""}`
        : `<h5>제안이유</h5><div class="quote">${esc(b.summary_long || b.summary_short || "원문 텍스트가 수집되지 않았습니다.")}</div>`;
    } else if (tab === "summary") {
      bannerLeft.textContent = `주요내용 · 한 줄 요약`;
      body.innerHTML = `
        ${b.summary_short ? `<h5>한 줄 요약</h5><div class="quote">${esc(b.summary_short)}</div>` : ""}
        <h5>의안 요약문</h5><p>${esc(b.summary_long || b.summary_short || "요약문이 없습니다.").replace(/\n/g, "<br>")}</p>
        ${b.keywords && b.keywords.length ? `<h5>관련 키워드</h5><p>${b.keywords.map((k) => `<a class="badge" href="/bills/?q=${encodeURIComponent(k)}">${esc(k)}</a>`).join(" ")}</p>` : ""}
        ${b.topic_info ? `<h5>TF-IDF 토픽</h5><p>#${b.topic_info.id} ${esc(b.topic_info.label)} · 대표 용어: ${b.topic_info.terms.slice(0, 5).map(esc).join(", ")} · <a href="/topics/">토픽 거리맵</a></p>` : ""}
        ${b.key_text ? `<h5>추출 키워드 텍스트 (상위)</h5><p class="small muted">${esc(b.key_text.slice(0, 500))}…</p>` : ""}`;
    } else if (tab === "vote") {
      bannerLeft.textContent = `표결 요약 · 표결일 ${b.vote_date || "-"}`;
      if (!b.vote_total) {
        body.innerHTML = `<div class="quote">이 법안은 본회의 표결 기록(찬성·반대·기권·불참)이 수집되지 않았습니다. 원본 데이터에서 표결 없이 가결(원안·수정가결 등)된 것으로 판단됩니다.</div>
          ${b.summary_long ? `<h5>대신 요약문</h5><p>${esc(b.summary_long)}</p>` : ""}`;
        return;
      }
      const pvRows = (b.party_votes || []).map((p) => {
        const total = p.total || 1;
        const segs = [["yes", "#06b894"], ["no", "#ef5e8a"], ["abstain", "#f2b705"], ["absent", "#a9b2c4"]]
          .map(([k, c]) => `<i style="width:${(p[k] / total * 100).toFixed(2)}%;background:${c}" title="${k} ${fmt(p[k])}"></i>`).join("");
        return `<div class="pv-row"><span class="p"><i style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${p.color};margin-right:5px"></i>${esc(p.party)}</span>
          <div class="track">${segs}</div><span class="v">찬성 ${fmt(p.yes)} (${pct(p.yes_share)})</span></div>`;
      }).join("");
      body.innerHTML = `
        <div class="vote-summary-grid">
          <div class="vs"><div class="k">찬성</div><div class="n" style="color:#06b894">${fmt(b.vote_yes)}</div></div>
          <div class="vs"><div class="k">반대</div><div class="n" style="color:#e0487a">${fmt(b.vote_no)}</div></div>
          <div class="vs"><div class="k">기권</div><div class="n" style="color:#b8860b">${fmt(b.vote_abstain)}</div></div>
          <div class="vs"><div class="k">불참</div><div class="n" style="color:#7c8598">${fmt(b.vote_absent)}</div></div>
        </div>
        <p><b>찬반 기준 찬성률 ${pct(b.yes_rate)}</b> · 전체 표결 기록 ${fmt(b.vote_total)}건 중 찬성 비중 ${pct(b.vote_yes / b.vote_total * 100)}</p>
        <h5>정당별 표결 (의석 · 찬성 · 반대 · 불참)</h5>
        ${pvRows || '<p class="muted">정당별 표결 데이터가 없습니다.</p>'}
        <div class="hint" style="margin-top:8px">막대 순서: 찬성(초록) · 반대(분홍) · 기권(노랑) · 불참(회색) · 의회 명부 기준 의석으로 정당명 표기</div>`;
    } else if (tab === "similar") {
      bannerLeft.textContent = `유사 법안 추천 (코사인 유사도)`;
      const all = (b.similar || []);
      body.innerHTML = all.length ? all.map((s) => `
        <div class="similar-item">
          <a href="/bills/${s.bill_id}/">${esc(s.title || "(제목 미수집)")}</a>
          <div class="score"><div class="track"><i style="width:${Math.min(100, s.score * 100).toFixed(1)}%"></i></div>
            <b>${s.score.toFixed(3)}</b><span>${s.age}대 · ${esc(s.field || "")} · ${s.vote_date || ""}</span></div>
        </div>`).join("") : '<div class="empty-state">유사 법안이 없습니다. 왼쪽의 관련도 임계값을 낮춰 보세요.</div>';
    }
  }

  function bind() {
    document.querySelectorAll("#dr-tabs button").forEach((btn) => btn.addEventListener("click", () => renderTab(btn.dataset.tab)));
    $("#sim-apply").addEventListener("click", () => { state.threshold = Number($("#sim-threshold").value) || 0; renderRadial(); });
    $("#radial-zoom-in").addEventListener("click", () => { state.zoom = Math.min(2.2, state.zoom * 1.15); applyZoom(); });
    $("#radial-zoom-out").addEventListener("click", () => { state.zoom = Math.max(0.6, state.zoom / 1.15); applyZoom(); });
  }
  function applyZoom() {
    const g = d3.select("#radial-root");
    g.attr("transform", `translate(480,390) scale(${state.zoom}) translate(-480,-390)`);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
