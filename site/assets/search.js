/* Serendip search — client-side, diacritic-insensitive, shelfmark-tolerant.
   Loads data/search.json (+ authors/places for labels) and renders a faceted
   result list. Deep-linkable via ?q=&author=&century=&place=&class=&composite=. */
(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  // fold diacritics + punctuation for tolerant matching
  const fold = (s) => (s || "").normalize("NFKD").replace(/[̀-ͯ]/g, "")
      .toLowerCase();
  const foldSM = (s) => fold(s).replace(/[^a-z0-9]+/g, " ").replace(/\s+/g, " ").trim();

  const state = { q: "", author: new Set(), work: new Set(), century: new Set(),
                  place: new Set(), cls: new Set(), composite: false };
  let DOCS = [], AUTHORS = {}, PLACES = [], NOTICE_IDX = {};
  let WORKS = [], WORK_BY_ID = {}, WORK_AUTHOR = {};

  function readURL() {
    const p = new URLSearchParams(location.search);
    state.q = p.get("q") || "";
    (p.get("author") || "").split(",").filter(Boolean).forEach(x => state.author.add(x));
    (p.get("work") || "").split(",").filter(Boolean).forEach(x => state.work.add(x));
    (p.get("century") || "").split(",").filter(Boolean).forEach(x => state.century.add(x));
    (p.get("place") || "").split(",").filter(Boolean).forEach(x => state.place.add(x));
    (p.get("class") || "").split(",").filter(Boolean).forEach(x => state.cls.add(x));
    state.composite = p.get("composite") === "1";
  }
  function writeURL() {
    const p = new URLSearchParams();
    if (state.q) p.set("q", state.q);
    if (state.author.size) p.set("author", [...state.author].join(","));
    if (state.work.size) p.set("work", [...state.work].join(","));
    if (state.century.size) p.set("century", [...state.century].join(","));
    if (state.place.size) p.set("place", [...state.place].join(","));
    if (state.cls.size) p.set("class", [...state.cls].join(","));
    if (state.composite) p.set("composite", "1");
    history.replaceState(null, "", location.pathname + (p.toString() ? "?" + p : ""));
  }

  function matches(d) {
    if (state.composite && !d.co) return false;
    if (state.author.size && !d.au.some(a => state.author.has(a))) return false;
    if (state.work.size && !(d.wk || []).some(w => state.work.has(w))) return false;
    if (state.century.size && !(d.cs || []).some(c => state.century.has(String(c)))) return false;
    if (state.place.size && !state.place.has(d.ct)) return false;
    if (state.cls.size && !(d.cl || []).some(c => state.cls.has(c))) return false;
    if (state.q) {
      const qs = foldSM(state.q);
      const hay = foldSM(d.sm + " " + d.li + " " + d.au.join(" ") + " " + (d.ak||"") + " " + (d.or||"") + " " + d.rf.join(" "));
      if (!qs.split(" ").every(t => hay.includes(t))) return false;
    }
    return true;
  }

  function render() {
    const res = DOCS.filter(matches);
    $("#hits").textContent = res.length.toLocaleString();
    // result list
    const box = $("#results");
    if (!res.length) { box.innerHTML = '<p class="muted" style="padding:1rem 0">No manuscripts match these filters.</p>'; }
    else {
      const frag = res.slice(0, 400).map(d => {
        const au = d.au.map(a => `<span class="chip">${AUTHORS[a] ? AUTHORS[a] : a}</span>`).join("");
        return `<li><a class="rec" href="manuscript/${d.id}.html">
          <span class="sm">${esc(d.ct)}, ${esc(d.li)}, ${esc(d.sm.split(", ").slice(2).join(", ") || d.sm)}</span>
          <span class="right">${esc(d.dt)}${d.co ? (d.ck === 'factice' ? ' · <b>factice</b>' : ' · <b>composite</b>') : ''}</span>
          <span class="meta"><span class="chips">${au}</span>${d.or ? '· ' + esc(d.or) : ''}</span>
        </a></li>`; }).join("");
      box.innerHTML = `<ul class="reclist">${frag}</ul>` +
        (res.length > 400 ? `<p class="muted small">Showing first 400 of ${res.length}. Refine with facets.</p>` : "");
    }
    renderFacets(res);
    writeURL();
  }

  function renderFacets(res) {
    // counts computed over current result set
    const cAuthor = {}, cCent = {}, cPlace = {}, cWork = {};
    res.forEach(d => {
      d.au.forEach(a => cAuthor[a] = (cAuthor[a] || 0) + 1);
      (d.wk || []).forEach(w => cWork[w] = (cWork[w] || 0) + 1);
      (d.cs || []).forEach(c => cCent[c] = (cCent[c] || 0) + 1);
      cPlace[d.ct] = (cPlace[d.ct] || 0) + 1;
    });
    // authors
    $("#f-author").innerHTML = Object.keys(AUTHORS).sort((a,b)=>ORD[a]-ORD[b]).map(a =>
      facetRow("author", a, AUTHORS[a], cAuthor[a] || 0)).join("");
    // works — only for selected authors (keeps the list short), plus any selected
    renderWorkFacet(cWork);
    // centuries 8..14
    $("#f-century").innerHTML = [8,9,10,11,12,13,14].map(c =>
      facetRow("century", String(c), c + "th c.", cCent[c] || 0)).join("");
    // places top 25 by global count, plus any selected
    const topPlaces = PLACES.slice(0, 25).map(p => p.city);
    state.place.forEach(p => { if (!topPlaces.includes(p)) topPlaces.push(p); });
    $("#f-place").innerHTML = topPlaces.map(p =>
      facetRow("place", p, p, cPlace[p] || 0)).join("");
  }

  function renderWorkFacet(cWork) {
    const box = $("#f-work"); if (!box) return;
    // works whose author is selected, plus any work already selected
    let ids = WORKS.filter(w => state.author.has(w.au)).map(w => w.id);
    state.work.forEach(id => { if (!ids.includes(id)) ids.push(id); });
    if (!ids.length) {
      box.innerHTML = '<p class="muted small">Select an author to filter by work.</p>';
      return;
    }
    // order: by author, then count desc
    ids.sort((a, b) => (WORK_ORD[a] - WORK_ORD[b]) || ((cWork[b]||0) - (cWork[a]||0)));
    box.innerHTML = ids.map(id =>
      facetRow("work", id, (WORK_BY_ID[id] || {}).t || id, cWork[id] || 0)).join("");
  }

  const ROM = {8:"VIII",9:"IX",10:"X",11:"XI",12:"XII",13:"XIII",14:"XIV"};
  const ORD = {}, WORK_ORD = {};
  function facetRow(kind, val, label, cnt) {
    const set = state[kind]; const on = set.has(val);
    return `<label><input type="checkbox" data-kind="${kind}" value="${esc(val)}" ${on?"checked":""}>
      <span>${esc(label)}</span><span class="cnt">${cnt}</span></label>`;
  }
  const esc = (s) => (s||"").replace(/[&<>"]/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m]));

  function wire() {
    const inp = $("#q"); inp.value = state.q;
    inp.addEventListener("input", () => { state.q = inp.value; render(); });
    $("#facets").addEventListener("change", e => {
      const el = e.target; if (el.type !== "checkbox") return;
      if (el.dataset.kind === "composite") { state.composite = el.checked; }
      else { const set = state[el.dataset.kind]; el.checked ? set.add(el.value) : set.delete(el.value); }
      render();
    });
    $("#clear").addEventListener("click", () => {
      state.q = ""; inp.value=""; ["author","work","century","place","cls"].forEach(k=>state[k].clear());
      state.composite = false; $("#composite").checked = false; render();
    });
    $("#composite").checked = state.composite;
  }

  Promise.all([
    fetch("data/search.json").then(r => r.json()),
    fetch("data/authors.json").then(r => r.json()),
    fetch("data/places.json").then(r => r.json()),
    fetch("data/works.json").then(r => r.json()),
  ]).then(([docs, authors, places, works]) => {
    DOCS = docs; PLACES = places;
    authors.forEach(a => { AUTHORS[a.abbr] = a.common || a.name.replace(/^[A-Z]\. /, ""); ORD[a.abbr] = a.roman; });
    WORKS = works.map(w => ({ id: w.id, au: w.author_abbr, t: w.title }));
    WORKS.forEach((w, i) => { WORK_BY_ID[w.id] = w; WORK_AUTHOR[w.id] = w.au; WORK_ORD[w.id] = i; });
    readURL(); wire(); render();
  }).catch(err => { $("#results").innerHTML = '<p class="spin">Could not load the catalogue data. If you are viewing this as a local file, serve the folder over http (see the README).</p>'; console.error(err); });
})();
