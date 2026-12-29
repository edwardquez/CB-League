/* CB League holidays: a string of lights along the top of the page and slow snow behind it. Added to the page by page.py only
   between the dates in holiday.py, whose style gives the colours for the theme in use.
   The lights hang from the top edge of the page and scroll away with it. Every other bulb is lit; on each beat
   they swap, and a bulb comes back on in another colour. A lit one throws a pool of light on the page; all drop a shadow.
   The snow is one canvas behind everything (over the painting and its embers), only along the top of the page: it thins out
   on the way down, and fades as the page is scrolled, when it stops being drawn at all. It draws about 30 times a second, and
   not while the tab is hidden. With "reduce motion" on, the lights just stay lit and there's no snow. */
(function () {
  if (window.__cbHoliday) return;
  window.__cbHoliday = true;
  var D = document, NS = "http://www.w3.org/2000/svg", calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  function rnd(a, b) { return a + Math.random() * (b - a); }
  function main() { return D.querySelector("[data-testid=stMain]"); }
  function look(k) { return getComputedStyle(D.documentElement).getPropertyValue(k).trim(); }
  function phone() { return window.innerWidth <= 640; }

  /* ---------- the lights ---------- */
  // each colour: the hot middle of the bulb, the lit glass, its deep edge, the same glass unlit, and the light it throws
  var SET = [["#FFD9C4", "#EE4433", "#9E1D18", "#5C1512", "255,78,54"], ["#FFF6D2", "#F9B531", "#B5690C", "#6B400C", "255,176,58"],
             ["#DBFBD6", "#35B06C", "#0F5C38", "#0C3B26", "62,214,124"], ["#D9EEFF", "#3F8CEB", "#1A4A9A", "#142F60", "76,154,255"]];
  var BEAT = .7, RISE = .13, FALL = .24, REST = .1;         // seconds: between swaps, to come on, to go out; and the light an unlit bulb still gives
  var box, px, sx, lx, LW = 0, OFF = 0, LS = 1, LR = 1, hung = [], wire = [], glass = [], dull = [], pool = [], drawn = null, light = null, made = "", lit = -1, HIGH = 104, HANG = 56, SOFT = .5;
  // the same string every time, with the small unevenness of one hung by hand
  function dice() { var s = 41; return function (a, b) { s = (s * 16807) % 2147483647; return a + (s / 2147483647) * (b - a); }; }
  function string(width) {
    var r = dice(), x = -r(60, 90), n = 0, top = -2.5;
    hung = []; wire = [];
    while (x < width + 20) {
      var L = r(222, 276), sag = L * r(.062, .076), k = Math.round(L / 41);                                         // one swag, pinned at both ends
      wire.push([x, top, x + L / 2, top + 2 * sag, x + L, top]);
      for (var i = 0; i < k; i++) { var t = (i + .5) / k + r(-.012, .012); hung.push({ x: x + L * t, y: top + 4 * sag * t * (1 - t), a: ((.5 - t) * -9 + r(-5, 5)) * Math.PI / 180, n: n++ }); r(0, 1); }
      x += L;
    }
  }
  function sheet(w, h) { var c = D.createElement("canvas"); c.width = Math.ceil(w); c.height = Math.ceil(h); return c; }
  function bulb(g) { g.beginPath(); g.moveTo(-3, 5.6); g.bezierCurveTo(-6.1, 8.7, -5.9, 14.6, -3, 19.2); g.bezierCurveTo(-1.8, 21.2, -.8, 22.4, 0, 22.4); g.bezierCurveTo(.8, 22.4, 1.8, 21.2, 3, 19.2); g.bezierCurveTo(5.9, 14.6, 6.1, 8.7, 3, 5.6); g.closePath(); }
  // one bulb: lit glass with a hard glint, in a ribbed socket
  function draw1(g, c, off) {
    bulb(g); var f = g.createRadialGradient(-.2, 13.8, .3, 0, 13.4, 9.2);
    if (off) { f.addColorStop(0, c[2]); f.addColorStop(1, c[3]); }                                                                             // unlit: just dark coloured glass
    else { f.addColorStop(0, c[0]); f.addColorStop(.14, c[0]); f.addColorStop(.44, c[1]); f.addColorStop(.64, c[1]); f.addColorStop(1, c[2]); }
    g.fillStyle = f; g.fill();
    g.save(); g.clip();
    g.strokeStyle = off ? c[3] : c[2]; g.lineWidth = 1.7; bulb(g); g.stroke();                                                                             // a thin dark rim, all inside the glass
    g.strokeStyle = "rgba(255,255,255,.34)"; g.lineWidth = .8; g.lineCap = "round"; g.beginPath(); g.moveTo(3.7, 12.4); g.bezierCurveTo(3.6, 15.4, 2.5, 18, 1.2, 20); g.stroke();   // light bouncing back at the lower right
    g.restore();
    g.fillStyle = off ? "rgba(255,255,255,.5)" : "rgba(255,255,255,.95)"; g.beginPath(); g.moveTo(-2.5, 7.9); g.bezierCurveTo(-3.9, 9.8, -4, 12.7, -3.1, 15.3); g.bezierCurveTo(-2.7, 13, -2.6, 10.4, -1.5, 8.3); g.quadraticCurveTo(-1.9, 7.4, -2.5, 7.9); g.closePath(); g.fill();
    var k = g.createLinearGradient(-3.6, 0, 3.6, 0); k.addColorStop(0, "#12291F"); k.addColorStop(.3, "#5B8C77"); k.addColorStop(.5, "#2F5A49"); k.addColorStop(1, "#0E2119");
    g.fillStyle = k; g.beginPath(); g.moveTo(-3, -1); g.lineTo(3, -1); g.lineTo(3.7, 6); g.quadraticCurveTo(0, 7.3, -3.7, 6); g.closePath(); g.fill();
    g.fillStyle = "rgba(5,16,11,.72)"; [1, 3.4].forEach(function (y) { g.fillRect(-3.4, y, 6.8, .8); });
  }
  // The bulbs are small, so they're made for the exact dots of this screen: each colour at each of seven tilts is drawn four times too
  // big and averaged down once, already tilted. A frame then lays them on whole dots, so nothing is ever resized or turned (that blurs).
  var BIG = 1.14, TILT = 2 * Math.PI / 180, SW, SH, AX, AY;
  function small(c, a, off) {
    var K = 4, q = LR * LS * BIG * K, s = sheet(SW * K, SH * K), g = s.getContext("2d");
    g.translate(AX * K, AY * K); g.rotate(a); g.scale(q, q); draw1(g, c, off);
    while (K > 1) { K /= 2; var t = sheet(SW * K, SH * K), h = t.getContext("2d"); h.drawImage(s, 0, 0, t.width, t.height); s = t; }
    if (LR < 1.8) sharpen(s);
    return s;
  }
  // on an ordinary monitor a bulb is about twelve dots wide: a touch more contrast between neighbours keeps its edges and glint clear
  function sharpen(s) {
    var w = s.width, h = s.height, g = s.getContext("2d"), im = g.getImageData(0, 0, w, h), d = im.data, o = new Uint8ClampedArray(d), y, x, m, i;
    for (y = 1; y < h - 1; y++) for (x = 1; x < w - 1; x++) {
      i = (y * w + x) * 4; if (o[i + 3] < 250) continue;
      for (m = 0; m < 3; m++) { var sum = 0, n = 0; [-4, 4, -4 * w, 4 * w].forEach(function (e) { if (o[i + e + 3] > 200) { sum += o[i + e + m]; n++; } }); if (n) d[i + m] = o[i + m] + .55 * (o[i + m] - sum / n); }
    }
    g.putImageData(im, 0, 0);
  }
  // every bulb and its pool of light, drawn once per colour; a frame only stamps them
  function paint() {
    var q = LR * LS;
    if (made !== (made = [q, light].join())) {
    SW = 2 * Math.ceil(9 * q * BIG) + 1; SH = Math.ceil(27 * q * BIG); AX = (SW - 1) / 2 + .5; AY = Math.ceil(2 * q * BIG);
    function set7(off) { return SET.map(function (c) { return [-3, -2, -1, 0, 1, 2, 3].map(function (n) { return small(c, n * TILT, off); }); }); }
    glass = set7(false); dull = set7(true);
    }
    drawn = null;
    hung.forEach(function (b) { b.t = Math.max(-3, Math.min(3, Math.round(b.a / TILT))); b.px = Math.round(b.x * q) - (SW - 1) / 2; b.py = Math.round(b.y * q) - AY; });
    // close to the bulb a strong bloom, then a wide pool under it that runs into its neighbours'
    pool = SET.map(function (c) {
      var z = 104, s = sheet(z * SOFT * LS, z * SOFT * LS), g = s.getContext("2d"); g.scale(SOFT * LS, SOFT * LS);
      [[52, 42, 21, light ? .58 : .52], [52, 52, 51, light ? .24 : .24]].forEach(function (p) {
        var f = g.createRadialGradient(p[0], p[1], 0, p[0], p[1], p[2]);
        [[0, 1], [.25, .74], [.5, .36], [.75, .1], [1, 0]].forEach(function (o) { f.addColorStop(o[0], "rgba(" + c[4] + "," + (p[3] * o[1]).toFixed(3) + ")"); });
        g.fillStyle = f; g.fillRect(0, 0, z, z);
      });
      return s;
    });
  }
  // what never moves: the wire, and the shadows it and the bulbs drop on the page
  function still() {
    var g = sx, q = LR * LS; g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, g.canvas.width, g.canvas.height); g.scale(q, q);
    function run(dx, dy) { g.beginPath(); wire.forEach(function (w) { g.moveTo(w[0] + dx, w[1] + dy); g.quadraticCurveTo(w[2] + dx, w[3] + dy, w[4] + dx, w[5] + dy); }); g.stroke(); }
    var sh = light ? "36,48,58" : "2,6,16";
    [[3.4, .05], [2.2, .08], [1.2, .12]].forEach(function (p) { g.strokeStyle = "rgba(" + sh + "," + p[1] + ")"; g.lineWidth = p[0] * 1.5; run(2.5, 5); });
    var z = 34, s = sheet(z * q, z * q), c = s.getContext("2d"), f; c.scale(q, q);
    f = c.createRadialGradient(17, 17, 0, 17, 17, 16); [[0, .44], [.3, .31], [.62, .1], [1, 0]].forEach(function (o) { f.addColorStop(o[0], "rgba(" + sh + "," + o[1] * (light ? 1 : 1.2) + ")"); }); c.fillStyle = f; c.fillRect(0, 0, z, z);
    each(function (b) { g.save(); g.translate(b.x + 3.6, b.y + 6.5); g.rotate(b.a); g.drawImage(s, -9, .5, 18, 30); g.restore(); });
    g.lineCap = "round"; g.strokeStyle = light ? "#2C5243" : "#35604E"; g.lineWidth = 2; run(0, 0);
    g.strokeStyle = light ? "rgba(140,178,158,.7)" : "rgba(130,176,156,.55)"; g.lineWidth = .7; run(-.2, -.5);
  }
  function each(f) { for (var i = 0; i < hung.length; i++) { var b = hung[i]; if (b.x * LS < LW + 30 && !(LS === 1 && b.x < 66)) f(b); } }
  // t: seconds. On each beat the lit half goes out and the other half comes on, with a small flare: red and green,
  // then amber and blue, and a bulb that was red comes back green. Between swaps nothing moves, so nothing is drawn
  function shine(t) {
    if (!glass.length) return;
    var N = SET.length, h = SOFT * LS, beat = Math.floor(t / BEAT), x = t - beat * BEAT, done = x > Math.max(FALL, RISE * 2.6);
    if (done && drawn === beat) return;
    drawn = done ? beat : null;
    [px, lx].forEach(function (g) { g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, g.canvas.width, g.canvas.height); });
    each(function (b) {
      var half = b.n % 2, on = calm || beat % 2 === half, v = Math.min(1, x / (on ? RISE : FALL)); v = v * v * (3 - 2 * v);
      b.v = calm ? 1 : on ? v : 1 - v;                                                                        // how lit it is
      b.to = calm ? b.n % N : ((b.n + 2 * Math.floor((beat - half) / 2)) % N + N) % N;
      b.up = calm || !on ? 1 : 1 + .28 * Math.sin(Math.min(1, x / (RISE * 2.6)) * Math.PI);
    });
    px.globalCompositeOperation = light ? "source-over" : "lighter";                          // (at night neighbours' light adds up)
    each(function (b) {
      px.setTransform(h, 0, 0, h, b.x * h, (b.y + 14) * h);
      var z = 104 * (.93 + .07 * b.up);
      px.globalAlpha = Math.min(1, (REST + (1 - REST) * b.v) * b.up * .92); px.drawImage(pool[b.to], -z / 2, -z * .385, z, z);
    });
    each(function (b) {
      if (b.v < 1) lx.drawImage(dull[b.to][b.t + 3], b.px, b.py);
      if (b.v > 0) { lx.globalAlpha = b.v; lx.drawImage(glass[b.to][b.t + 3], b.px, b.py); lx.globalAlpha = 1; }
    });
  }
  // puts the string up, and again when the page, the window's width or the theme changes. It's as wide as the window and stays put on the
  // screen: the menu slides over it, and nothing is drawn again. (On a computer the menu's open button sits in the corner: no bulbs
  // over it, just the wire)
  function hang() {
    var m = main(); if (!m) return;
    if (!box) { box = D.createElement("div"); box.id = "cb-lights"; box.setAttribute("aria-hidden", "true"); var C = [0, 1, 2].map(function () { return box.appendChild(D.createElement("canvas")).getContext("2d"); }); px = C[0]; sx = C[1]; lx = C[2]; }
    if (box.parentNode !== m) m.appendChild(box);
    var w = window.innerWidth, s = phone() ? .54 : 1, r = Math.min(3, window.devicePixelRatio || 1), off = -Math.round(m.getBoundingClientRect().left * 1000) / 1000, day = look("--cb-day") === "1";
    if (off !== OFF) { OFF = off; [px, sx, lx].forEach(function (g) { g.canvas.style.left = off + "px"; }); }
    if (w === LW && s === LS && r === LR && day === light) return;
    var sized = w !== LW || s !== LS || r !== LR; LW = w; LS = s; LR = r; light = day;
    if (sized) {                                                       // the pools are all blur, so they're drawn at half size
      [[px, HIGH, SOFT], [sx, HANG, r], [lx, HANG, r]].forEach(function (q) { var c = q[0].canvas; c.width = Math.round(w * q[2]); c.height = Math.round(q[1] * s * q[2]); c.style.width = c.width / q[2] + "px"; c.style.height = c.height / q[2] + "px"; });
      string(w / s);
    }
    paint(); still(); shine(performance.now() / 1000);
  }

  /* ---------- the snow ---------- */
  var cv, cx, W = 0, H = 0, R = 1, F = [], dots = {}, tone = "", last = 0, wind = 0, blow = 0, born = 0, shown = 1, pale = 1, big = 1, down = 0, asked = 0, edge = 0;
  // three flakes, near to far, drawn once: a soft white dot, over a soft cool shadow where the page itself is light
  function flakes() {
    asked = 0;
    var c = look("--cb-snow") || "255,255,255", edge = look("--cb-snow-edge"), now = c + edge;
    if (now === tone) return;                              // the same theme still
    tone = now; pale = edge ? 1.5 : 1; big = edge ? 1.22 : 1;                                             // (white on a light page needs a little more of itself)
    [["far", .34], ["mid", .3], ["near", .12]].forEach(function (q) {
      var s = D.createElement("canvas"), z = 32, g = s.getContext("2d"); s.width = s.height = z;
      if (edge) { var e = g.createRadialGradient(16.6, 18, 0, 16.6, 18, 14); e.addColorStop(0, "rgba(" + edge + ",.6)"); e.addColorStop(.6, "rgba(" + edge + ",.34)"); e.addColorStop(1, "rgba(" + edge + ",0)"); g.fillStyle = e; g.fillRect(0, 0, z, z); }
      var k = edge ? .8 : 1, f = g.createRadialGradient(16, 16, 0, 16, 16, 16 * k);
      f.addColorStop(0, "rgba(" + c + ",1)"); f.addColorStop(edge ? .48 : q[1], "rgba(" + c + "," + (edge ? 1 : q[0] === "near" ? .7 : .92) + ")"); f.addColorStop(1, "rgba(" + c + ",0)");
      g.fillStyle = f; g.fillRect(0, 0, z, z); dots[q[0]] = s;
    });
  }
  function flake(y) {
    var z = Math.pow(Math.random(), 1.7), near = Math.random() < .07;            // most of them small and far off
    return { x: Math.random() * (W + 60) - 30, y: y === undefined ? rnd(-26, -5) : y, r: near ? rnd(4.6, 6.4) : 1.7 + z * 2.3, v: near ? rnd(17, 22) : 7 + z * 10,
             k: near ? "near" : z > .4 ? "mid" : "far", o: near ? rnd(.2, .3) : rnd(.42, .6) + z * .24, a: rnd(4, 13), f: rnd(.35, .8), p: rnd(0, 6.28) };
  }
  function size() {
    var m = main(); if (!m || !cv) return;
    edge = parseFloat(getComputedStyle(m).paddingLeft) || 0;                    // (the menu lies over that much of it)
    var w = window.innerWidth, h = Math.min(phone() ? 380 : 500, Math.round(window.innerHeight * .62));
    if (w === W && h === H) return;
    var ow = W; W = w; H = h; R = Math.min(1.5, window.devicePixelRatio || 1);
    cv.style.left = 0; cv.style.width = W + "px"; cv.style.height = H + "px"; cv.width = Math.round(W * R); cv.height = Math.round(H * R);
    var n = Math.round(W * H / (phone() ? 5600 : 9200));
    if (ow) F.forEach(function (f) { f.x *= W / ow; });
    while (F.length < n) F.push(flake(Math.random() * H));
    F.length = n;
  }
  function soon(ms) { setTimeout(function () { requestAnimationFrame(draw); }, ms); }
  function draw(now) {
    var dt = Math.min(.1, (now - last) / 1000), t = now / 1000, up = Math.max(0, 1 - down / 280); last = now;
    if (!up || !W) {                                        // scrolled past it: wiped once, then only a look now and then
      if (shown) { cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, cv.width, cv.height); shown = 0; }
      soon(300); return;
    }
    soon(22);
    if (!cv.isConnected) { var app = D.querySelector(".stApp"); if (!app) return; app.appendChild(cv); }
    shown = 1; born = Math.min(1, born + dt / 1.6);
    if ((asked += dt) > .4) { flakes(); hang(); }
    if (now - lit > 28) { lit = now; shine(t); }
    if (Math.random() < dt / 9) blow = rnd(-5, 5);                              // the air changes its mind now and then
    wind += (blow - wind) * dt * .25;
    cx.setTransform(R, 0, 0, R, 0, 0); cx.clearRect(0, 0, W, H);
    for (var i = 0; i < F.length; i++) {
      var f = F[i]; f.y += f.v * dt; f.x += wind * (f.v / 14) * dt;
      if (f.y > H + 6) F[i] = f = flake();
      if (f.x < -34) f.x += W + 64; else if (f.x > W + 34) f.x -= W + 64;
      var d = f.y / H, thin = d < .3 ? 1 : Math.max(0, 1 - (d - .3) / .7); thin = thin * thin * (3 - 2 * thin);
      cx.globalAlpha = Math.min(1, f.o * pale) * thin * up * born;
      if (cx.globalAlpha > .01 && f.x > edge - 8) cx.drawImage(dots[f.k], f.x + Math.sin(t * f.f + f.p) * f.a - f.r * big, f.y - f.r * big, f.r * 2 * big, f.r * 2 * big);
    }
    cx.globalAlpha = 1;
  }

  function set() { hang(); size(); }
  hang();
  if (!calm) {
    cv = D.createElement("canvas"); cv.id = "cb-snow"; cv.setAttribute("aria-hidden", "true"); cx = cv.getContext("2d");
    flakes(); var app = D.querySelector(".stApp"); if (app) app.appendChild(cv);
    size(); requestAnimationFrame(draw);
    D.addEventListener("scroll", function (e) { if (e.target === main()) down = e.target.scrollTop; }, { passive: true, capture: true });
  }
  window.addEventListener("resize", set);
  var seen = null;
  setInterval(function () {                    // a page change can bring a new main area; the menu opening or closing changes its width
    var m = main(); if (m) down = m.scrollTop;
    if (m && m !== seen && window.ResizeObserver) { seen = m; new ResizeObserver(set).observe(m); }
    set();
  }, 1200);
})();
