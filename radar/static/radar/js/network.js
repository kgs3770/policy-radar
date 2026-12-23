/* PolicyRadar — dark interactive policy network graph (reference #2) */
(function () {
  "use strict";
  const PALETTE = ["#39d5ff", "#ff5fa2", "#a78bfa", "#a3e635", "#ffd166", "#fb7185",
    "#22d3ee", "#34d399", "#fb923c", "#e879f9", "#60a5fa", "#facc15"];
  const $ = (s) => document.querySelector(s);

  const state = {
    field: "all", topic: "all", q: "", threshold: 0.22,
    zoom: 0.5, labelCount: 10, hoverPct: 30,
    nodes: [], links: [], adj: new Map(),
    hover: null, selected: null, history: [],
    transform: { k: 1, x: 0, y: 0 }, drag: null,
    topicLabels: {}, meta: null,
  };

  let canvas, ctx, stage, W = 0, H = 0, dpr = 1, sim = null, linkSel = null;

  // ------------------------------------------------------------ data
  async function fetchTopics() {
    try {
      const r = await fetch("/api/topics/?k=12");
      const d = await r.json();
      (d.topics || []).forEach((t) => { state.topicLabels[t.id] = t.label; });
      renderLegend();
    } catch (e) { /* legend is optional */ }
  }

  function renderLegend() {
    const el = $("#net-legend");
    if (!el || !state.meta) return;
    const seen = new Set();
    state.nodes.forEach((n) => seen.add(n.topic));
    const items = Array.from(seen).sort((a, b) => a - b).map((t) => {
      const label = state.topicLabels[t + 1] || ("토픽 " + (t + 1));
      return `<span><i style="background:${PALETTE[t % PALETTE.length]}"></i>${label.split(" · ").slice(0, 2).join(" · ")}</span>`;
    });
    el.innerHTML = items.join("");
  }

  async function load() {
    const params = new URLSearchParams({
      field: state.field, topic: state.topic, q: state.q, limit: "720",
    });
    $("#net-stats").textContent = "네트워크 불러오는 중…";
    const res = await fetch("/api/network/?" + params.toString());
    const data = await res.json();
    state.meta = data.meta;
    buildGraph(data);
  }

  function buildGraph(data) {
    const nodes = data.nodes.map((n) => ({ ...n, x: W / 2 + (Math.random() - 0.5) * 80, y: H / 2 + (Math.random() - 0.5) * 80 }));
    const links = data.links.map((l) => ({ source: l.source, target: l.target, score: l.score }));
    state.nodes = nodes;
    state.links = links;
    state.hover = null;
    state.selected = null;
    closeDetail();

    // adjacency
    state.adj = new Map();
    links.forEach((l) => {
      if (!state.adj.has(l.source)) state.adj.set(l.source, []);
      if (!state.adj.has(l.target)) state.adj.set(l.target, []);
      state.adj.get(l.source).push(l);
      state.adj.get(l.target).push(l);
    });

    // cluster anchor targets in a ring around the centre
    const topics = Array.from(new Set(nodes.map((n) => n.topic))).sort((a, b) => a - b);
    const R = Math.min(W, H) * 0.29;
    nodes.forEach((n) => {
      const idx = topics.indexOf(n.topic);
      const ang = (idx / Math.max(topics.length, 1)) * Math.PI * 2 - Math.PI / 2;
      n.cx = W / 2 + Math.cos(ang) * R;
      n.cy = H / 2 + Math.sin(ang) * R;
    });

    if (sim) sim.stop();
    sim = d3.forceSimulation(nodes)
      .force("link", d3.forceLink(links).id((d) => d.i).distance((l) => 12 + (1 - l.score) * 55).strength((l) => Math.min(0.15 + l.score * 0.7, 0.7)))
      .force("charge", d3.forceManyBody().strength(-13).distanceMax(160))
      .force("x", d3.forceX((d) => d.cx).strength(0.10))
      .force("y", d3.forceY((d) => d.cy).strength(0.10))
      .force("collide", d3.forceCollide().radius((d) => nodeRadius(d) + 0.8).iterations(1))
      .alphaDecay(0.028)
      .velocityDecay(0.45)
      .on("tick", throttledDraw);

    $("#net-stats").textContent =
      `표시 법안 ${data.meta.shown.toLocaleString()}건 · 연결 ${data.meta.links.toLocaleString()}개 · 검색 일치 ${data.meta.matched.toLocaleString()}건 · 연결 임계값 ≥ 0.12 (슬라이더로 필터)` +
      (state.q ? ` · 검색어 "${state.q}"` : "");
    renderLegend();
    updateActiveLinks();
  }

  function nodeRadius(n) {
    const base = 2.7 + Math.min(6.5, Math.sqrt(Math.max(n.deg, 0)) * 0.55);
    if (state.selected === n.i) return base + 3.5;
    return base;
  }

  // ------------------------------------------------------------ filtering
  function activeThreshold() { return state.threshold; }

  function updateActiveLinks() {
    if (!linkSel) return;
    linkSel.active = state.links.filter((l) => l.score >= activeThreshold());
  }

  // ------------------------------------------------------------ rendering
  function resize() {
    stage = $("#net-stage");
    canvas = $("#network-canvas");
    ctx = canvas.getContext("2d");
    dpr = window.devicePixelRatio || 1;
    W = stage.clientWidth;
    H = stage.clientHeight;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    canvas.style.width = W + "px";
    canvas.style.height = H + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (state.nodes.length) {
      state.nodes.forEach((n) => { if (n.cx > W || n.cy > H) { n.cx *= W / (n.cx || W); n.cy *= H / (n.cy || H); } });
    }
    draw();
  }

  function screenXY(n) {
    const t = state.transform;
    return [n.x * t.k + t.x, n.y * t.k + t.y];
  }

  function focusedNode() { return state.hover !== null ? state.hover : state.selected; }

  // after d3.forceLink runs, source/target become node objects; before, they are indexes
  function linkEnds(l) {
    const s = typeof l.source === "object" ? l.source.i : l.source;
    const t = typeof l.target === "object" ? l.target.i : l.target;
    return [s, t];
  }

  function neighborSet(idx) {
    const s = new Set([idx]);
    (state.adj.get(idx) || []).forEach((l) => {
      if (l.score < activeThreshold()) return;
      const [a, b] = linkEnds(l);
      s.add(a === idx ? b : a);
    });
    return s;
  }

  function draw() {
    if (!ctx) return;
    ctx.clearRect(0, 0, W, H);
    const nodes = state.nodes;
    if (!nodes.length) return;
    const th = activeThreshold();
    const focus = focusedNode();
    const near = focus !== null ? neighborSet(focus) : null;

    // links
    for (const l of state.links) {
      if (l.score < th) continue;
      const [si, ti] = linkEnds(l);
      const a = nodes[si], b = nodes[ti];
      if (!a || !b) continue;
      const [x1, y1] = screenXY(a), [x2, y2] = screenXY(b);
      if (Math.max(x1, x2) < -40 || Math.min(x1, x2) > W + 40 || Math.max(y1, y2) < -40 || Math.min(y1, y2) > H + 40) continue;
      const hot = near && (near.has(si) && near.has(ti));
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      const dx = x2 - x1, dy = y2 - y1;
      const curve = 0.16;
      const cx = mx - dy * curve, cy = my + dx * curve;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.quadraticCurveTo(cx, cy, x2, y2);
      if (hot) {
        ctx.strokeStyle = "rgba(139, 233, 255, " + (0.45 + l.score * 0.5) + ")";
        ctx.lineWidth = 0.9 + l.score * 1.0;
      } else {
        const alpha = focus !== null ? 0.07 : 0.16 + l.score * 0.32;
        ctx.strokeStyle = `rgba(122, 152, 208, ${alpha})`;
        ctx.lineWidth = 0.45 + l.score * 0.7;
      }
      ctx.stroke();
    }

    // nodes
    for (const n of nodes) {
      // hide nodes without any active link when threshold is raised (unless focused / selected)
      if (th > 0.12) {
        const has = (state.adj.get(n.i) || []).some((l) => l.score >= th);
        if (!has && n.i !== focus) continue;
      }
      const [sx, sy] = screenXY(n);
      if (sx < -30 || sx > W + 30 || sy < -30 || sy > H + 30) continue;
      const r = nodeRadius(n) * Math.max(0.75, state.transform.k);
      const dim = focus !== null && !(near && near.has(n.i));
      ctx.beginPath();
      ctx.arc(sx, sy, r, 0, Math.PI * 2);
      ctx.fillStyle = PALETTE[n.topic % PALETTE.length];
      ctx.globalAlpha = dim ? 0.16 : 0.92;
      ctx.fill();
      if (n.i === state.selected) {
        ctx.globalAlpha = 1;
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = "#ffffff";
        ctx.stroke();
      } else if (n.i === state.hover) {
        ctx.globalAlpha = 1;
        ctx.lineWidth = 1.2;
        ctx.strokeStyle = "rgba(255,255,255,.85)";
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    // labels: spread labels across topics (top by degree), skipping colliding boxes
    ctx.textBaseline = "middle";
    const byTopic = new Map();
    for (const n of nodes) {
      if (!byTopic.has(n.topic)) byTopic.set(n.topic, []);
      byTopic.get(n.topic).push(n);
    }
    const topicQueues = Array.from(byTopic.values()).map((arr) => arr.sort((a, b) => b.deg - a.deg));
    const candidates = [];
    let round = 0, added = true;
    while (added) {
      added = false;
      for (const q of topicQueues) {
        if (round < q.length) { candidates.push(q[round]); added = true; }
      }
      round++;
      if (candidates.length > 400) break;
    }
    const want = Math.min(state.labelCount, candidates.length);
    const placed = [];
    const pickLabel = (n, force) => {
      const [sx, sy] = screenXY(n);
      if (sx < 30 || sx > W - 120 || sy < 16 || sy > H - 16) return false;
      const text = n.short.length > 22 ? n.short.slice(0, 21) + "…" : n.short;
      const wpx = text.length * 11.5;
      const box = { x: sx, y: sy, w: wpx, h: 16 };
      if (!force) {
        for (const b of placed) {
          if (Math.abs(b.y - box.y) < 14 && box.x < b.x + b.w + 8 && box.x + box.w > b.x - 4) return false;
        }
      }
      placed.push(box);
      const r = nodeRadius(n) * Math.max(0.75, state.transform.k);
      ctx.font = `${n.i === focus ? 700 : 500} ${n.i === focus ? 12.5 : 11.5}px "Noto Sans CJK KR", "Noto Sans KR", sans-serif`;
      ctx.lineWidth = 3;
      ctx.strokeStyle = "rgba(8, 11, 18, .82)";
      ctx.strokeText(text, sx + r + 4, sy);
      ctx.fillStyle = n.i === focus ? "#ffffff" : "rgba(226, 236, 255, .86)";
      ctx.fillText(text, sx + r + 4, sy);
      return true;
    };
    let shown = 0;
    for (const n of candidates) {
      if (shown >= want) break;
      if (focus !== null && !(near && near.has(n.i))) continue;
      if (pickLabel(n, false)) shown++;
    }
    if (focus !== null) {
      const neigh = (state.adj.get(focus) || [])
        .filter((l) => l.score >= th)
        .map((l) => { const [a, b] = linkEnds(l); return { idx: a === focus ? b : a, score: l.score }; })
        .sort((a, b) => b.score - a.score);
      const k = Math.ceil(neigh.length * state.hoverPct / 100);
      neigh.slice(0, k).forEach((x) => pickLabel(nodes[x.idx], true));
      pickLabel(nodes[focus], true);
    }
  }

  let lastTick = 0;
  function throttledDraw() {
    const now = performance.now();
    if (now - lastTick > 34) { lastTick = now; draw(); }
  }

  // ------------------------------------------------------------ interaction
  function nearestNode(mx, my) {
    let best = null, bestD = 14;
    const nodes = state.nodes;
    for (const n of nodes) {
      const [sx, sy] = screenXY(n);
      const d = Math.hypot(sx - mx, sy - my);
      const r = nodeRadius(n) * Math.max(0.75, state.transform.k) + 4;
      if (d < Math.max(bestD, r) && d <= r) { best = n; bestD = d; }
    }
    return best;
  }

  function showTooltip(n, mx, my) {
    const tip = $("#net-tooltip");
    if (!n) { tip.style.display = "none"; return; }
    const neigh = (state.adj.get(n.i) || []).length;
    tip.innerHTML = `<div class="t">${escapeHtml(n.title)}</div>
      <div class="m">${n.age}대 · ${escapeHtml(n.field)} · 처리 ${n.year || "-"} · 찬성률 ${n.yes_rate == null ? "-" : n.yes_rate + "%"} · 연결 ${neigh}개<br>토픽: ${escapeHtml(n.label || "")}</div>`;
    tip.style.display = "block";
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    tip.style.left = Math.min(mx + 14, W - tw - 10) + "px";
    tip.style.top = Math.min(my + 14, H - th - 10) + "px";
  }

  function openDetail(n) {
    const box = $("#net-detail");
    box.style.display = "block";
    $("#net-detail-title").textContent = n.title;
    $("#net-detail-meta").innerHTML = `${n.age}대 · ${escapeHtml(n.field)} · 토픽 ${n.topic + 1} · 처리일 ${n.year || "-"}<br>표결 ${n.votes.toLocaleString()}건 · 찬성률 ${n.yes_rate == null ? "-" : n.yes_rate + "%"} · 코사인 연결 강도 ${n.deg}`;
    $("#net-detail-link").href = "/bills/" + n.id + "/";
    const neigh = (state.adj.get(n.i) || []).filter((l) => l.score >= activeThreshold())
      .map((l) => { const [a, b] = linkEnds(l); return { idx: a === n.i ? b : a, score: l.score }; })
      .sort((a, b) => b.score - a.score).slice(0, 6);
    const nodes = state.nodes;
    $("#net-detail-rel").innerHTML = "관련 법안 상위 " + neigh.length + "개<br>" +
      neigh.map((x) => `<a href="/bills/${nodes[x.idx].id}/" style="color:#7dd3fc">${escapeHtml(nodes[x.idx].short)}</a> <span style="color:#69758f">(${x.score.toFixed(2)})</span>`).join("<br>");
  }
  function closeDetail() { const b = $("#net-detail"); if (b) b.style.display = "none"; }

  function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

  function bindEvents() {
    canvas.addEventListener("mousemove", (e) => {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      if (state.drag) {
        state.transform.x += mx - state.drag.mx;
        state.transform.y += my - state.drag.my;
        state.drag.mx = mx; state.drag.my = my;
        draw();
        return;
      }
      const n = nearestNode(mx, my);
      const idx = n ? n.i : null;
      if (idx !== state.hover) {
        state.hover = idx;
        showTooltip(n, mx, my);
        draw();
      } else if (n) {
        showTooltip(n, mx, my);
      }
      canvas.style.cursor = n ? "pointer" : "grab";
    });
    canvas.addEventListener("mouseleave", () => { state.hover = null; showTooltip(null); draw(); });
    canvas.addEventListener("mousedown", (e) => {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      state.drag = { mx, my, sx: mx, sy: my };
    });
    window.addEventListener("mouseup", (e) => {
      if (!state.drag) return;
      const d = state.drag;
      state.drag = null;
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      if (Math.hypot(mx - d.sx, my - d.sy) > 5) return; // dragged, not clicked
      const n = nearestNode(mx, my);
      if (n) {
        state.history.push(n.i);
        state.selected = n.i;
        openDetail(n);
        draw();
      }
    });
    canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.08 : 0.92;
      state.zoom = Math.max(0.2, Math.min(1.2, state.zoom * factor));
      applyZoom();
    }, { passive: false });

    canvas.addEventListener("dblclick", () => { state.transform = { k: 1, x: 0, y: 0 }; state.zoom = 0.5; $("#net-zoom").value = 50; $("#net-zoom-val").textContent = "50"; draw(); });

    $("#net-field").addEventListener("change", (e) => { state.field = e.target.value; load(); });
    $("#net-topic").addEventListener("change", (e) => { state.topic = e.target.value; load(); });
    let searchTimer = null;
    $("#net-search").addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { state.q = e.target.value.trim(); load(); }, 380);
    });
    $("#net-zoom").addEventListener("input", (e) => {
      state.zoom = Number(e.target.value) / 100;
      $("#net-zoom-val").textContent = e.target.value;
      applyZoom();
    });
    $("#net-threshold").addEventListener("input", (e) => {
      state.threshold = Number(e.target.value) / 100;
      $("#net-th-val").textContent = state.threshold.toFixed(2);
      updateActiveLinks();
      draw();
    });
    $("#net-labels").addEventListener("input", (e) => {
      state.labelCount = Number(e.target.value);
      $("#net-label-val").textContent = e.target.value;
      draw();
    });
    $("#net-hover").addEventListener("input", (e) => {
      state.hoverPct = Number(e.target.value);
      $("#net-hover-val").textContent = e.target.value + "%";
      draw();
    });
    $("#net-reset").addEventListener("click", () => {
      state.field = "all"; state.topic = "all"; state.q = "";
      state.threshold = 0.22; state.labelCount = 10; state.hoverPct = 30; state.zoom = 0.5;
      state.transform = { k: 1, x: 0, y: 0 };
      $("#net-field").value = "all"; $("#net-topic").value = "all"; $("#net-search").value = "";
      $("#net-threshold").value = 22; $("#net-th-val").textContent = "0.22";
      $("#net-labels").value = 10; $("#net-label-val").textContent = "10";
      $("#net-hover").value = 30; $("#net-hover-val").textContent = "30%";
      $("#net-zoom").value = 50; $("#net-zoom-val").textContent = "50";
      state.selected = null; state.history = [];
      closeDetail();
      load();
    });
    $("#net-back").addEventListener("click", () => {
      state.history.pop();
      const prev = state.history.pop();
      if (prev !== undefined && state.nodes[prev]) {
        state.selected = prev;
        openDetail(state.nodes[prev]);
      } else { state.selected = null; closeDetail(); }
      draw();
    });
    $("#net-detail-close").addEventListener("click", () => { state.selected = null; closeDetail(); draw(); });
    window.addEventListener("resize", resize);
  }

  function applyZoom() {
    // zoom around the viewport centre
    const targetK = 0.55 + state.zoom * 0.95;
    const cx = W / 2, cy = H / 2;
    const prevK = state.transform.k;
    state.transform.x = cx - (cx - state.transform.x) * (targetK / prevK);
    state.transform.y = cy - (cy - state.transform.y) * (targetK / prevK);
    state.transform.k = targetK;
    draw();
  }

  async function init() {
    resize();
    bindEvents();
    state.transform = { k: 0.55 + state.zoom * 0.95, x: 0, y: 0 };
    await Promise.all([fetchTopics(), load()]);
    draw();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
