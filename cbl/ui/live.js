/* CB League: the figures you can play with (Standings' season replay, Fun Facts). Runs once in the page (page.py puts it
   there). A figure is written as <div data-cbw="kind" data-cbd="{its numbers}">…</div> (cbl/ui/live.py): what's inside is a
   plain version of it, which shows until this takes over (and if it never does). Colours are the theme's, handed over as
   CSS variables on the figure. What was picked on a figure (which series, who to compare) is kept while the page is open, so
   changing the stat or the mode doesn't lose it. */
(function () {
  if (window.__cbLive) return;
  window.__cbLive = true;
  var D = document, KEEP = {}, calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var MINUS = "\u2212", DASH = "\u2014", EN = "\u2060\u2013\u2060";
  var sg = function (n) { return function (v) { var t = Math.abs(v).toFixed(n); return (+t === 0 ? "" : v > 0 ? "+" : MINUS) + t; }; };          // (what rounds to nothing has no sign)
  var FMT = {
    sg1: sg(1), sg2: sg(2), f2: function (v) { return v.toFixed(2); }, f1: function (v) { return v.toFixed(1); }, n0: function (v) { return Math.round(v).toLocaleString("en-US"); },
    si: function (v) { return (v > 0 ? "+" : v < 0 ? MINUS : "") + Math.abs(Math.round(v)).toLocaleString("en-US"); }, pc: function (v) { return Math.round(v * 100) + "%"; },
    i: function (v) { return String(Math.round(v)); }, ms: function (v) { v = Math.round(v); return Math.floor(v / 60) + ":" + String(v % 60).padStart(2, "0"); }
  };
  var fmt = function (k, v) { return v === null || v === undefined ? DASH : FMT[k](v); };
  var join = function (a) { return a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " & " + a[a.length - 1]; };
  function el(tag, cls, text) { var e = D.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; if (tag === "button") e.type = "button"; return e; }
  function svg(tag, at) { var e = D.createElementNS("http://www.w3.org/2000/svg", tag); for (var k in at || {}) e.setAttribute(k, at[k]); return e; }
  function set(e, s) { for (var k in s) { if (k.slice(0, 2) === "--") e.style.setProperty(k, s[k]); else e.style[k] = s[k]; } }

  /* ---------- Standings: the season, series by series ---------- */
  function race(root, d, key) {
    var S = KEEP[key] || (KEEP[key] = { k: null, sel: null });
    var P = d.players, T = d.steps, N = T.length, last = N - 1, stat = d.stat, low = !!d.stats[stat].low, n = P.length, timer = null;
    if (S.sel === null) S.sel = d.sel;
    if (S.season !== d.season) { S.season = d.season; S.k = null; }
    var get = function (i, p, s) { var r = d.snaps[i][p]; return r && r[s] !== undefined ? r[s] : null; };
    // everyone's place after each series: those yet to play go last
    var ranks = d.snaps.map(function (_, i) {
      var o = P.slice().sort(function (a, b) {
        var x = get(i, a, stat), y = get(i, b, stat);
        if (x === null && y === null) return a < b ? -1 : 1;
        if (x === null) return 1;
        if (y === null) return -1;
        return (low ? x - y : y - x) || (a < b ? -1 : 1);
      }), at = {}, pl = {}, tie = {};
      // at: the row they're drawn on. pl: their place, which players with the same number share
      o.forEach(function (p, j) { var v = get(i, p, stat), q = o[j - 1], same = j > 0 && v !== null && get(i, q, stat) === v; at[p] = j; pl[p] = same ? pl[q] : j; if (same) tie[p] = tie[q] = true; });
      return { o: o, at: at, pl: pl, tie: tie, top: o.filter(function (p) { return pl[p] === 0 && get(i, p, stat) !== null; }) };
    });
    var X = function (i) { return N < 2 ? 100 : 100 * i / last; };
    set(root, { "--n": n });

    var bar = el("div", "lv-bar"), play = el("button", "lv-btn"), when = el("div", "lv-when"), w1 = el("b"), w2 = el("span");
    var ic = svg("svg", { viewBox: "0 0 12 12", width: 12, height: 12, "aria-hidden": "true" }), icp = svg("path", { fill: "currentColor" }), pt = el("span");
    ic.appendChild(icp); play.appendChild(ic); play.appendChild(pt); when.appendChild(w1); when.appendChild(w2); bar.appendChild(play); bar.appendChild(when);
    if (N > 1) root.appendChild(bar);

    var box = el("div", "lv-race"), chart = el("div", "lv-chart"), plot = el("div", "lv-plot"), rows = el("div", "lv-rows"), scrub = el("div", "lv-scrub");
    var g = svg("svg", { viewBox: "0 0 100 " + n, preserveAspectRatio: "none", role: "img", "aria-label": "Each player's place after every series" });
    var ticks = T.map(function (s, i) { var t = el("i", "tick"); t.style.left = X(i) + "%"; plot.appendChild(t); return t; });
    plot.appendChild(g); chart.appendChild(plot);
    var ends = el("div", "lv-ends"); chart.appendChild(ends);
    var L = {}, R = {};
    P.forEach(function (p) {
      var a = svg("path", { fill: "none", "stroke-dasharray": "2 5", "vector-effect": "non-scaling-stroke", "stroke-width": 1 }), b = svg("path", { fill: "none", "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke" });
      g.appendChild(a); g.appendChild(b);
      var dot = el("i", "dot"), end = el("span", "", p); plot.appendChild(dot); ends.appendChild(end);
      L[p] = { lead: a, line: b, dot: dot, end: end };
      var r = el("button", "lv-row"), nm = el("span", "nm"), sub = el("small"), br = el("span", "br"), z = el("i", "z"), fill = el("i", "f");
      var q = { row: r, rk: el("span", "rk"), mv: el("span", "mv"), vl: el("span", "vl"), sub: sub, z: z, fill: fill };
      nm.appendChild(el("b", "", p)); nm.appendChild(sub); br.appendChild(z); br.appendChild(fill);
      [q.rk, nm, q.mv, br, q.vl].forEach(function (e) { r.appendChild(e); });
      r.onclick = function () { S.sel = S.sel.indexOf(p) >= 0 ? S.sel.filter(function (x) { return x !== p; }) : S.sel.concat(p).slice(-2); draw(); };
      rows.appendChild(r); R[p] = q;
    });
    var inp = el("input"), nums = el("div", "nums"), nb = [];
    inp.type = "range"; inp.min = 0; inp.max = last; inp.step = 1; inp.setAttribute("aria-label", "Series");
    T.forEach(function (s, i) { var b = el("button", "", s.n); b.style.left = X(i) + "%"; b.setAttribute("aria-label", s.full); b.onclick = function () { go(i); }; nums.appendChild(b); nb.push(b); });
    if (N > 14) nums.className = "nums many";
    inp.oninput = function () { go(+inp.value); };
    scrub.appendChild(inp); scrub.appendChild(nums);
    box.appendChild(chart); if (N > 1) { box.appendChild(scrub); } else { box.classList.add("one"); }
    box.appendChild(rows); root.appendChild(box);
    var leads = el("div", "lv-leads"); if (N > 1) root.appendChild(leads);
    var cmp = el("section", "lv-cmps"); root.appendChild(cmp);

    function stop() { clearInterval(timer); timer = null; }
    function go(i) { stop(); S.k = i; draw(); }
    play.onclick = function () {
      if (timer) { stop(); draw(); return; }
      var k = S.k === null ? last : S.k;
      S.k = k >= last ? 0 : k + 1;
      timer = setInterval(function () {
        if (!root.isConnected) { stop(); return; }
        if (S.k >= last - 1) { S.k = null; stop(); } else S.k++;
        draw();
      }, 950);
      draw();
    };

    function draw() {
      var k = S.k === null ? last : Math.min(S.k, last), rk = ranks[k], sel = S.sel.filter(function (p) { return P.indexOf(p) >= 0; }), s = T[k];
      var vals = P.map(function (p) { return get(k, p, stat); }).filter(function (v) { return v !== null; });
      var hi = Math.max.apply(null, vals.concat(0)), lo = Math.min.apply(null, vals.concat(0)), span = hi - lo || 1, zero = -lo / span * 100, best = vals.length ? Math.min.apply(null, vals) : 0;
      w1.textContent = s.full + " \u00B7 " + s.d;
      w2.textContent = s.win ? join(s.win === "A" ? s.A : s.B) + " " + Math.max(s.a, s.b) + EN + Math.min(s.a, s.b) + " Over " + join(s.win === "A" ? s.B : s.A) : join(s.A) + " " + s.a + EN + s.b + " " + join(s.B) + ", Drawn";
      pt.textContent = timer ? "Pause" : k >= last ? "Replay the Season" : "Play From Here";
      icp.setAttribute("d", timer ? "M1 0h3.4v12H1zM7.6 0H11v12H7.6z" : "M1.5 0l10 6-10 6z");
      inp.value = k; inp.setAttribute("aria-valuetext", s.full);
      ticks.forEach(function (t, i) { t.style.opacity = i === k ? 1 : .28; });
      nb.forEach(function (b, i) { b.className = i === k ? "on" : ""; });
      P.forEach(function (p) {
        var v = get(k, p, stat), i = rk.at[p], pos = rk.pl[p], pr = k > 0 && get(k - 1, p, stat) !== null ? ranks[k - 1].pl[p] : null, mv = v === null || pr === null ? 0 : pr - pos, m = get(k, p, "n") || 0, w = get(k, p, "w") || 0;
        var on = sel.indexOf(p) >= 0, neg = v !== null && v < 0 && !low, q = R[p], wide = v === null ? 0 : low ? best / Math.max(v, 1e-4) * 100 : Math.max(Math.abs(v) / span * 100, .8);
        q.row.style.transform = "translateY(" + i * 100 + "%)"; q.row.className = "lv-row" + (on ? " on" : "") + (pos === 0 && v !== null ? " first" : ""); q.row.setAttribute("aria-pressed", on);
        q.row.style.setProperty("--e", p === sel[0] ? "var(--blue)" : "var(--ink)");
        q.rk.textContent = v === null ? EN : (rk.tie[p] ? "T" : "") + (pos + 1); q.rk.classList.toggle("tie", v !== null && !!rk.tie[p]); q.vl.textContent = fmt(d.stats[stat].f, v);
        q.sub.textContent = m ? (m < d.least ? "Small Sample" : "Maps " + w + EN + (m - w)) : "Yet to Play";
        q.mv.textContent = mv > 0 ? "\u25B2 " + mv : mv < 0 ? "\u25BC " + -mv : ""; q.mv.className = "mv" + (mv > 0 ? " up" : "");
        q.z.style.left = zero + "%"; q.z.style.opacity = lo < 0 ? 1 : 0;
        set(q.fill, { left: (low || v === null ? 0 : neg ? (v - lo) / span * 100 : zero) + "%", width: wide + "%", background: pos === 0 ? "var(--blue)" : neg ? "var(--rule2)" : "var(--steel)" });
        // the line: from the first series they played to this one
        var path = "", x0 = 0, y0 = 0;
        for (var j = 0; j <= k; j++) {
          if (get(j, p, stat) === null) continue;
          var x = X(j), y = ranks[j].at[p] + .5, c = (x0 + x) / 2;
          path += path ? " C" + c + " " + y0 + " " + c + " " + y + " " + x + " " + y : "M" + x + " " + y;
          x0 = x; y0 = y;
        }
        var ln = L[p], col = on ? (p === sel[0] ? "var(--blue)" : "var(--ink)") : "var(--steel)";
        ln.line.setAttribute("d", path || "M0 0"); set(ln.line, { stroke: col, strokeWidth: on ? 3.5 : 2, opacity: path ? (on || !sel.length ? 1 : .5) : 0 });
        ln.lead.setAttribute("d", path && k < last ? "M" + x0 + " " + y0 + " H100" : "M0 0"); set(ln.lead, { stroke: col, opacity: path && k < last ? .9 : 0 });
        set(ln.dot, { left: x0 + "%", top: (i + .5) / n * 100 + "%", background: col, opacity: path ? 1 : 0, width: on ? "15px" : "11px", height: on ? "15px" : "11px", zIndex: on ? 2 : 1 });
        set(ln.end, { top: (i + .5) / n * 100 + "%", fontWeight: on ? 600 : 400, color: on ? "var(--ink)" : "var(--muted)" });
        if (on) { g.appendChild(ln.lead); g.appendChild(ln.line); }
      });
      // who has led, and since when
      leads.textContent = "";
      var top = [], many = [];
      ranks.forEach(function (r, i) {
        var now = r.top.slice().sort();
        if (!now.length || now.join() === top.join()) return;
        many.push([i, join(now) + (!top.length ? (now.length > 1 ? " Lead From " : " Leads From ") : now.length > 1 ? " Tie in " : top.indexOf(now[0]) >= 0 ? " Pulls Ahead in " : " Takes Over in ")]); top = now;
      });
      leads.appendChild(el("span", "lv-lab", many.length > 1 ? "Changes at the Top" : "At the Top"));
      many.forEach(function (m) { var b = el("button", m[0] === k ? "lv-pill on" : "lv-pill", m[1] + T[m[0]].full); b.onclick = function () { go(m[0]); }; leads.appendChild(b); });
      compare(k, sel);
    }

    function compare(k, sel) {
      cmp.textContent = "";
      if (sel.length !== 2) { cmp.appendChild(el("div", "lv-note", "Tap Two Players to Put Them Side by Side.")); return; }
      var a = sel[0], b = sel[1], h = el("div", "lv-sec");
      var t = el("div", "cb-h2", a + " vs " + b); t.setAttribute("role", "heading"); h.appendChild(t); h.appendChild(el("span", "", "After " + T[k].full)); cmp.appendChild(h);
      d.cmp.forEach(function (s) {
        var x = get(k, a, s), y = get(k, b, s), q = d.stats[s] || { l: "Maps", f: "i" }, m = Math.max(Math.abs(x || 0), Math.abs(y || 0)) || 1, both = x !== null && y !== null && s !== "n";
        var aw = both && (q.low ? x < y : x > y), bw = both && (q.low ? y < x : y > x), r = el("div", "lv-cmp");
        var side = function (v, win, cls) { var e = el("span", "cv" + cls + (win ? " win" : ""), fmt(q.f, v)); return e; };
        var bar = function (v, win, cls) { var o = el("span", cls), i = el("i"); set(i, { width: Math.max(0, v || 0) / m * 100 + "%", background: win ? "var(--blue)" : "var(--steel)" }); o.appendChild(i); return o; };
        [side(x, aw, ""), bar(x, aw, "b1"), el("span", "cl", q.l), bar(y, bw, "b2"), side(y, bw, " r")].forEach(function (e) { r.appendChild(e); });
        cmp.appendChild(r);
      });
      var together = 0, met = 0, wa = 0, wb = 0;
      T.slice(0, k + 1).forEach(function (z) {
        var ia = z.A.indexOf(a) >= 0 ? "A" : z.B.indexOf(a) >= 0 ? "B" : 0, ib = z.A.indexOf(b) >= 0 ? "A" : z.B.indexOf(b) >= 0 ? "B" : 0;
        if (!ia || !ib) return;
        if (ia === ib) together++; else { met++; if (z.win === ia) wa++; else if (z.win === ib) wb++; }
      });
      cmp.appendChild(el("div", "lv-note", (met ? "Met on Opposite Sides in " + met + " Series: " + (wa === wb ? "Tied " + wa + EN + wb : (wa > wb ? a : b) + " Leads " + Math.max(wa, wb) + EN + Math.min(wa, wb)) + (met - wa - wb ? ", " + (met - wa - wb) + " Drawn" : "") + ". " : "")
        + (together ? "On the Same Team in " + together + "." : "Never on the Same Team.")));
    }
    if (calm) root.classList.add("calm");
    draw();
  }

  /* ---------- Records: the fun facts, one at a time ---------- */
  function deck(root) {
    clearTimeout(root.__t);
    var list = [].slice.call(root.querySelectorAll(".fd-card")), tabs = [].slice.call(root.querySelectorAll(".fd-t")), at = 0, timer = null, hold = false;
    var bar = root.querySelector(".fd-run i"), go = root.querySelector(".fd-go"), T = 7000;
    if (list.length < 2) return;
    function show(i, by) {
      at = (i + list.length) % list.length;
      list.forEach(function (c, j) { c.classList.toggle("on", j === at); });
      tabs.forEach(function (t, j) { t.classList.toggle("on", j === at); });
      list[at].querySelectorAll("[data-n]").forEach(count);
      run();
    }
    function run() {
      clearTimeout(timer);
      if (!bar) return;
      bar.style.transition = "none"; bar.style.width = "0"; void bar.offsetWidth;
      if (hold || calm) return;
      bar.style.transition = "width " + T + "ms linear"; bar.style.width = "100%";
      timer = root.__t = setTimeout(function () { if (!root.isConnected) return; if (onScreen(root)) show(at + 1, true); else run(); }, T);
    }
    function pause(v) { hold = v; if (go) { go.textContent = v ? "Play" : "Pause"; } run(); }
    tabs.forEach(function (t, i) { t.onclick = function () { hold = true; if (go) go.textContent = "Play"; show(i, true); }; });
    var pv = root.querySelector(".fd-prev"), nx = root.querySelector(".fd-next"), rnd = root.querySelector(".fd-any");
    if (pv) pv.onclick = function () { show(at - 1, true); };
    if (nx) nx.onclick = function () { show(at + 1, true); };
    if (rnd) rnd.onclick = function () { var j = at; while (j === at) j = Math.floor(Math.random() * list.length); show(j, true); };
    if (go) go.onclick = function () { pause(!hold); };
    var x0 = null;                       // a swipe turns it too
    root.addEventListener("touchstart", function (e) { x0 = e.touches[0].clientX; }, { passive: true });
    root.addEventListener("touchend", function (e) { if (x0 === null) return; var dx = e.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(dx) > 48 && !e.target.closest(".fd-tabs")) show(at + (dx < 0 ? 1 : -1), true); });
    if (calm && go) go.style.display = "none";
    root.classList.add("live"); show(0, false);
  }
  /* ---------- Records: who is it? ---------- */
  function guess(root, d, key) {
    var n = d.facts.length, S = KEEP[key];
    if (!S || S.n !== n) {
      S = KEEP[key] = { n: n, at: 0, right: 0, asked: 0, order: [], picks: [] };
      for (var i = 0; i < n; i++) S.order.push(i);
      for (i = n - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), t = S.order[i]; S.order[i] = S.order[j]; S.order[j] = t; }
    }
    var box = el("div", "gs"), q = el("div", "gs-q"), t1 = el("div", "gs-t"), b1 = el("div", "gs-b"), l1 = el("div", "gs-l"), a = el("div", "gs-a"), f = el("div", "gs-f"), said = el("span"), next = el("button", "lv-btn", "Next One");
    [t1, b1, l1].forEach(function (e) { q.appendChild(e); }); f.appendChild(said); f.appendChild(next); [q, a, f].forEach(function (e) { box.appendChild(e); }); root.appendChild(box);
    function hide(e, text, who) {          // the name, blacked out
      e.textContent = "";
      text.split(new RegExp("\\b(" + who.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")\\b")).forEach(function (s, i) { if (i % 2) e.appendChild(el("mark", S.done ? "shown" : "", S.done ? who : "\u2003\u2003\u2003")); else if (s) e.appendChild(D.createTextNode(s)); });
    }
    function draw() {
      var x = d.facts[S.order[S.at]];
      S.done = S.picks.indexOf(x.a) >= 0 || S.picks.length >= 2;
      hide(t1, x.t, x.a); hide(b1, x.b, x.a); hide(l1, x.l, x.a);
      a.textContent = "";
      d.players.forEach(function (p) {
        var b = el("button", S.done && p === x.a ? "yes" : S.picks.indexOf(p) >= 0 ? "no" : "", p);
        b.disabled = S.done || S.picks.indexOf(p) >= 0;
        b.onclick = function () { S.picks.push(p); if (p === x.a) { S.asked++; if (S.picks.length === 1) S.right++; } else if (S.picks.length >= 2) S.asked++; draw(); };
        a.appendChild(b);
      });
      said.textContent = "";
      var hit = S.picks.indexOf(x.a) >= 0;
      said.appendChild(el("b", "", !S.picks.length ? "Two Guesses." : S.done ? (hit ? (S.picks.length === 1 ? "First Try." : "Got It.") : "It Was " + x.a + ".") : "Not " + S.picks[0] + ". One More."));
      if (S.asked) said.appendChild(D.createTextNode("  " + S.right + " of " + S.asked + " on the First Try"));
      next.textContent = S.done ? "Next One" : "Skip";
    }
    next.onclick = function () { S.at = (S.at + 1) % n; S.picks = []; draw(); };
    draw();
  }

  function onScreen(e) { var r = e.getBoundingClientRect(); return r.bottom > 60 && r.top < innerHeight - 60 && !D.hidden; }
  // a number runs up to itself, keeping whatever is written around it
  function count(e) {
    var full = e.getAttribute("data-n"), m = full.match(/^([^\d]*)([\d,]*\.?\d+)(.*)$/);
    if (calm || !m || /^\s*[-\u2013\d:]/.test(m[3].replace(/^%/, "x"))) { e.textContent = full; return; }
    var to = parseFloat(m[2].replace(/,/g, "")), dp = (m[2].split(".")[1] || "").length, t0 = performance.now(), me = e.__n = (e.__n || 0) + 1;
    (function f(t) {
      if (e.__n !== me) return;
      var k = Math.min(1, (t - t0) / 900); k = 1 - Math.pow(1 - k, 3);
      e.textContent = k >= 1 ? full : m[1] + (to * k).toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp }) + m[3];
      if (k < 1) requestAnimationFrame(f);
    })(t0);
  }

  var KIND = { race: race, guess: guess };
  // the page keeps a figure's own elements and only changes what differs, so nothing it wrote is taken out: the live version
  // goes in beside the plain one, which steps aside, and starts over when its numbers change
  // one figure at a time (film_kit.py's deck): the arrows, and the list folding back up after a pick
  D.addEventListener("click", function (e) {
    var t = e.target && e.target.closest ? e.target : null, k = t && t.closest(".cb-deck");
    if (!k) return;
    var b = t.closest("[data-cbstep]"), R = Array.prototype.slice.call(k.querySelectorAll("input[data-i]")), fold = k.querySelector("details");
    if (b && R.length) {
      var at = R.findIndex(function (r) { return r.checked; });
      R[((at < 0 ? 0 : at) + Number(b.getAttribute("data-cbstep")) + R.length) % R.length].checked = true;
      if (fold) fold.open = false;
    } else if (e.detail > 0 && t.closest(".cb-deck-l label")) {
      setTimeout(function () {
        if (fold) fold.open = false;
        if (k.getBoundingClientRect().top < 0) k.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
      }, 140);
    }
  });
  function scan() {
    D.querySelectorAll(".cb-deck, .gf").forEach(function (k) {          // a different list (a filter): from its first again
      var now = k.getAttribute("data-cbd");
      if (k.__cbSig !== undefined && k.__cbSig !== now) k.querySelectorAll("input[data-i], .gf input").forEach(function (r) { r.checked = false; });
      k.__cbSig = now;
    });
    D.querySelectorAll("[data-cbw]").forEach(function (r) {
      var kind = r.getAttribute("data-cbw"), now = kind + r.getAttribute("data-cbk") + r.getAttribute("data-cbd");
      if (r.__cbNow === now) return;
      r.__cbNow = now;
      try {
        if (kind === "deck") deck(r.querySelector(".fd"));
        else {
          var old = r.querySelector(":scope > .lv-live"); if (old) old.remove();
          var box = el("div", "lv-live"); r.appendChild(box);
          KIND[kind](box, JSON.parse(r.getAttribute("data-cbd")), r.getAttribute("data-cbk"));
        }
        r.setAttribute("data-cbup", "1");
      } catch (err) { console.error("figure", err); r.removeAttribute("data-cbup"); }
    });
  }
  scan();
  // a link to one series (?series=…): the Series Log opens at that series, not at the top of the list
  (function () {
    var id = /Series_Log/.test(location.pathname) && new URLSearchParams(location.search).get("series");
    if (!id || !/^[\w-]+$/.test(id)) return;
    var n = 0, still = 0, last = null, moved = false, stop = function () { moved = true; };
    ["wheel", "touchmove", "keydown"].forEach(function (e) { addEventListener(e, stop, { once: true, passive: true }); });
    var t = setInterval(function () {
      var box = D.querySelector(".st-key-slc_" + id), main = D.querySelector("[data-testid=stMain]");
      if (moved || ++n > 80) return clearInterval(t);          // (they've started looking around, or it never came)
      if (!box || !main || !box.querySelector("[class*=st-key-slr_]")) return;
      var y = Math.round(box.getBoundingClientRect().top + main.scrollTop);
      still = y === last ? still + 1 : 0; last = y;
      var bar = innerWidth <= 760 && D.querySelector("[data-testid=stHeader]");          // (on a phone the top bar covers the page)
      if (still === 3) { main.scrollTo({ top: Math.max(0, y - 14 - (bar ? bar.getBoundingClientRect().height - 10 : 0)), behavior: calm ? "auto" : "smooth" }); clearInterval(t); }
    }, 150);
  })();
  new MutationObserver(function (ms) { for (var i = 0; i < ms.length; i++) if (ms[i].addedNodes.length || ms[i].type === "attributes") { scan(); return; } }).observe(D.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-cbd"] });
})();
