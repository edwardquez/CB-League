/* CB League: the Home page's live figures. Added to the page once, by the Home page (page.py).
   A figure is an empty frame, <div class="cbh-f" data-cbh="routes">, there from the first moment so nothing moves when it fills. Its numbers come at the
   end of the page in <i class="cbh-d" data-of="…" data-v="{…}"> (cbl/home.py). One clock draws whatever is on the screen and stops when nothing is.
   With "reduce motion" on, each figure is drawn once and stands still. */
(function () {
  if (window.__cbHome) return;
  window.__cbHome = true;
  var D = document, DATA = {}, SEEN = {}, figs = [], T0 = {}, frame = 0, C = {}, css = "", FACE = '"Hanken Grotesk", system-ui, sans-serif';
  var calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  function ease(x) { x = x < 0 ? 0 : x > 1 ? 1 : x; return x * x * (3 - 2 * x); }
  function say(g, s, x, y, w, z, a, c) { g.font = w + " " + z + "px " + FACE; g.textAlign = a || "left"; g.textBaseline = "middle"; g.fillStyle = c || C.ink; g.fillText(s, x, y); return g.measureText(s).width; }
  function dot(g, x, y, r, c) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = c; g.fill(); }
  function put(f, q, s) { var e = f.el.closest(".cbh") && f.el.closest(".cbh").querySelector(q); if (e && e.firstChild && e.firstChild.nodeValue !== s) e.firstChild.nodeValue = s; return e; }
  function sheet(w, h) { var c = D.createElement("canvas"); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h)); return c; }

  /* ---------- the top: every route on a map, drawn as light, with one of its games running through it ---------- */
  function unpack(r) {                                    // [who, side, first second, base64] -> positions by the second
    var b = atob(r[3]), n = b.length / 3, v = new Array(n);
    for (var i = 0; i < n; i++) { var q = b.charCodeAt(i * 3) << 16 | b.charCodeAt(i * 3 + 1) << 8 | b.charCodeAt(i * 3 + 2); v[i] = q === 0xFFFFFF ? null : [(q >> 12) / 6, (q & 4095) / 6]; }
    for (i = 1; i < n; i++) if (v[i] && v[i - 1] && Math.hypot(v[i][0] - v[i - 1][0], v[i][1] - v[i - 1][1]) > 72) v[i].cut = true;          // (a respawn)
    return { p: r[0], s: r[1], t: r[2], v: v };
  }
  function at(tr, t) {                                    // along the line they really ran, between two seconds
    var u = t - tr.t, i = Math.floor(u), v = tr.v, b = v[i], c = v[i + 1]; if (u < 0 || !b || !c || c.cut) return null;
    var f = u - i, a = v[i - 1] && !b.cut ? v[i - 1] : b, d = v[i + 2] && !v[i + 2].cut ? v[i + 2] : c;
    return [0, 1].map(function (k) { return .5 * (2 * b[k] + (c[k] - a[k]) * f + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * f * f + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * f * f * f); });
  }
  function over(kind) { return kind === "routes" ? [window.innerWidth > 640 ? 28 : 14, 28] : [0, 0]; }          // how far a figure may draw past its frame, sideways and up and down: a route along the very edge has a glow, a dot and a name (a phone has 16px beside it)
  function place(m, w, h) { var b = m.box, s = Math.min(w / (b[2] - b[0]), h / (b[3] - b[1])); return { s: s, x: (w - (b[2] - b[0]) * s) / 2 - b[0] * s, y: (h - (b[3] - b[1]) * s) / 2 - b[1] * s }; }
  function expose(m, w, h, d) {                           // in small steps (work()), so a slow phone doesn't stop while it's drawn
    var o = over("routes"), px = o[0], py = o[1], c = sheet((w + px * 2) * d, (h + py * 2) * d), g = c.getContext("2d"), q = place(m, w, h), many = m.g.length, dark = C.dark, todo = [];
    g.setTransform(d, 0, 0, d, px * d, py * d); g.lineCap = g.lineJoin = "round"; g.lineWidth = .6;
    m.g.forEach(function (x) { x.p.forEach(function (_, j) { todo.push(function () {
      x.run = x.run || []; var tr = x.run[j] = x.run[j] || unpack(x.p[j]);
      g.strokeStyle = tr.s ? C.ink : C.blue; g.globalAlpha = (dark ? .3 : .34) / Math.pow(many, .55);
      var on = false; g.beginPath();
      for (var i = 0; i < tr.v.length - 1; i++) {
        var a = at(tr, tr.t + i); if (!a) { on = false; continue; }
        if (!on) { g.stroke(); g.beginPath(); g.moveTo(a[0] * q.s + q.x, a[1] * q.s + q.y); on = true; }
        for (var k = 1; k <= 5; k++) { a = at(tr, tr.t + i + k / 5 - .0001); if (a) g.lineTo(a[0] * q.s + q.x, a[1] * q.s + q.y); }
        if (i % 14 === 13) { g.stroke(); g.beginPath(); a = at(tr, tr.t + i + .9999); if (a) g.moveTo(a[0] * q.s + q.x, a[1] * q.s + q.y); }          // (short lengths, so a route that crosses itself gets brighter there)
      }
      g.stroke();
    }); }); });
    todo.push(function () {
    // the glow: the same drawing, small and stretched back, twice
    var L = [[2.5, dark ? .5 : .14], [9, dark ? .5 : .1]], small = L.map(function (l) { var s = sheet(c.width / d / l[0], c.height / d / l[0]), z = s.getContext("2d"); z.imageSmoothingQuality = "high"; z.drawImage(c, 0, 0, s.width, s.height); return s; });
    g.setTransform(1, 0, 0, 1, 0, 0); g.imageSmoothingQuality = "high"; g.globalCompositeOperation = dark ? "lighter" : "source-over"; L.forEach(function (l, i) { g.globalAlpha = l[1]; g.drawImage(small[i], 0, 0, c.width, c.height); });
    g.setTransform(d, 0, 0, d, px * d, py * d); g.globalCompositeOperation = "source-over";
    m.g.forEach(function (x) { x.k.forEach(function (k) { var X = k[1] * q.s + q.x, Y = k[2] * q.s + q.y; g.globalAlpha = .1; dot(g, X, Y, 3, C.rust); g.globalAlpha = many > 2 ? .6 : .85; dot(g, X, Y, .9, C.rust); }); });
    });
    return { c: c, q: q, todo: todo };
  }
  function work(z, all) { var t = performance.now(); while (z.todo.length && (all || performance.now() - t < 5)) z.todo.shift()(); return !z.todo.length; }
  function runners(g, m, q, t, al, wide) {
    var x = m.g[0], S = 8, T = 25 + (t * S) % Math.max(30, x.s - 45), names = [];
    x.k.forEach(function (k) { var d = (T - k[0]) / S; if (d < 0 || d > 1.5) return; var X = k[1] * q.s + q.x, Y = k[2] * q.s + q.y; g.globalAlpha = al * (1 - d / 1.5); g.strokeStyle = C.rust; g.lineWidth = 1.4; g.beginPath(); g.arc(X, Y, 3 + d * 15, 0, 7); g.stroke(); dot(g, X, Y, 2.4, C.rust); });
    g.lineCap = "round";
    x.run.forEach(function (tr) {
      var p = at(tr, T); if (!p) return; var c = tr.s ? C.ink : C.blue, X = p[0] * q.s + q.x, Y = p[1] * q.s + q.y, a = X, b = Y; g.strokeStyle = c;
      for (var i = 1; i <= 20; i++) { var z = at(tr, T - i * .42); if (!z) break; z = [z[0] * q.s + q.x, z[1] * q.s + q.y]; g.globalAlpha = al * Math.pow(1 - i / 21, 1.6); g.lineWidth = (wide > 420 ? 3 : 2.6) * (1 - i / 28); g.beginPath(); g.moveTo(a, b); g.lineTo(z[0], z[1]); g.stroke(); a = z[0]; b = z[1]; }
      g.globalAlpha = al * .22; dot(g, X, Y, 9, c); g.globalAlpha = al; dot(g, X, Y, 3.6, c); names.push([tr.p, X, Y, c]);
    });
    g.globalAlpha = al * .95; var used = [];
    names.sort(function (a, b) { return a[1] - b[1]; }).forEach(function (n) {               // (two names in one place: the second goes below, or isn't written)
      g.font = "600 12px " + FACE; var w = g.measureText(n[0]).width, x = n[1] + 10 + w > wide + over("routes")[0] - 2 ? n[1] - 10 - w : n[1] + 10, hit = function (y) { return used.some(function (u) { return Math.abs(u[1] - y) < 13 && x < u[0] + u[2] && x + w > u[0]; }); }, y = hit(n[2] - 8) ? n[2] + 10 : n[2] - 8;
      if (hit(y)) return; used.push([x, y, w]); say(g, n[0], x, y, 600, 12, "left", n[3]);          // (on the other side of the dot at the right edge)
    });
    g.globalAlpha = 1;
  }
  function routes(f, g, w, h, t, d) {
    var R = DATA.routes, TURN = 14, n = R.length, o = over("routes"), i = calm ? 0 : Math.floor(t / TURN) % n, u = calm ? 9 : t % TURN, key = [w, h, d, css, o].join(); if (f.key !== key) { f.key = key; f.art = {}; }
    var part = function (k, all) { return work(f.art[k] || (f.art[k] = expose(R[k], w, h, d)), all); }, art = function (k) { part(k, true); return f.art[k]; };
    if (!f.t0 && !part(i, calm)) return; var a = art(i), show = function (z, al) { g.globalAlpha = al; g.drawImage(z.c, -o[0], -o[1], w + o[0] * 2, h + o[1] * 2); g.globalAlpha = 1; };
    if (!f.t0) f.t0 = t + .001; var born = calm ? 1 : ease((t - f.t0) / 1.4), k = n > 1 ? ease(u / 1.5) : 1, was = (i + n - 1) % n; if (t < TURN) k = 1;
    if (k < 1) show(art(was), 1 - k); show(a, k * born); if (!calm) { if (k < 1) runners(g, R[was], art(was).q, t, 1 - k, w); runners(g, R[i], a.q, t, k * born, w); }
    if (n > 1 && u > TURN - 5) part((i + 1) % n);                                  // (the next one is drawn before it's needed)
    var m = R[u > .7 || t < TURN ? i : was]; put(f, ".cbh-cap", (m.of > m.g.length ? "Routes From " + m.g.length + " Games on " : "Every Route on ") + m.n);
    return true;
  }

  /* ---------- Seasons: a dot for every kill ---------- */
  function dots(f, g, w, h, t) {
    var X = DATA.dots, S = X.ser, N, i, small = w < 560;
    if (!X.d) {                                           // in the order they were played; within a series they're mixed
      var all = X.k.reduce(function (a, k) { return a + k[4]; }, 0); X.per = Math.max(1, Math.ceil(all / 24000)); X.all = all; X.d = []; var lot = [], cur = -1, add = function () { for (var i = lot.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), z = lot[i]; lot[i] = lot[j]; lot[j] = z; } X.d = X.d.concat(lot); lot = []; };
      X.k.forEach(function (k) { if (k[3] !== cur) { add(); cur = k[3]; } for (var n = 0; n < Math.round(k[4] / X.per); n++) lot.push([k[0], k[1], k[2], k[3], Math.random()]); }); add();
    }
    N = X.d.length; var key = w + ":" + h;
    if (f.key !== key) {
      f.key = key; f.last = null;
      f.plan = [X.who, X.modes, X.seasons].map(function (names, a) {
        var n = names.length, tot = names.map(function (_, j) { return X.d.reduce(function (s, d) { return s + (d[a] === j ? 1 : 0); }, 0); }), gap = a === 2 ? (small ? 16 : 48) : a ? (small ? 14 : 34) : Math.max(8, w * .022), base = a === 2 ? h : h - 46, bw = (w - gap * (n - 1)) / n, step = 7, max = Math.max.apply(0, tot);
        while (step > .8 && Math.ceil(max / Math.max(1, Math.floor(bw / step))) * step > base - 2) step -= .05;
        var cols = Math.max(1, Math.floor(bw / step)), used = names.map(function () { return 0; }), at = new Float32Array(N * 2);
        X.d.forEach(function (d, i) { var j = d[a], k = used[j]++; at[i * 2] = j * (bw + gap) + (k % cols) * step; at[i * 2 + 1] = base - step - Math.floor(k / cols) * step; });
        return { at: at, z: step * .66, lab: a === 2 ? [] : names.map(function (s, j) { return [j * (bw + gap), base, s, (tot[j] * X.per).toLocaleString("en-US"), bw]; }) };
      });
    }
    var LOOP = 34, FILL = 8, u = calm ? 9.5 : t % LOOP, stops = [[2, 0], [1, 10], [0, 19], [2, 28]], n = 0; while (n < 3 && u >= stops[n + 1][1]) n++;
    var sort = stops[n][0], to = f.plan[sort], fr = f.plan[stops[Math.max(0, n - 1)][0]], du = u - stops[n][1], z = n ? fr.z + (to.z - fr.z) * ease(du / 1.4) : to.z, landed = Math.min(N, Math.max(0, Math.floor((u - .7) / FILL * N))), out = u - 32;
    var cur = u < FILL + .7 ? X.d[Math.min(N - 1, landed)][3] : u >= 10 && u < 28 ? Math.min(S.length - 1, Math.floor((u - 10) / 18 * S.length)) : -1;
    put(f, ".cbh-n", ((u < FILL + .7 ? Math.min(X.all, landed * X.per) : X.all)).toLocaleString("en-US")); put(f, ".cbh-sort", ["By Player", "By Mode", "By Season"][sort]);
    var lab = put(f, ".cbh-ser", cur < 0 ? S.length + " Series" : S[cur][0] + " Series " + S[cur][1] + " \u00B7 " + S[cur][2].toLocaleString("en-US") + " Kills"); if (lab) lab.classList.toggle("hot", cur >= 0);
    var rest = (n === 0 && u > FILL + 1.2 || n > 0 && du > 2.6) && out <= 0, now = rest ? sort + ":" + cur + ":" + css : null; if (now && f.last === now) return false; f.last = now;          // (nothing has moved since the last frame)
    g.clearRect(0, 0, w, h); var lots = [[], [], [], [], []], P = to.at, F = fr.at;
    for (i = 0; i < N; i++) {
      var d = X.d[i], x, y, a, e;
      if (n === 0) { a = u - i / N * FILL - d[4] * .45; if (a < 0) continue; e = Math.min(1, a / .55); x = P[i * 2]; y = P[i * 2 + 1]; y -= (1 - e * e) * (y + 14); }
      else { e = du > 2.5 ? 1 : ease((du - d[4] * .9) / 1.3); x = F[i * 2] + (P[i * 2] - F[i * 2]) * e; y = F[i * 2 + 1] + (P[i * 2 + 1] - F[i * 2 + 1]) * e; }
      if (out > 0) { a = out - d[4] * .9; if (a > 0) { y += a * a * 420; if (y > h) continue; } }
      lots[d[3] === cur ? 4 : (sort === 2 ? X.seasons.length - 1 - d[2] ? 0 : 1 : sort === 1 ? d[1] % 4 : d[0] % 2 ? 2 : 0)].push(x, y);
    }
    [C.ink, C.blue, C.steel, C.slate, C.rust].forEach(function (c, j) { var l = lots[j]; if (!l.length) return; g.fillStyle = c; g.beginPath(); for (var i = 0; i < l.length; i += 2) g.rect(l[i], l[i + 1], z, z); g.fill(); });
    g.globalAlpha = n ? ease((du - 1) / .6) : 1; to.lab.forEach(function (l) { var fs = l[4] < 52 ? 11 : 14, s = l[2]; g.font = "600 " + fs + "px " + FACE; while (s.length > 3 && g.measureText(s).width > l[4] + 4) s = s.slice(0, -1); say(g, s, l[0], l[1] + 15, 600, fs); say(g, l[3], l[0], l[1] + 33, 400, l[4] < 52 ? 11 : 13, "left", C.muted); }); g.globalAlpha = 1;
    return true;
  }

  /* ---------- Explore ---------- */
  function map(f, x, w, h, pad, d) {                      // the app's own drawing of a map
    var key = [w, h, d, css, x.map].join(); if (f.key === key) return f.pic; f.key = key;
    var b = x.box, s = Math.min((w - pad * 2) / (b[2] - b[0]), (h - pad * 2) / (b[3] - b[1])), ox = (w - (b[2] - b[0]) * s) / 2 - b[0] * s, oy = (h - (b[3] - b[1]) * s) / 2 - b[1] * s, c = sheet(w * d, h * d), g = c.getContext("2d"), M = C.map, P = function (n) { return new Path2D(x.art[n]); }, k = 1;
    g.setTransform(d * s, 0, 0, d * s, d * ox, d * oy); if (x.mat) { g.transform.apply(g, x.mat); k = 1 / Math.hypot(x.mat[0], x.mat[1]); } g.lineJoin = g.lineCap = "round";
    g.fillStyle = M.floor; g.fill(P("floor"), "evenodd"); g.fillStyle = M.inner; g.fill(P("inner"), "evenodd"); g.strokeStyle = M.line; g.lineWidth = .8 * k; g.stroke(P("line")); g.fillStyle = M.solid; g.fill(P("solid"), "evenodd"); g.strokeStyle = M.wall; g.lineWidth = k; g.stroke(P("solid")); g.lineWidth = 1.1 * k; g.stroke(P("wall")); g.strokeStyle = M.edge; g.lineWidth = 2.2 * k; g.stroke(P("floor"));
    return (f.pic = { c: c, s: s, x: ox, y: oy });
  }
  function where(v, T) { var i = -1; while (i + 1 < v.length && v[i + 1][0] <= T) i++; if (i < 0 || i >= v.length - 1) return null; var a = v[i], b = v[i + 1]; if (b[0] - a[0] > 2.6 || Math.hypot(b[1] - a[1], b[2] - a[2]) > 75) return null; var f = (T - a[0]) / (b[0] - a[0]); return [a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]; }
  function film(f, g, w, h, t, d) {
    var x = DATA.film, V = 1.9, q = map(f, x, w, h - 20, 2, d), T = calm && x.kills.length ? x.kills[x.kills.length >> 1][0] + 1 : x.t0 + t * V % (x.span - 2), M = C.map, col = function (p) { return x.team[p] ? M.b : M.a; }, at = function (a, b) { return [a * q.s + q.x, b * q.s + q.y]; };
    g.drawImage(q.c, 0, 0, w, h - 20); g.lineCap = "round";
    x.kills.forEach(function (k) { var e = (T - k[0]) / V, a, v, z = 3; if (e < 0 || e > 1.5) return; a = at(k[3], k[4]); v = at(k[5], k[6]); if (e < .55) { g.globalAlpha = 1 - e / .55; g.strokeStyle = col(k[1]); g.lineWidth = 1.5; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(v[0], v[1]); g.stroke(); } g.globalAlpha = 1 - e / 1.5; g.strokeStyle = C.ink; g.lineWidth = 1.5; g.beginPath(); g.moveTo(v[0] - z, v[1] - z); g.lineTo(v[0] + z, v[1] + z); g.moveTo(v[0] + z, v[1] - z); g.lineTo(v[0] - z, v[1] + z); g.stroke(); });
    var who = Object.keys(x.pos), P = who.map(function (p) { var a = where(x.pos[p], T); return a && at(a[0], a[1]); });
    who.forEach(function (p, i) { if (!P[i]) return; var z = P[i]; g.strokeStyle = col(p); g.lineWidth = 1.8; for (var j = 1; j <= 14; j++) { var b = where(x.pos[p], T - j * .32); if (!b) break; b = at(b[0], b[1]); g.globalAlpha = .75 * (1 - j / 15); g.beginPath(); g.moveTo(z[0], z[1]); g.lineTo(b[0], b[1]); g.stroke(); z = b; } });
    g.globalAlpha = 1; who.forEach(function (p, i) { if (!P[i]) return; dot(g, P[i][0], P[i][1], 4, col(p)); g.strokeStyle = M.floor; g.lineWidth = 1.2; g.stroke(); });
    var k = x.kills.filter(function (k) { return T >= k[0] && T - k[0] < 9; }).pop(); if (!k) return true;
    g.font = "600 12px " + FACE; var a = g.measureText(k[1]).width, b = g.measureText(k[2]).width, X = (w - a - b - 18) / 2, y = h - 7; g.globalAlpha = Math.max(0, Math.min(1, (T - k[0]) / .4, (9 - (T - k[0])) / 1.2)); say(g, k[1], X, y, 600, 12, "left", col(k[1])); say(g, "\u203A", X + a + 9, y, 400, 13, "center", C.muted); say(g, k[2], X + a + 18, y, 600, 12, "left", col(k[2])); g.globalAlpha = 1; return true;
  }
  function still(f, now) { if (f.last === now) return true; f.last = now; return false; }
  function lines(f, g, w, h, t) {
    var L = DATA.lines, W = L.who, S = 3.4, i = calm ? 0 : Math.floor(t / S) % W.length, b = W[i], a = W[(i + W.length - 1) % W.length], v = calm ? 9 : t % S, u = ease(v / .75); if (v > .9 && still(f, [i, w, h, css].join())) return false; if (v <= .9) f.last = null;
    g.clearRect(0, 0, w, h); var x0 = 9, x1 = w - 9, top = 26, st = (h - top - 17) / (L.rows.length - 1), X = function (q) { return x0 + q / 100 * (x1 - x0); }, Y = function (k) { return top + 6 + k * st; };
    say(g, u < .5 ? a : b, 0, 7, 600, 12.5, "left", C.blue); say(g, "Gunfights", w, 7, 400, 11.5, "right", C.muted);
    L.rows.forEach(function (r, k) { g.strokeStyle = C.rule2; g.lineWidth = 1; g.beginPath(); g.moveTo(x0, Y(k)); g.lineTo(x1, Y(k)); g.stroke(); W.forEach(function (p) { if (p === b) return; g.globalAlpha = p === a ? u : 1; dot(g, X(r[1][p]), Y(k), 3.6, C.steel); }); g.globalAlpha = 1; });
    var P = L.rows.map(function (r, k) { return [X(r[1][a] + (r[1][b] - r[1][a]) * u), Y(k)]; }); g.strokeStyle = C.blue; g.lineWidth = 2.4; g.beginPath(); P.forEach(function (p, k) { if (!k) { g.moveTo(p[0], p[1]); return; } var z = P[k - 1], m = (z[1] + p[1]) / 2; g.bezierCurveTo(z[0], m, p[0], m, p[0], p[1]); }); g.stroke(); P.forEach(function (p) { dot(g, p[0], p[1], 5.4, C.blue); });
    return true;
  }
  function proj(f, g, w, h, t) {
    var J = DATA.proj, n = J.who.length, m = J.m.length, S = 4.2, i = calm ? 0 : Math.floor(t / S) % m, A = J.m[(i + m - 1) % m], B = J.m[i], v = calm ? 9 : t % S; if (v > 1.4 && still(f, [i, w, h, css].join())) return false; if (v <= 1.4) f.last = null;
    g.clearRect(0, 0, w, h); var top = 19, st = (h - top) / n, x0 = 48, bh = Math.min(11, st * .5); say(g, v < .38 ? A[0] : B[0], 0, 7, 600, 12.5, "left", C.blue); say(g, J.map, w, 7, 400, 11.5, "right", C.muted);
    J.who.forEach(function (p, k) { var u = ease((v - k * .055) / .8), q = [0, 1, 2].map(function (z) { return A[3][k][z] / A[2] + (B[3][k][z] / B[2] - A[3][k][z] / A[2]) * u; }), y = top + st * (k + .5), X = function (z) { return x0 + z * (w - x0); }; say(g, p.slice(0, 7), 0, y, 400, 11.5); g.fillStyle = C.track; g.fillRect(x0, y - bh / 2, w - x0, bh); g.globalAlpha = .75; g.fillStyle = C.steel; g.fillRect(X(q[1]), y - bh / 2, X(q[2]) - X(q[1]), bh); g.globalAlpha = 1; g.fillStyle = C.ink; g.fillRect(X(q[0]) - 1, y - bh / 2 - 2, 2, bh + 4); });
    return true;
  }
  function match(f, g, w, h, t) {
    var Z = DATA.match, W = Z.ways, S = 3.8, i = calm ? 0 : Math.floor(t / S) % W.length, A = W[(i + W.length - 1) % W.length], B = W[i], v = calm ? 9 : t % S; if (v > 1.2 && still(f, [i, w, h, css].join())) return false; if (v <= 1.2) f.last = null;
    g.clearRect(0, 0, w, h); var u = ease(v / 1.1), pc = A[2] + (B[2] - A[2]) * u, by = 41, n = B[0].length, st = (h - by - 14) / n, L = by + 15 + st * .5, x = pc / 100 * w; say(g, String(Math.round(pc)), 0, 17, 300, 34, "left", C.blue); say(g, String(100 - Math.round(pc)), w, 17, 300, 34, "right"); if (w > 165) say(g, "Win Chance", w / 2, 19, 400, 11.5, "center", C.muted);
    g.fillStyle = C.blue; g.fillRect(0, by, x - 1, 8); g.fillStyle = C.ink; g.fillRect(x + 1, by, w - x - 1, 8); var spot = function (c, p) { var k = c[0].indexOf(p); return k >= 0 ? [0, k] : [1, c[1].indexOf(p)]; };
    W[0][0].concat(W[0][1]).forEach(function (p) { var a = spot(A, p), b = spot(B, p), s = a[0] + (b[0] - a[0]) * u, y = L + (a[1] + (b[1] - a[1]) * u) * st; g.font = "600 12.5px " + FACE; var tw = g.measureText(p).width; g.globalAlpha = a[0] === b[0] ? 1 : 1 - .45 * Math.sin(Math.PI * u); say(g, p, s * (w - tw), y, 600, 12.5); g.globalAlpha = 1; });
    return true;
  }
  var KIND = { routes: routes, dots: dots, film: film, lines: lines, proj: proj, match: match }, OWN = { dots: 1, lines: 1, proj: 1, match: 1 };          // (OWN: clears its canvas itself, or leaves it as it is)

  /* ---------- one clock for all of them ---------- */
  function paint() {                                      // the theme's colours, read when it changes
    var e = D.querySelector(".cbh"), v = e && e.getAttribute("data-c"); if (!v || v === css) return !!v; css = v; C = JSON.parse(v); return true;
  }
  function draw(f, now) {
    if (!DATA[f.kind] || DATA[f.kind].length === 0) return;
    var w = f.el.clientWidth, h = f.el.clientHeight; if (w < 20 || h < 20) return;
    var d = Math.min(2.5, window.devicePixelRatio || 1), c = f.c, o = over(f.kind), W = Math.round((w + o[0] * 2) * d), H = Math.round((h + o[1] * 2) * d); if (c.width !== W || c.height !== H) { c.width = W; c.height = H; f.last = null; if (o[0]) c.style.cssText = "inset:" + -o[1] + "px " + -o[0] + "px;width:calc(100% + " + o[0] * 2 + "px);height:calc(100% + " + o[1] * 2 + "px);pointer-events:none"; }
    var g = c.getContext("2d"); g.setTransform(d, 0, 0, d, o[0] * d, o[1] * d); if (!OWN[f.kind]) g.clearRect(-o[0], -o[1], w + o[0] * 2, h + o[1] * 2);
    if (T0[f.kind] === undefined) T0[f.kind] = now; KIND[f.kind](f, g, w, h, (now - T0[f.kind]) / 1000, d); f.done = true;
  }
  function tick(now) {
    frame = 0; if (!paint()) return; var any = false;
    figs = figs.filter(function (f) { return f.el.isConnected; });
    figs.forEach(function (f) { if (!f.on && f.done) return; if (calm && f.done && f.sig === css + f.el.clientWidth) return; if (f.on) any = true; if (f.on || !f.done) { try { draw(f, now); f.sig = css + f.el.clientWidth; } catch (err) { if (!f.err) { f.err = 1; console.error("home figure", f.kind, err); } } } });
    if (any && !D.hidden && !calm) frame = requestAnimationFrame(tick);
  }
  function go() { if (!frame) frame = requestAnimationFrame(tick); }
  var eye = "IntersectionObserver" in window ? new IntersectionObserver(function (es) { es.forEach(function (e) { figs.forEach(function (f) { if (f.el !== e.target) return; if (e.isIntersecting && !f.met) { f.met = true; if (f.kind === "dots") delete T0.dots; } f.on = e.isIntersecting; });          // (Seasons starts from nothing the first time it's scrolled to)
      }); go(); }, { rootMargin: "120px 0px" }) : null;
  function scan() {
    D.querySelectorAll(".cbh-d").forEach(function (e) { var k = e.getAttribute("data-of"), v = e.getAttribute("data-v"); if (e.__v === v) return; e.__v = v; if (SEEN[k] === v) return; SEEN[k] = v; try { var x = JSON.parse(v); for (var n in x) { DATA[n] = x[n]; figs.forEach(function (f) { if (f.kind === n) { f.key = f.last = null; f.done = false; } }); } } catch (err) { console.error("home data", err); } });
    D.querySelectorAll("[data-cbh]").forEach(function (e) { if (e.__f) return; var c = D.createElement("canvas"), f = { el: e, kind: e.getAttribute("data-cbh"), c: c, on: !eye }; if (!KIND[f.kind]) return; c.setAttribute("aria-hidden", "true"); e.appendChild(c); e.__f = f; figs.push(f); if (eye) eye.observe(e); });
    if (figs.length) go();
  }
  var due = 0; function soon() { due = due || setTimeout(function () { due = 0; if (D.querySelector("[data-cbh], .cbh-d")) scan(); }, 40); }
  soon(); new MutationObserver(soon).observe(D.getElementById("root") || D.body, { childList: true, subtree: true });
  window.addEventListener("resize", go); D.addEventListener("visibilitychange", go);
  if (D.fonts && D.fonts.ready) D.fonts.ready.then(function () { figs.forEach(function (f) { f.last = null; }); go(); });
})();
