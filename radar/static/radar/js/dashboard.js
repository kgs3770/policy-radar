/* PolicyRadar — dashboard page (reference #1) */
(function () {
  "use strict";
  const C = {
    navy: "#0d2b6b", blue: "#0f5fd7", sky: "#3b82f6", pink: "#ef5e8a",
    teal: "#06b894", gold: "#f2b705", gray: "#a9b2c4", line: "#dfe4ee",
  };
  const AGE_COLOR = { 20: "#06b894", 21: "#ef5e8a", 22: "#0d2b6b" };
  const AGE_NAME = { 20: "제20대", 21: "제21대", 22: "제22대" };
  const VOTE_COLORS = { "찬성": C.teal, "반대": C.pink, "기권": C.gold, "불참": C.gray };
  const FIELD_COLORS = ["#0d2b6b", "#0f5fd7", "#0ea5e9", "#06b894", "#65a30d", "#ca8a04", "#ea580c",
    "#e11d48", "#9333ea", "#7c3aed", "#475569", "#0891b2", "#16a34a", "#d97706", "#db2777", "#4f46e5", "#94a3b8"];

  const state = { age: "", tab: "summary", sub: "overview", data: null, fieldSel: null, voteFilter: "all" };

  const fmt = (n) => (n === null || n === undefined ? "-" : Number(n).toLocaleString("ko-KR"));
  const pct = (n) => (n === null || n === undefined ? "-" : Number(n).toFixed(1) + "%");
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function fieldColor(name) {
    if (!state.data) return "#94a3b8";
    const idx = state.data.by_field.findIndex((f) => f.field === name);
    return FIELD_COLORS[(idx < 0 ? 0 : idx) % FIELD_COLORS.length];
  }

  // ------------------------------------------------------------ fetching
  async function load() {
    const qs = state.age ? `?age=${state.age}` : "";
    const res = await fetch(`/api/dashboard/${qs}`);
    state.data = await res.json();
    if (!state.fieldSel || !state.data.by_field.some((f) => f.field === state.fieldSel)) {
      state.fieldSel = state.data.by_field.length ? state.data.by_field[0].field : null;
    }
    const k = state.data.kpi;
    $("#filter-summary").textContent =
      `${state.age ? AGE_NAME[state.age] : "전체 20~22대"} · 가결 법률안 ${fmt(k.passed)}건 · 표결 기록 ${fmt(k.vote_records)}건 · 분석 법안 ${fmt(k.analyzed)}건`;
    render();
  }

  // ------------------------------------------------------------ overview
  function renderOverview() {
    const d = state.data, k = d.kpi;
    const selAge = state.age ? Number(state.age) : null;
    const ages = [22, 21, 20].map((a) => d.by_age.find((x) => x.age === a));
    const maxPassed = Math.max(...ages.map((a) => a.passed));

    const tiles = [
      ["가결 법률안", fmt(k.passed), "건", state.age ? AGE_NAME[state.age] + " 수집분" : "제20·21·22대 합계"],
      ["표결 법안", fmt(k.voted), "건", `가결안의 ${pct(k.voted_rate)}에 본회의 표결 기록`],
      ["표결 기록", fmt(k.vote_records), "건", "찬성·반대·기권·불참 전체"],
      ["키워드 분석", fmt(k.analyzed), "건", `가결안의 ${pct(k.analyzed_rate)} · TF-IDF 입력`],
      ["찬반 기준 찬성률", pct(k.yes_rate), "", `법안 평균 ${pct(k.avg_bill_yes_rate)} · 반대표 ${fmt(k.no)}건`],
    ];
    const kpiStrip = tiles.map((t) => `
      <div class="kpi-tile"><div class="lbl">${t[0]}</div>
        <div class="val">${t[1]}<small>${t[2]}</small></div><div class="sub">${t[3]}</div></div>`).join("");

    let note;
    if (selAge === 22) {
      const b = d.by_age.find((x) => x.age === 21);
      note = `제21대 전체 ${fmt(b.passed)}건 대비 ${fmt(k.passed - b.passed)}건 (${((k.passed - b.passed) / b.passed * 100).toFixed(1)}%) · 22대는 2025-05-01까지 수집분`;
    } else if (selAge === 21) {
      const b = d.by_age.find((x) => x.age === 20);
      note = `제20대 전체 ${fmt(b.passed)}건 대비 ${fmt(k.passed - b.passed)}건 (${((k.passed - b.passed) / b.passed * 100).toFixed(1)}%)`;
    } else if (selAge === 20) {
      const b = d.by_age.find((x) => x.age === 22);
      note = `제22대 수집분 ${fmt(b.passed)}건(2025-05-01까지) 대비 +${fmt(k.passed - b.passed)}건`;
    } else {
      note = `제20·21·22대 합계 ${fmt(k.passed)}건 · 표결 기준 2016-06-09 ~ 2025-05-01`;
    }

    // TOP 5 repeat-normalised titles
    const top5 = d.top_titles.slice(0, 5).map((t, i) => `
      <tr><td class="c rank">${i + 1}</td><td class="c"><span class="tag-age">${t.ages.map((a) => a + "대").join("·")}</span></td>
      <td class="title">${esc(t.title)}</td><td class="r"><b>${fmt(t.count)}</b></td></tr>`).join("");

    const vf = state.voteFilter;
    const voteParts = [
      ["찬성", k.yes], ["반대", k.no], ["기권", k.abstain], ["불참", k.absent],
    ].filter((p) => vf === "all" || p[0] === vf);
    const voteMax = Math.max(...voteParts.map((p) => p[1]), 1);
    const voteBars = voteParts.map(([lbl, v]) => `
      <div class="bar-row"><span class="n">${lbl}</span>
        <div class="track"><div class="fill" style="width:${(v / voteMax * 100).toFixed(2)}%;background:${VOTE_COLORS[lbl]}"></div></div>
        <span class="v">${fmt(v)}</span></div>`).join("");

    const fld = d.by_field.find((f) => f.field === state.fieldSel) || d.by_field[0];
    const fieldOpts = d.by_field.map((f) => `<option value="${esc(f.field)}" ${f.field === state.fieldSel ? "selected" : ""}>${esc(f.field)} (${fmt(f.count)}건)</option>`).join("");
    const fieldMax = Math.max(...d.by_field.map((f) => f.count), 1);
    const fldBars = fld ? `
      <div class="bar-row"><span class="n">분석 법안</span><div class="track"><div class="fill" style="width:${(fld.count / fieldMax * 100).toFixed(2)}%;background:${C.teal}"></div></div><span class="v">${fmt(fld.count)}</span></div>
      <div class="bar-row"><span class="n">표결 법안</span><div class="track"><div class="fill" style="width:${(fld.voted / fieldMax * 100).toFixed(2)}%;background:${C.blue}"></div></div><span class="v">${fmt(fld.voted)}</span></div>
      <div class="bar-row"><span class="n">찬반 찬성률</span><div class="track"><div class="fill" style="width:${fld.yes_rate}%;background:${C.gold}"></div></div><span class="v">${pct(fld.yes_rate)}</span></div>` : "";
    const fieldGaugeVal = fld ? fld.share : 0;

    $("#sub-overview").innerHTML = `
      <div class="kpi-strip">${kpiStrip}</div>
      <div class="dash-grid two">
        <div class="card kpi-card">
          <div class="kpi-title"><span>가결 법률안</span><span class="big blue">${fmt(k.passed)}</span><span>건</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note">• ${note}</div>
          <div style="display:flex;align-items:center;gap:10px;margin-top:8px">
            <div style="width:215px;flex:none">
              <svg id="ov-donut" viewBox="0 0 220 210" width="215" height="205"></svg>
              <div class="donut-legend">
                <i style="background:${AGE_COLOR[22]}"></i>제22대 ${fmt((ages[0] || {}).passed)}건
                <i style="background:${AGE_COLOR[21]};margin-left:8px"></i>제21대 ${fmt((ages[1] || {}).passed)}건
                <i style="background:${AGE_COLOR[20]};margin-left:8px"></i>제20대 ${fmt((ages[2] || {}).passed)}건
              </div>
            </div>
            <div style="flex:1">
              ${ages.map((a) => `
                <div class="bar-row"><span class="n" style="width:64px">${AGE_NAME[a.age]}</span>
                  <div class="track" style="height:22px"><div class="fill" style="width:${(a.passed / maxPassed * 100).toFixed(2)}%;background:${AGE_COLOR[a.age]};opacity:${selAge && selAge !== a.age ? 0.32 : 1}"></div></div>
                  <span class="v">${fmt(a.passed)}</span></div>`).join("")}
              <div class="hint" style="margin-top:6px">대수별 가결 법률안 수 · 선택 대수 강조</div>
            </div>
          </div>
        </div>

        <div class="card kpi-card">
          <div class="kpi-title"><span>가결 법률안 반복 처리 TOP 5</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note" style="border-top:none;padding-top:2px">같은 법률안(제목 정규화)이 반복 제안·가결된 횟수</div>
          <table class="data" style="margin-top:4px">
            <thead><tr><th class="c">순위</th><th class="c">대수</th><th>법률안</th><th class="r">처리 횟수</th></tr></thead>
            <tbody>${top5 || '<tr><td colspan="4" class="empty-state">데이터 없음</td></tr>'}</tbody>
          </table>
          <div class="hint" style="margin-top:6px">표시: 상위 5건 · 전체 순위는 <a href="#" data-jump="top">가결 법률안 TOP</a> 탭</div>
        </div>

        <div class="card kpi-card">
          <div class="kpi-title"><span>표결 결과</span><span class="big">${fmt(k.vote_records)}</span><span>건</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note">• 찬성 비중 ${pct(k.yes_share)} · 찬반 기준 찬성률 ${pct(k.yes_rate)} · 법안별 평균 찬성률 ${pct(k.avg_bill_yes_rate)}</div>
          <div class="seg" id="vote-seg" style="margin:9px 0 6px">
            ${["all", "찬성", "반대", "기권", "불참"].map((v) => `<button data-v="${v}" class="${vf === v ? "on" : ""}">${v === "all" ? "전체" : v}</button>`).join("")}
          </div>
          <div style="display:flex;align-items:center;gap:14px">
            <div style="flex:1">${voteBars}</div>
            <div style="width:185px;flex:none;text-align:center">
              <svg id="ov-gauge" viewBox="0 0 190 150" width="180" height="142"></svg>
              <div class="hint" style="margin-top:-8px">찬성 / 전체 표결 기록</div>
            </div>
          </div>
        </div>

        <div class="card kpi-card">
          <div class="kpi-title"><span>정책 분야별 현황</span><span class="unit">(단위: 건 · 자체 분류)</span></div>
          <select id="ov-field-select" style="width:100%;margin:8px 0 6px;padding:8px 10px;border:1px solid var(--line);border-radius:5px;font-size:13px">${fieldOpts}</select>
          <div class="kpi-note" style="border-top:none;padding-top:0">• 법안 소관위원회 컬럼이 원본에 없어 키워드 사전으로 분류한 16개 정책 분야 기준</div>
          <div style="display:flex;align-items:center;gap:14px">
            <div style="flex:1">${fldBars}</div>
            <div style="width:185px;flex:none;text-align:center">
              <svg id="ov-field-gauge" viewBox="0 0 190 150" width="180" height="142"></svg>
              <div class="hint" style="margin-top:-8px">전체 분석 법안 중 비중</div>
            </div>
          </div>
        </div>
      </div>`;

    drawDonut("#ov-donut", ages.map((a) => ({ label: AGE_NAME[a.age], value: a.passed, color: AGE_COLOR[a.age] })), { inner: 58, outer: 104, size: 220, height: 210 });
    drawGauge("#ov-gauge", k.yes_share, C.navy, "찬성률");
    drawGauge("#ov-field-gauge", fieldGaugeVal, C.teal, "분야 비중", 100);

    $$("#vote-seg button").forEach((btn) => btn.addEventListener("click", () => {
      state.voteFilter = btn.dataset.v;
      renderOverview();
    }));
    const fsel = $("#ov-field-select");
    if (fsel) fsel.addEventListener("change", () => { state.fieldSel = fsel.value; renderOverview(); });
    $$('#sub-overview [data-jump]').forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); switchTab(a.dataset.jump); }));
  }

  // ------------------------------------------------------------ vote sub
  function renderVote() {
    const d = state.data;
    const parts = ["찬성", "반대", "기권", "불참"];
    const rows = d.by_age.map((a) => {
      const total = a.vote_records || 1;
      const seg = parts.map((p) => {
        const key = { "찬성": "yes", "반대": "no", "기권": "abstain", "불참": "absent" }[p];
        const w = a[key] / total * 100;
        return `<i style="width:${w.toFixed(2)}%;background:${VOTE_COLORS[p]}" title="${p} ${fmt(a[key])}건 (${w.toFixed(1)}%)"></i>`;
      }).join("");
      return `<tr>
        <td><b>${AGE_NAME[a.age]}</b></td><td class="r">${fmt(a.voted)}</td><td class="r">${fmt(a.yes)}</td>
        <td class="r">${fmt(a.no)}</td><td class="r">${fmt(a.abstain)}</td><td class="r">${fmt(a.absent)}</td>
        <td style="width:230px"><div class="vote-mini"><div class="bar" style="width:170px;display:flex;background:#eef1f6"><i style="display:block">${seg}</i></div></div></td>
        <td class="r"><b>${pct(a.yes_share)}</b></td><td class="r">${pct(a.yes_rate)}</td></tr>`;
    }).join("");
    const k = d.kpi;
    $("#sub-vote").innerHTML = `
      <div class="dash-grid two">
        <div class="card kpi-card">
          <div class="kpi-title"><span>대수별 표결 결과 구성</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note">• 전체 표결 기록 ${fmt(k.vote_records)}건 · 찬성 ${fmt(k.yes)} · 반대 ${fmt(k.no)} · 기권 ${fmt(k.abstain)} · 불참 ${fmt(k.absent)}</div>
          <div class="legend" style="margin:8px 0 6px">${parts.map((p) => `<span><i style="background:${VOTE_COLORS[p]}"></i>${p}</span>`).join("")}</div>
          <svg id="vote-stack" viewBox="0 0 560 240" width="100%" height="240"></svg>
        </div>
        <div class="card kpi-card">
          <div class="kpi-title"><span>표결 요약 지표</span></div>
          <div class="kpi-note">• 찬반 기준 찬성률 = 찬성 / (찬성 + 반대) · 반대표가 1건 이상 있었던 법안 ${fmt(k.contested_bills)}건 (${pct(k.contested_rate)})</div>
          <div class="kpi-big-number" style="margin-top:10px">${pct(k.yes_rate)}<small>찬반 기준 찬성률</small></div>
          <div class="kpi-big-number" style="font-size:26px">${pct(k.yes_share)}<small>전체 표결 기록 중 찬성 비중</small></div>
          <div class="kpi-big-number" style="font-size:26px">${pct(k.avg_bill_yes_rate)}<small>법안별 찬성률 평균</small></div>
        </div>
      </div>
      <div class="card" style="margin-top:14px;padding:8px 14px 12px">
        <table class="data">
          <thead><tr><th>대수</th><th class="r">표결 법안</th><th class="r">찬성</th><th class="r">반대</th><th class="r">기권</th><th class="r">불참</th><th>구성</th><th class="r">찬성 비중</th><th class="r">찬반 찬성률</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
    drawStackedAges("#vote-stack", d.by_age);
  }

  // ------------------------------------------------------------ field sub
  function renderField() {
    const d = state.data;
    const max = Math.max(...d.by_field.map((f) => f.count), 1);
    const rows = d.by_field.map((f, i) => {
      const segs = [20, 21, 22].map((a) => `<i style="width:${(f.by_age[a] / max * 100).toFixed(2)}%;background:${AGE_COLOR[a]}" title="${AGE_NAME[a]} ${fmt(f.by_age[a])}건"></i>`).join("");
      return `<tr>
        <td class="c rank">${i + 1}</td><td><b>${esc(f.field)}</b></td>
        <td style="width:46%"><div style="display:flex;height:16px;background:#f1f4f9;border-radius:2px;overflow:hidden">${segs}</div></td>
        <td class="r"><b>${fmt(f.count)}</b></td><td class="r">${pct(f.share)}</td><td class="r">${fmt(f.voted)}</td><td class="r">${pct(f.yes_rate)}</td></tr>`;
    }).join("");
    $("#sub-field").innerHTML = `
      <div class="card kpi-card">
        <div class="kpi-title"><span>16개 정책 분야별 가결 법률안</span><span class="unit">(단위: 건 · 키워드 사전 자체 분류)</span></div>
        <div class="kpi-note">• 막대는 분야별 분석 법안 수(대수별 색 구간) · 법안 소관위원회가 아닌 키워드 기반 분류임을 표기</div>
        <div class="legend" style="margin:8px 0 4px">${[20, 21, 22].map((a) => `<span><i style="background:${AGE_COLOR[a]}"></i>${AGE_NAME[a]}</span>`).join("")}</div>
        <table class="data">
          <thead><tr><th class="c">순위</th><th>정책 분야</th><th>분석 법안 (대수별)</th><th class="r">법안 수</th><th class="r">비중</th><th class="r">표결 법안</th><th class="r">찬반 찬성률</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
      <div class="card kpi-card" style="margin-top:14px">
        <div class="kpi-title"><span>분야별 핵심 키워드 (상위 6개 법안의 대표 용어)</span></div>
        <div class="kpi-note">• TF-IDF + K-Means 토픽 모델에서 해당 분야 상위 토픽 대표 용어 · 자세히 보려면 <a href="/topics/">토픽 거리맵</a></div>
        <div class="dash-grid three" style="margin-top:8px">
          ${d.by_field.slice(0, 6).map((f) => `<div class="card" style="padding:10px 12px;box-shadow:none"><b>${esc(f.field)}</b><div class="hint">${fmt(f.count)}건 · 표결 ${fmt(f.voted)}건</div><div style="margin-top:5px;font-size:12px;color:#4b5568">대표 용어: <a href="/bills/?field=${encodeURIComponent(f.field)}">법안 목록 보기 →</a></div></div>`).join("")}
        </div>
      </div>`;
  }

  // ------------------------------------------------------------ party sub
  function renderParty() {
    const d = state.data;
    const maxVotes = Math.max(...d.by_party.map((p) => p.vote_records), 1);
    const parts = ["찬성", "반대", "기권", "불참"];
    const keyMap = { "찬성": "yes", "반대": "no", "기권": "abstain", "불참": "absent" };
    const rows = d.by_party.map((p) => {
      const seg = parts.map((k) => `<i style="width:${(p[keyMap[k]] / (p.vote_records || 1) * 100).toFixed(2)}%;background:${VOTE_COLORS[k]}" title="${k} ${fmt(p[keyMap[k]])}건"></i>`).join("");
      return `<tr>
        <td><span class="badge" style="background:${p.color}1a;color:#1a2333"><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${p.color};margin-right:5px"></i>${esc(p.party)}</span></td>
        <td class="r">${fmt(p.seats)}</td><td class="r">${fmt(p.vote_records)}</td>
        <td style="width:30%"><div style="display:flex;height:14px;background:#eef1f6;border-radius:2px;overflow:hidden">${seg}</div></td>
        <td class="r"><b>${pct(p.yes_share)}</b></td><td class="r">${pct(p.yes_rate)}</td><td class="r">${pct(p.absent_rate)}</td></tr>`;
    }).join("");
    $("#sub-party").innerHTML = `
      <div class="card kpi-card">
        <div class="kpi-title"><span>정당별 표결 성향</span><span class="unit">(표결 기록 기준)</span></div>
        <div class="kpi-note">• 정당명은 원본 member.csv의 대수별 정당명 그대로 · 의석은 대수별 의원 명부 기준(연인원) · ${state.age ? AGE_NAME[state.age] : "20~22대 전체"}</div>
        <div class="legend" style="margin:8px 0 4px">${parts.map((p) => `<span><i style="background:${VOTE_COLORS[p]}"></i>${p}</span>`).join("")}</div>
        <table class="data">
          <thead><tr><th>정당</th><th class="r">의석 합</th><th class="r">표결 기록</th><th>표결 구성</th><th class="r">찬성 비중</th><th class="r">찬반 찬성률</th><th class="r">불참 비중</th></tr></thead>
          <tbody>${rows || '<tr><td colspan="7" class="empty-state">데이터 없음</td></tr>'}</tbody>
        </table>
      </div>`;
  }

  // ------------------------------------------------------------ year sub
  function renderYear() {
    const d = state.data;
    const rows = d.by_year.map((y) => `<tr><td class="c"><b>${y.year}</b></td><td class="r">${fmt(y.voted)}</td><td class="r">${fmt(y.yes)}</td><td class="r">${fmt(y.no)}</td><td class="r">${fmt(y.abstain)}</td><td class="r">${fmt(y.absent)}</td><td class="r">${pct(y.yes_share)}</td><td class="r">${pct(y.yes_rate)}</td></tr>`).join("");
    $("#sub-year").innerHTML = `
      <div class="card kpi-card">
        <div class="kpi-title"><span>연도별 처리 추이 (표결일 기준)</span><span class="unit">(단위: 건)</span></div>
        <div class="kpi-note">• 막대: 연도별 표결 법안 수(좌축) · 선: 전체 표결 기록 중 찬성 비중 %(우축) · 대수 경계(2020·2024)에 걸쳐 연도는 표결일 기준</div>
        <svg id="year-chart" viewBox="0 0 1040 330" width="100%" height="330"></svg>
      </div>
      <div class="card" style="margin-top:14px;padding:8px 14px 12px">
        <table class="data">
          <thead><tr><th class="c">연도</th><th class="r">표결 법안</th><th class="r">찬성</th><th class="r">반대</th><th class="r">기권</th><th class="r">불참</th><th class="r">찬성 비중</th><th class="r">찬반 찬성률</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
    drawYearChart("#year-chart", d.by_year);
  }

  // ------------------------------------------------------------ top
  function billLink(b) {
    const t = b.title || `의안번호 ${b.bill_no || ""}`;
    return `<a href="/bills/${b.bill_id}/">${esc(t)}</a>`;
  }
  function topTables(limit) {
    const d = state.data;
    const tt = d.top_titles.slice(0, limit || 10).map((t, i) => `<tr><td class="c rank">${i + 1}</td><td class="c"><span class="tag-age">${t.ages.map((a) => a + "대").join("·")}</span></td><td>${esc(t.title)}</td><td class="r"><b>${fmt(t.count)}</b></td></tr>`).join("");
    const contested = d.top_votes.contested.map((b, i) => `<tr><td class="c rank">${i + 1}</td><td>${billLink(b)}</td><td class="r">${fmt(b.vote_yes)}</td><td class="r"><b>${fmt(b.vote_no)}</b></td><td class="r">${pct(b.yes_rate)}</td></tr>`).join("");
    const lowest = d.top_votes.lowest_yes_rate.map((b, i) => `<tr><td class="c rank">${i + 1}</td><td>${billLink(b)}</td><td class="r">${fmt(b.vote_yes)}</td><td class="r">${fmt(b.vote_no)}</td><td class="r"><b>${pct(b.yes_rate)}</b></td></tr>`).join("");
    const landslide = d.top_votes.landslide.map((b, i) => `<tr><td class="c rank">${i + 1}</td><td>${billLink(b)}</td><td class="r"><b>${fmt(b.vote_yes)}</b></td><td class="r">${fmt(b.vote_no)}</td><td class="r">${pct(b.yes_rate)}</td></tr>`).join("");
    return `
      <div class="dash-grid two">
        <div class="card kpi-card">
          <div class="kpi-title"><span>반복 처리 법률안 TOP ${limit || 10}</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note">• 동일 제목(대안·개정 표기 제거) 법률안이 가결된 횟수</div>
          <table class="data"><thead><tr><th class="c">순위</th><th class="c">대수</th><th>법률안</th><th class="r">처리 횟수</th></tr></thead><tbody>${tt}</tbody></table>
        </div>
        <div class="card kpi-card">
          <div class="kpi-title"><span>반대표가 많았던 법안</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note">• 본회의 표결에서 반대표가 가장 많았던 가결 법안</div>
          <table class="data"><thead><tr><th class="c">순위</th><th>법안</th><th class="r">찬성</th><th class="r">반대</th><th class="r">찬성률</th></tr></thead><tbody>${contested}</tbody></table>
        </div>
        <div class="card kpi-card">
          <div class="kpi-title"><span>찬성률이 가장 낮은 법안</span><span class="unit">(찬성 / 찬반)</span></div>
          <div class="kpi-note">• 표결 기록 법안 중 찬반 기준 찬성률 최저</div>
          <table class="data"><thead><tr><th class="c">순위</th><th>법안</th><th class="r">찬성</th><th class="r">반대</th><th class="r">찬성률</th></tr></thead><tbody>${lowest}</tbody></table>
        </div>
        <div class="card kpi-card">
          <div class="kpi-title"><span>찬성표가 가장 많았던 법안</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note">• 표결 찬성표 수 기준</div>
          <table class="data"><thead><tr><th class="c">순위</th><th>법안</th><th class="r">찬성</th><th class="r">반대</th><th class="r">찬성률</th></tr></thead><tbody>${landslide}</tbody></table>
        </div>
      </div>`;
  }
  function renderTopSub() { $("#sub-top").innerHTML = topTables(10); }

  // ------------------------------------------------------------ compare
  function renderCompare() {
    const d = state.data;
    const ages = d.by_age;
    const selAge = state.age ? Number(state.age) : null;
    const cards = ages.map((a) => `
      <div class="card kpi-card" style="border-top:4px solid ${AGE_COLOR[a.age]}">
        <div class="kpi-title"><span>${AGE_NAME[a.age]}</span><span class="unit">${a.age === 22 ? "2024-05 ~ 2025-05-01 수집분" : a.age === 21 ? "2020-05 ~ 2024-05" : "2016-06 ~ 2020-05"}</span></div>
        <div class="kpi-big-number">${fmt(a.passed)}<small>가결 법률안</small></div>
        <div class="kpi-note">
          • 표결 법안 ${fmt(a.voted)}건 (${pct(a.voted_rate)}) · 키워드 분석 ${fmt(a.analyzed)}건<br>
          • 표결 기록 ${fmt(a.vote_records)}건 · 찬성 비중 ${pct(a.yes_share)}<br>
          • 찬반 기준 찬성률 ${pct(a.yes_rate)} · 법안 평균 ${pct(a.avg_bill_yes_rate)}
        </div>
      </div>`).join("");
    const table = ages.map((a) => `<tr${selAge === a.age ? ' style="background:#eef4ff"' : ""}><td><b>${AGE_NAME[a.age]}</b></td><td class="r">${fmt(a.passed)}</td><td class="r">${fmt(a.voted)}</td><td class="r">${fmt(a.analyzed)}</td><td class="r">${fmt(a.vote_records)}</td><td class="r">${fmt(a.yes)}</td><td class="r">${fmt(a.no)}</td><td class="r">${pct(a.yes_share)}</td><td class="r">${pct(a.yes_rate)}</td></tr>`).join("");
    $("#panel-compare").innerHTML = `
      <div class="dash-grid three">${cards}</div>
      <div class="card kpi-card" style="margin-top:14px">
        <div class="kpi-title"><span>대수별 비교 차트</span><span class="unit">(단위: 건)</span></div>
        <div class="legend" style="margin:6px 0 2px"><span><i style="background:${AGE_COLOR[22]}"></i>제22대</span><span><i style="background:${AGE_COLOR[21]}"></i>제21대</span><span><i style="background:${AGE_COLOR[20]}"></i>제20대</span></div>
        <svg id="compare-chart" viewBox="0 0 1000 290" width="100%" height="290"></svg>
      </div>
      <div class="card" style="margin-top:14px;padding:8px 14px 12px">
        <table class="data"><thead><tr><th>대수</th><th class="r">가결 법률안</th><th class="r">표결 법안</th><th class="r">키워드 분석</th><th class="r">표결 기록</th><th class="r">찬성</th><th class="r">반대</th><th class="r">찬성 비중</th><th class="r">찬반 찬성률</th></tr></thead><tbody>${table}</tbody></table>
      </div>`;
    drawCompareChart("#compare-chart", ages);
  }

  function renderTopFull() { $("#panel-top").innerHTML = topTables(15); }

  function renderFieldsFull() {
    const d = state.data;
    const max = Math.max(...d.by_field.map((f) => f.count), 1);
    const fieldBars = d.by_field.map((f, i) => `
      <div class="bar-row"><span class="n" title="${esc(f.field)}" style="width:150px">${esc(f.field)}</span>
        <div class="track" style="height:18px"><div class="fill" style="width:${(f.count / max * 100).toFixed(2)}%;background:${FIELD_COLORS[i % FIELD_COLORS.length]}"></div></div>
        <span class="v">${fmt(f.count)} · ${pct(f.share)}</span></div>`).join("");
    const maxKw = Math.max(...d.top_keywords.slice(0, 25).map((k) => k.docs), 1);
    const kwBars = d.top_keywords.slice(0, 25).map((k, i) => `
      <div class="bar-row"><span class="n" style="width:120px">${i + 1}. <a href="/trends/?kw=${encodeURIComponent(k.term)}">${esc(k.term)}</a></span>
        <div class="track" style="height:16px"><div class="fill" style="width:${(k.docs / maxKw * 100).toFixed(2)}%;background:#3b82f6"></div></div>
        <span class="v">${fmt(k.docs)}건</span></div>`).join("");
    $("#panel-fields").innerHTML = `
      <div class="dash-grid two">
        <div class="card kpi-card">
          <div class="kpi-title"><span>정책 분야별 가결 법률안 TOP</span><span class="unit">(단위: 건)</span></div>
          <div class="kpi-note">• 키워드 사전 기반 자체 분류 16개 분야 · ${state.age ? AGE_NAME[state.age] : "20~22대 전체"}</div>
          <div style="margin-top:8px">${fieldBars}</div>
        </div>
        <div class="card kpi-card">
          <div class="kpi-title"><span>정책 키워드 TOP 25</span><span class="unit">(언급 법안 수)</span></div>
          <div class="kpi-note">• TF-IDF 어휘 기준 · 키워드를 누르면 이슈 변화 화면으로 이동</div>
          <div style="margin-top:8px">${kwBars}</div>
        </div>
      </div>`;
  }

  // ------------------------------------------------------------ svg charts
  function drawDonut(sel, data, opts) {
    const svg = d3.select(sel);
    svg.selectAll("*").remove();
    const size = opts.size || 220;
    const g = svg.append("g").attr("transform", `translate(${size / 2},${(opts.height || size) / 2})`);
    const pie = d3.pie().value((d) => d.value).sort(null);
    const arc = d3.arc().innerRadius(opts.inner || 55).outerRadius(opts.outer || 100).padAngle(0.012);
    g.selectAll("path").data(pie(data)).join("path")
      .attr("d", arc)
      .attr("fill", (d) => d.data.color)
      .attr("stroke", "#fff").attr("stroke-width", 1.5)
      .append("title").text((d) => `${d.data.label}: ${fmt(d.data.value)}건 (${(d.data.value / d3.sum(data, (x) => x.value) * 100).toFixed(1)}%)`);
    // centre total
    g.append("text").attr("text-anchor", "middle").attr("y", 0).attr("font-size", 20).attr("font-weight", 800).attr("fill", "#0d2b6b")
      .text(fmt(d3.sum(data, (d) => d.value)));
    g.append("text").attr("text-anchor", "middle").attr("y", 18).attr("font-size", 11).attr("fill", "#7c8598").text("가결 법률안");
  }

  function drawGauge(sel, value, color, label, max) {
    const svg = d3.select(sel);
    svg.selectAll("*").remove();
    const W = 190, H = 150, cx = 95, cy = 88, r = 58;
    const g = svg.append("g").attr("transform", `translate(${cx},${cy})`);
    const domainMax = max || 100;
    const v = Math.max(0, Math.min(value, domainMax));
    const arcBg = d3.arc().innerRadius(r - 11).outerRadius(r).startAngle(-Math.PI * 0.75).endAngle(Math.PI * 0.75).cornerRadius(6);
    const arcFg = d3.arc().innerRadius(r - 11).outerRadius(r).startAngle(-Math.PI * 0.75).endAngle(-Math.PI * 0.75 + Math.PI * 1.5 * (v / domainMax)).cornerRadius(6);
    g.append("path").attr("d", arcBg()).attr("fill", "#e9eef7");
    g.append("path").attr("d", arcFg()).attr("fill", color);
    g.append("text").attr("text-anchor", "middle").attr("y", 7).attr("font-size", 24).attr("font-weight", 800).attr("fill", "#0d2b6b").text(pct(v));
    g.append("text").attr("text-anchor", "middle").attr("y", 27).attr("font-size", 11).attr("fill", "#7c8598").text(label);
  }

  function drawStackedAges(sel, byAge) {
    const svg = d3.select(sel);
    svg.selectAll("*").remove();
    const W = 560, H = 240, m = { t: 14, r: 14, b: 28, l: 56 };
    const parts = ["찬성", "반대", "기권", "불참"];
    const keys = ["yes", "no", "abstain", "absent"];
    const x = d3.scaleBand().domain(byAge.map((a) => a.age)).range([m.l, W - m.r]).padding(0.35);
    const y = d3.scaleLinear().domain([0, 100]).range([H - m.b, m.t]);
    const g = svg.append("g");
    [0, 25, 50, 75, 100].forEach((t) => {
      g.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(t)).attr("y2", y(t)).attr("stroke", "#eef1f6");
      g.append("text").attr("x", m.l - 6).attr("y", y(t) + 4).attr("text-anchor", "end").attr("font-size", 10.5).attr("fill", "#7c8598").text(t + "%");
    });
    byAge.forEach((a) => {
      let acc = 0;
      const row = parts.map((p, i) => ({ p, k: keys[i], v: a[keys[i]] / (a.vote_records || 1) * 100 }));
      row.forEach((d) => {
        g.append("rect").attr("x", x(a.age)).attr("y", y(acc + d.v)).attr("width", x.bandwidth()).attr("height", Math.max(y(acc) - y(acc + d.v), 0))
          .attr("fill", VOTE_COLORS[d.p]).append("title").text(`${AGE_NAME[a.age]} ${d.p}: ${fmt(a[d.k])}건 (${d.v.toFixed(1)}%)`);
        acc += d.v;
      });
      g.append("text").attr("x", x(a.age) + x.bandwidth() / 2).attr("y", H - 8).attr("text-anchor", "middle").attr("font-size", 12).attr("font-weight", 700).attr("fill", "#334").text(AGE_NAME[a.age]);
    });
  }

  function drawYearChart(sel, byYear) {
    const svg = d3.select(sel);
    svg.selectAll("*").remove();
    const W = 1040, H = 330, m = { t: 20, r: 56, b: 36, l: 52 };
    const g = svg.append("g");
    const x = d3.scaleBand().domain(byYear.map((y) => y.year)).range([m.l, W - m.r]).padding(0.32);
    const yL = d3.scaleLinear().domain([0, d3.max(byYear, (y) => y.voted) * 1.15]).range([H - m.b, m.t]);
    const yR = d3.scaleLinear().domain([50, 90]).range([H - m.b, m.t]);
    // grid + left axis
    yL.ticks(5).forEach((t) => {
      g.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", yL(t)).attr("y2", yL(t)).attr("stroke", "#eef1f6");
      g.append("text").attr("x", m.l - 8).attr("y", yL(t) + 4).attr("text-anchor", "end").attr("font-size", 10.5).attr("fill", "#7c8598").text(fmt(t));
    });
    yR.ticks(4).forEach((t) => {
      g.append("text").attr("x", W - m.r + 8).attr("y", yR(t) + 4).attr("text-anchor", "start").attr("font-size", 10.5).attr("fill", "#0a7a62").text(t + "%");
    });
    g.append("text").attr("x", m.l).attr("y", 12).attr("font-size", 10.5).attr("fill", "#7c8598").text("표결 법안 수(건)");
    g.append("text").attr("x", W - m.r).attr("y", 12).attr("text-anchor", "end").attr("font-size", 10.5).attr("fill", "#0a7a62").text("찬성 비중(%)");
    // bars
    g.selectAll("rect.bar").data(byYear).join("rect").attr("class", "bar")
      .attr("x", (d) => x(d.year)).attr("y", (d) => yL(d.voted)).attr("width", x.bandwidth())
      .attr("height", (d) => H - m.b - yL(d.voted)).attr("rx", 2)
      .attr("fill", (d) => d.year >= 2024 ? "#0d2b6b" : d.year >= 2020 ? "#0f5fd7" : "#3b82f6")
      .attr("opacity", 0.86)
      .append("title").text((d) => `${d.year}년 · 표결 법안 ${fmt(d.voted)}건 · 찬성 비중 ${d.yes_share}%`);
    // x axis labels
    g.selectAll("text.x").data(byYear).join("text").attr("class", "x")
      .attr("x", (d) => x(d.year) + x.bandwidth() / 2).attr("y", H - 12).attr("text-anchor", "middle")
      .attr("font-size", 11).attr("fill", "#4b5568").text((d) => d.year);
    // line
    const line = d3.line().x((d) => x(d.year) + x.bandwidth() / 2).y((d) => yR(d.yes_share));
    g.append("path").datum(byYear).attr("d", line).attr("fill", "none").attr("stroke", "#06b894").attr("stroke-width", 2.4);
    g.selectAll("circle.pt").data(byYear).join("circle").attr("class", "pt")
      .attr("cx", (d) => x(d.year) + x.bandwidth() / 2).attr("cy", (d) => yR(d.yes_share)).attr("r", 3.6)
      .attr("fill", "#06b894").attr("stroke", "#fff").attr("stroke-width", 1.5)
      .append("title").text((d) => `${d.year} · 찬성 비중 ${d.yes_share}%`);
    // value labels on bars
    g.selectAll("text.v").data(byYear).join("text").attr("class", "v")
      .attr("x", (d) => x(d.year) + x.bandwidth() / 2).attr("y", (d) => yL(d.voted) - 4).attr("text-anchor", "middle")
      .attr("font-size", 10).attr("fill", "#4b5568").text((d) => fmt(d.voted));
  }

  function drawCompareChart(sel, ages) {
    const svg = d3.select(sel);
    svg.selectAll("*").remove();
    const W = 1000, H = 290, m = { t: 18, r: 20, b: 36, l: 56 };
    const metrics = [
      { key: "passed", label: "가결 법률안" },
      { key: "voted", label: "표결 법안" },
      { key: "analyzed", label: "키워드 분석" },
    ];
    const g = svg.append("g");
    const x0 = d3.scaleBand().domain(metrics.map((mm) => mm.label)).range([m.l, W - m.r]).padding(0.25);
    const x1 = d3.scaleBand().domain(ages.map((a) => a.age)).range([0, x0.bandwidth()]).padding(0.08);
    const y = d3.scaleLinear().domain([0, d3.max(ages, (a) => a.passed) * 1.15]).range([H - m.b, m.t]);
    y.ticks(5).forEach((t) => {
      g.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(t)).attr("y2", y(t)).attr("stroke", "#eef1f6");
      g.append("text").attr("x", m.l - 8).attr("y", y(t) + 4).attr("text-anchor", "end").attr("font-size", 10.5).attr("fill", "#7c8598").text(fmt(t));
    });
    metrics.forEach((mm) => {
      const gx = g.append("g").attr("transform", `translate(${x0(mm.label)},0)`);
      ages.forEach((a) => {
        gx.append("rect").attr("x", x1(a.age)).attr("y", y(a[mm.key])).attr("width", x1.bandwidth())
          .attr("height", H - m.b - y(a[mm.key])).attr("rx", 3).attr("fill", AGE_COLOR[a.age])
          .append("title").text(`${AGE_NAME[a.age]} ${mm.label}: ${fmt(a[mm.key])}건`);
        gx.append("text").attr("x", x1(a.age) + x1.bandwidth() / 2).attr("y", y(a[mm.key]) - 4).attr("text-anchor", "middle")
          .attr("font-size", 10).attr("fill", "#334").text(fmt(a[mm.key]));
      });
      g.append("text").attr("x", x0(mm.label) + x0.bandwidth() / 2).attr("y", H - 12).attr("text-anchor", "middle")
        .attr("font-size", 12).attr("font-weight", 700).attr("fill", "#334").text(mm.label);
    });
  }

  // ------------------------------------------------------------ tabs
  function switchTab(tab) {
    state.tab = tab;
    $$("#main-tabs .tab").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
    ["summary", "compare", "top", "fields"].forEach((t) => {
      $("#panel-" + t).classList.toggle("on", t === tab);
    });
  }
  function switchSub(sub) {
    state.sub = sub;
    $$("#sub-tabs .sub").forEach((b) => b.classList.toggle("on", b.dataset.sub === sub));
    ["overview", "vote", "field", "party", "year", "top"].forEach((s) => {
      $("#sub-" + s).style.display = s === sub ? "" : "none";
    });
  }

  function render() {
    renderOverview();
    renderVote();
    renderField();
    renderParty();
    renderYear();
    renderTopSub();
    renderCompare();
    renderTopFull();
    renderFieldsFull();
  }

  function init() {
    $$("#main-tabs .tab").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
    $$("#sub-tabs .sub").forEach((b) => b.addEventListener("click", () => switchSub(b.dataset.sub)));
    $$("#age-seg button").forEach((b) => b.addEventListener("click", () => {
      state.age = b.dataset.age;
      $$("#age-seg button").forEach((x) => x.classList.toggle("on", x === b));
      load();
    }));
    load();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
