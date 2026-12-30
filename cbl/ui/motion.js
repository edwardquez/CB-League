/* CB League figure motion.
   Runs once in the page (page.py puts it there). Three jobs (and, before them, what the app's own controls do in the browser):
   1. Scroll: every figure block (.cb) waits, frozen on its first frame, until it scrolls into view, then plays.
   2. Replay: when a filter, tab, mode or map changes what a figure shows, that figure plays again from the start.
   3. Charts: Plotly charts draw in the way the design did (lines draw left to right, dots pop, bars grow,
      the radar unfolds), again only once on screen and again whenever their data changes.
   With "reduce motion" switched on in the device settings, none of this runs and everything shows at once. */
(function () {
  if (window.__cbMotion) return;
  window.__cbMotion = true;
  var D = document, R = D.documentElement;
  // a figure with parts to switch off (film_kit.py's switches): "Only" leaves one on, "Show All" brings them all back
  D.addEventListener("click", function (e) {
    var o = e.target && e.target.closest && e.target.closest("[data-cbonly], [data-cball]");
    if (!o) return;
    var w = o.closest(".cb-sw"), one = o.getAttribute("data-cbonly");
    if (!w) return;
    e.preventDefault();
    w.querySelectorAll("input[data-cbc]").forEach(function (i) { i.checked = one !== null && i.getAttribute("data-cbc") !== one; });
  });
  // a link in a figure that has a button of its own out of sight (class "cbgo KEY"): press that, so the app doesn't load all over again
  D.addEventListener("click", function (e) {
    var a = e.target && e.target.closest && e.target.closest("a.cbgo"), g = a && a.getAttribute("data-g");             // (data-g, data-n: one of the many in a film_kit.presser)
    var b = a && !(e.ctrlKey || e.metaKey || e.shiftKey) && (g ? D.querySelectorAll(".st-key-" + g + " button")[+a.getAttribute("data-n")] : D.querySelector(".st-key-" + a.className.split(" ").pop() + " button, .st-key-" + a.className.split(" ").pop() + " a"));
    if (b) { e.preventDefault(); b.click(); }
  }, true);
  // a strip of games (the Film Room's): it goes round by itself, slows to a stop under a pointer, and follows a drag or a swipe. At full speed it is one
  // animation the browser runs away from the page's own work, so nothing here happens while it just moves. For anything else (slowing, standing, a drag) the
  // page takes it over and places it itself: a browser that is told to slow its own animation to nothing can show it where it was seconds ago.
  // With "reduce motion" on it stays a strip to scroll.
  var calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches, PACE = 26;      // pixels a second
  function belt(w) {
    var s = w.firstElementChild, c = s && s.firstElementChild;
    if (!c || w.__belt || !s.animate) return;
    if (c.offsetWidth < w.clientWidth + 40) return;                                 // (a few games that fit stand still; looked at again as the page changes)
    w.__belt = true; w.scrollLeft = 0; w.classList.add("go");
    var a = null, x = 0, v = 1, last = 0, loop = 0, over = false, held = false, inside = false, seen = true, want = 1, back = 0, drag = null, fling = false;       // (x: how far along, in pixels. v: how fast, 1 is full speed)
    function put(to) { var n = c.offsetWidth || 1; x = ((to % n) + n) % n; s.style.transform = "translate3d(" + -x + "px,0,0)"; }
    function glide() { var n = c.offsetWidth; if (!n) return; var ms = n / PACE * 1000; a = s.animate([{ transform: "translate3d(0,0,0)" }, { transform: "translate3d(-50%,0,0)" }], { duration: ms, iterations: Infinity }); a.currentTime = x / n * ms; }
    function take() { if (!a) return; var ms = a.effect.getTiming().duration, k = ((a.currentTime || 0) % ms) / ms; put(k * c.offsetWidth); a.cancel(); a = null; }
    function go() { if (!loop) { last = performance.now(); loop = requestAnimationFrame(step); } }
    function px(d) { take(); put(x + d); if (v) go(); }
    function step(now) {
      var dt = Math.max(0, Math.min(50, now - last)); last = now; loop = 0;
      v += (want - v) * (1 - Math.pow(.84, dt / 16.7)); if (Math.abs(want - v) < .02) v = want;
      put(x + v * PACE * dt / 1000);
      if (v !== want || fling) loop = requestAnimationFrame(step); else if (v) glide();
    }
    function set() {
      want = over || held || inside ? 0 : 1;
      if (!seen) { take(); cancelAnimationFrame(loop); loop = 0; return; }
      if (loop || (a ? want : v === want && !want)) return;                          // (on its way already, or as it should be)
      take(); go();
    }
    w.addEventListener("pointerenter", function (e) { if (e.pointerType === "mouse") { over = true; set(); } });
    w.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") { over = false; set(); } });
    w.addEventListener("focusin", function (e) {                                     // the keyboard: stop, and bring the game it's on into sight
      var g = e.target.closest("a"); if (!g || !g.matches(":focus-visible")) return;
      inside = true; set(); take(); w.scrollLeft = 0;
      var l = g.getBoundingClientRect().left - w.getBoundingClientRect().left, max = w.clientWidth - g.offsetWidth - 30;
      if (l < 30) px(l - 30); else if (l > max) px(l - max);
    });
    w.addEventListener("focusout", function () { inside = false; w.scrollLeft = 0; set(); });
    w.addEventListener("scroll", function () { if (w.scrollLeft) w.scrollLeft = 0; });
    w.addEventListener("pointerdown", function (e) { if (e.button) return; clearTimeout(back); cancelAnimationFrame(w.__fly); fling = false; held = true; w.__pulled = false; drag = { x: e.clientX, x0: e.clientX, t: e.timeStamp, v: 0, id: e.pointerId }; set(); });
    w.addEventListener("pointermove", function (e) {
      if (!drag || e.pointerId !== drag.id) return;
      if (!w.__pulled) { if (Math.abs(e.clientX - drag.x0) < 7) return; w.__pulled = true; drag.x = e.clientX; try { w.setPointerCapture(drag.id); } catch (err) {} }
      var d = drag.x - e.clientX, dt = Math.max(1, e.timeStamp - drag.t); drag.v = drag.v * .6 + d / dt * .4; drag.x = e.clientX; drag.t = e.timeStamp; px(d);
    });
    function up(e) {
      if (!drag || e.pointerId !== drag.id) return;
      var f = w.__pulled && e.type === "pointerup" && e.timeStamp - drag.t < 80 ? drag.v : 0, t = performance.now(), touch = e.pointerType !== "mouse"; drag = null;
      (function fly(n) { fling = Math.abs(f) >= .03 && !drag; if (!fling) return; px(f * Math.max(0, Math.min(40, n - t))); f *= Math.pow(.996, Math.max(0, n - t)); t = n; w.__fly = requestAnimationFrame(fly); })(t);
      setTimeout(function () { w.__pulled = false; }, 40);
      back = setTimeout(function () { held = false; set(); }, touch ? 1100 : 60);
    }
    w.addEventListener("pointerup", up); w.addEventListener("pointercancel", up);
    w.addEventListener("dragstart", function (e) { e.preventDefault(); });
    w.addEventListener("wheel", function (e) { if (Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return; e.preventDefault(); px(e.deltaX); }, { passive: false });
    if ("IntersectionObserver" in window) new IntersectionObserver(function (es) { seen = es[es.length - 1].isIntersecting; set(); }).observe(w);
  }
  if (!calm) {
    var due = 0, belts = function () { due = due || setTimeout(function () { due = 0; D.querySelectorAll(".cbtk:not(.go)").forEach(belt); }, 60); };
    belts(); new MutationObserver(belts).observe(D.getElementById("root") || D.body, { childList: true, subtree: true }); window.addEventListener("resize", belts);
    window.addEventListener("click", function (e) { var w = e.target && e.target.closest && e.target.closest(".cbtk"); if (w && w.__pulled) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);      // (letting go of a drag isn't a click)
  }
  // the menu of views (film_kit.explorer): its groups open and close here, and a view lights up as it's pressed, before the app has answered
  var narrow = window.matchMedia ? matchMedia("(max-width: 1000px)") : { matches: false };
  function shown(g) { return getComputedStyle(g).getPropertyValue("--d").trim() !== "none"; }
  function fold(g, open) { g.classList.toggle("open", open); g.classList.toggle("shut", !open); g.firstElementChild.setAttribute("aria-expanded", open); }
  function rest(m, at) {                                // the app has answered: the menu shows what it says
    m.classList.remove("busy");
    m.querySelectorAll(".go").forEach(function (b) { b.classList.remove("go"); });
    if (at !== undefined) m.querySelectorAll("[data-v]").forEach(function (b) { if (b.getAttribute("data-v") === at) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    var body = D.querySelector("." + m.getAttribute("data-b")); if (body) body.removeAttribute("data-wait");
  }
  D.addEventListener("click", function (e) {
    var b = e.target && e.target.closest && e.target.closest(".cbx button"); if (!b) return;
    var m = b.closest(".cbx"), all = [].slice.call(m.querySelectorAll(".cbx-g"));
    if (b.classList.contains("cbx-h")) {
      var g = b.parentNode, open = !shown(g);
      if (open && narrow.matches) all.forEach(function (x) { if (x !== g) fold(x, false); });
      fold(g, open); return;
    }
    if (b.hasAttribute("aria-current") && !m.classList.contains("busy")) return;
    var p = D.querySelectorAll("." + m.getAttribute("data-p") + " button")[+b.getAttribute("data-n")], body = D.querySelector("." + m.getAttribute("data-b")); if (!p) return;
    all.forEach(function (x) { if (x.contains(b) || shown(x) && !narrow.matches) fold(x, true); });      // (what's open stays open: nothing jumps from under the pointer)
    m.querySelectorAll(".go").forEach(function (x) { x.classList.remove("go"); });
    m.classList.add("busy"); b.classList.add("go"); if (body) body.setAttribute("data-wait", "");
    p.click();
  }, true);
  D.addEventListener("cb-at", function (e) {
    var k = e.detail && e.detail.k; D.querySelectorAll(".cbx").forEach(function (m) { if (!k) { if (m.classList.contains("busy")) rest(m); } else if (m.getAttribute("data-for") === k) rest(m, e.detail.v); });
  });
  // Find a Visual (find.py): the box looks through its own list as you type, and a pick presses that figure's button out of sight. Once the app has
  // it on the page, it's brought to the top of the screen, unless you've started scrolling yourself by then.
  function plain(t) { return t.toLowerCase().replace(/[\/'’]/g, "").replace(/[^a-z0-9]+/g, " ").trim(); }
  function near(a, b, k) {                              // typed a, meant b (or how b starts), give or take k letters
    var p = [], i, j, q, d;
    for (j = 0; j <= b.length; j++) p[j] = j;
    for (i = 1; i <= a.length; i++) { q = p[0]; p[0] = i; for (j = 1; j <= b.length; j++) { d = p[j]; p[j] = Math.min(p[j] + 1, p[j - 1] + 1, q + (a[i - 1] !== b[j - 1])); q = d; } }
    for (j = Math.max(0, a.length - k); j <= b.length; j++) if (p[j] <= k) return true;
    return false;
  }
  function book(f) {                                    // the list, read once
    var os = f.querySelectorAll(".cbf-o");
    if (f.__book && f.__book.length === os.length && f.__book[0].o === os[0]) return f.__book;
    return (f.__book = [].map.call(os, function (o, n) {
      var t = o.querySelector("span").textContent, name = plain(t), at = plain(o.querySelector("small").textContent), w = plain(o.getAttribute("data-w") || "");
      return { o: o, n: n, t: t, name: name, tight: name.replace(/ /g, ""), nw: name.split(" "), w: w.split(" "), at: at.split(" ") };
    }));
  }
  function starts(ws, k) { return ws.some(function (x) { return x.indexOf(k) === 0; }); }
  function look(f) {                                    // what's typed -> the rows in order, best first
    var q = plain(f.querySelector("input").value), ks = q ? q.split(" ") : [], tight = q.replace(/ /g, ""), B = book(f), hit = [];
    function run(loose) {
      B.forEach(function (e) {
        var s = 0, ok = ks.every(function (k) {
          var g = starts(e.nw, k) ? 9 : k.length > 1 && e.name.indexOf(k) >= 0 ? 6 : starts(e.w, k) ? 4 : starts(e.at, k) ? 2 : 0;
          if (!g && loose && k.length > 3) g = e.nw.concat(e.w).some(function (x) { return x.length > 3 && near(k, x, k.length > 6 ? 2 : 1); }) ? 1 : 0;
          s += g; return g > 0;
        });
        if (!ok && tight.length > 2 && e.tight.indexOf(tight) >= 0) { ok = true; s = 7 * ks.length; }
        if (ok) hit.push({ e: e, s: s + (e.name === q ? 30 : e.name.indexOf(q) === 0 ? 12 : 0) });
      });
    }
    if (ks.length) { run(false); if (!hit.length) run(true); hit.sort(function (a, b) { return b.s - a.s || a.e.n - b.e.n; }); }
    else hit = B.map(function (e) { return { e: e }; });
    B.forEach(function (e) { e.o.classList.add("no"); e.o.style.order = ""; mark(e, ""); });
    hit.forEach(function (h, i) { h.e.o.classList.remove("no"); if (ks.length) { h.e.o.style.order = i; mark(h.e, ks); } });
    f.classList.toggle("typed", !!f.querySelector("input").value); f.classList.toggle("none", !hit.length);
    f.__hits = hit.map(function (h) { return h.e.o; });
    light(f, ks.length && hit.length ? 0 : -1);
  }
  function mark(e, ks) {                                // the letters typed, bold in the name
    var sp = e.o.querySelector("span"), t = e.t, at = -1, k = "";
    if (ks) ks.forEach(function (x) { if (at >= 0) return; var m = new RegExp("(^|[^a-z0-9])(" + x + ")", "i").exec(t); if (m) { at = m.index + m[1].length; k = m[2]; } });
    if (at < 0) { if (sp.firstElementChild) sp.textContent = t; return; }
    var b = D.createElement("b"); b.textContent = k; sp.textContent = t.slice(0, at); sp.appendChild(b); sp.appendChild(D.createTextNode(t.slice(at + k.length)));
  }
  function light(f, i, show) {
    var i0 = f.querySelector("input"), o = f.__hits && f.__hits[i];
    f.querySelectorAll(".cbf-o.at").forEach(function (x) { x.classList.remove("at"); x.removeAttribute("aria-selected"); });
    f.__i = o ? i : -1;
    if (o) { o.classList.add("at"); o.setAttribute("aria-selected", "true"); i0.setAttribute("aria-activedescendant", o.id); if (show) { var l = o.parentNode, y = o.offsetTop; if (y < l.scrollTop + 6) l.scrollTop = y - 34; else if (y + o.offsetHeight > l.scrollTop + l.clientHeight - 6) l.scrollTop = y + o.offsetHeight - l.clientHeight + 6; } }
    else i0.removeAttribute("aria-activedescendant");
  }
  function open(f, on) {
    if (on === f.classList.contains("open")) return;
    f.classList.toggle("open", on); f.querySelector("input").setAttribute("aria-expanded", on);
    if (on) { look(f); f.querySelector(".cbf-l").scrollTop = 0; }
  }
  function choose(f, o) {
    var b = D.querySelectorAll(".st-key-" + o.getAttribute("data-g") + " button")[+o.getAttribute("data-n")], i = f.querySelector("input"); if (!b) return;
    i.value = ""; open(f, false); f.classList.remove("typed", "none"); i.blur(); b.click(); bring(o.getAttribute("data-a"));
  }
  var sought = 0;
  function bring(aim) {
    var me = ++sought, t0 = Date.now(), own = false, ran = false, A = D.querySelector("[data-testid=stApp]"), M = D.querySelector("[data-testid=stMain]"), kind = aim.slice(0, 2), rest_ = aim.slice(2), tries = 0, left = 0;
    function mine() { own = true; }
    ["wheel", "touchstart", "mousedown", "keydown"].forEach(function (x) { setTimeout(function () { D.addEventListener(x, mine, { once: true, passive: true }); }, 60); });
    function target() {
      if (kind === "h:") return [].filter.call(M.querySelectorAll(".cb-h2, .cb-lab"), function (e) { return plain(e.textContent) === plain(rest_) && e.offsetParent && !e.closest("[data-stale=true]"); })[0];
      var cut = rest_.indexOf("|"), k = rest_.slice(0, cut), v = rest_.slice(cut + 1), m = [].filter.call(D.querySelectorAll(".cbx"), function (e) { return is(e.getAttribute("data-for")); })[0];
      function is(x) { return k.slice(-1) === "*" ? x.indexOf(k.slice(0, -1)) === 0 : x === k; }                 // ("fr_lbx_*": the same menu under any mode)
      var on = m && ([].some.call(D.querySelectorAll(".cb-at"), function (e) { return is(e.getAttribute("data-k")) && e.getAttribute("data-at") === v; }) || Date.now() - t0 > 2500);
      return on ? (narrow.matches ? D.querySelector("." + m.getAttribute("data-b")) : m) : null;
    }
    (function go() {
      if (me !== sought || own || Date.now() - t0 > 15000) return;
      var run = A && A.getAttribute("data-test-script-state") === "running"; ran = ran || run;
      var e = !run && (ran || Date.now() - t0 > 500) && target();
      if (!e) { setTimeout(go, 90); return; }
      if (tries && Math.abs(M.scrollTop - Math.min(left, M.scrollHeight - M.clientHeight)) > 4) return;      // (it isn't where this left it: someone moved it)
      var y = e.getBoundingClientRect().top - (window.innerWidth <= 640 ? 74 : 72);
      if (Math.abs(y) > 3 && M.scrollTop + y > -40) { left = Math.max(0, M.scrollTop + y); M.scrollBy({ top: y, behavior: calm || tries ? "auto" : "smooth" }); } else left = M.scrollTop;
      if (!tries) { var h = kind === "h:" ? e : D.querySelector("." + (e.getAttribute("data-b") || "none") + " .cb-h2") || e.querySelector(".cb-h2"); if (h && !calm) { h.classList.remove("cbf-hit"); void h.offsetWidth; h.classList.add("cbf-hit"); setTimeout(function () { h.classList.remove("cbf-hit"); }, 1600); } }
      if (++tries < 3) setTimeout(go, 750);             // (a chart above it may still have been growing)
    })();
  }
  D.addEventListener("focusin", function (e) { var f = e.target.closest && e.target.closest(".cbf"); if (f && e.target.tagName === "INPUT") open(f, true); });
  D.addEventListener("focusout", function (e) { var f = e.target.closest && e.target.closest(".cbf"); if (f && !(e.relatedTarget && f.contains(e.relatedTarget))) open(f, false); });
  D.addEventListener("input", function (e) { var f = e.target.closest && e.target.closest(".cbf"); if (f) { open(f, true); look(f); f.querySelector(".cbf-l").scrollTop = 0; } });
  D.addEventListener("mousedown", function (e) { var f = e.target.closest && e.target.closest(".cbf"); if (!f) return; if (e.target.tagName !== "INPUT") e.preventDefault(); if (e.target.closest(".cbf-l")) return; f.querySelector("input").focus(); open(f, true); });
  D.addEventListener("mousemove", function (e) { var o = e.target.closest && e.target.closest(".cbf-o"), f = o && o.closest(".cbf"); if (o && f.__hits && !o.classList.contains("at")) light(f, f.__hits.indexOf(o)); });
  D.addEventListener("click", function (e) {
    var f = e.target.closest && e.target.closest(".cbf"), o = f && e.target.closest(".cbf-o"); if (!f) return;
    if (o) { e.preventDefault(); choose(f, o); } else if (e.target.closest(".cbf-x")) { var i = f.querySelector("input"); i.value = ""; i.focus(); open(f, true); look(f); }
  });
  D.addEventListener("keydown", function (e) {
    var t = e.target, f = t.closest && t.closest(".cbf");
    if (!f) {                                           // "/" anywhere on a page that has the box
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      var g = D.querySelector(".cbf input, .cbgf input"); if (g) { e.preventDefault(); g.focus(); g.closest(".cbf, .cbgf").scrollIntoView({ block: "nearest" }); } return;
    }
    if (t.tagName !== "INPUT") return;
    var H = f.__hits || [], i = f.__i === undefined ? -1 : f.__i;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); open(f, true); H = f.__hits; if (H.length) light(f, e.key === "ArrowDown" ? (i + 1) % H.length : (i <= 0 ? H.length : i) - 1, true); }
    else if (e.key === "Enter") { e.preventDefault(); if (!e.isComposing && f.classList.contains("open") && H[i]) choose(f, H[i]); }
    else if (e.key === "Escape") { e.preventDefault(); if (t.value) { t.value = ""; look(f); } else { open(f, false); t.blur(); } }
    e.stopPropagation();
  }, true);
  if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!("IntersectionObserver" in window) || !("MutationObserver" in window)) return;
  R.classList.add("cbm-js");

  var ANIM = ".cu,.cb-grow,.cb-rise,.cb-gx,.cb-gxc,.cb-gy,.cb-gyd,.cb-cellin,.cb-pop,.cb-dslide,.cb-pslide,.cb-fadein,.cb-bal,.cb-tnst,.cb-tnwin,.cb-strip,.tv-in";

  /* ---------- 1 + 2: HTML figures ---------- */
  var seen = new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      if (!e.isIntersecting) return;
      seen.unobserve(e.target);
      e.target.classList.add("cbm-on");
    });
  }, { rootMargin: "0px 0px -6% 0px", threshold: 0 });

  function arm(b) {                      // freeze on the first frame, restart, and wait to be seen
    if (!b.querySelector(ANIM)) { b.classList.add("cbm-on"); return; }
    b.classList.remove("cbm-on");          // (that alone pauses them)
    // back to the start by the clock. Taking an animation off and putting it back within one frame can leave Chrome
    // drawing the thing as it was at the start for good: the tournament bracket stayed invisible
    if (b.getAnimations) b.getAnimations({ subtree: true }).forEach(function (a) { if (a.animationName) a.currentTime = 0; });
    else { b.classList.add("cbm-reset"); void b.offsetWidth; b.classList.remove("cbm-reset"); }
    seen.unobserve(b);
    seen.observe(b);
  }

  /* ---------- 3: Plotly charts ---------- */
  var plotSeen = new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      var gd = e.target;
      gd.__cbmVisible = e.isIntersecting;
      if (e.isIntersecting && gd.getAttribute("data-cbm") === "wait") playPlot(gd);
    });
  }, { rootMargin: "0px 0px -6% 0px", threshold: 0 });

  function sig(gd) {
    try {
      var s = JSON.stringify((gd.data || []).map(function (t) {
        return [t.type, t.x, t.y, t.r, t.theta, t.z, t.visible];
      }));
      var h = 0;
      for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
      return s.length + ":" + h;
    } catch (err) { return String(Math.random()); }
  }

  function onPlot(gd) {
    fitDots(gd);
    var k = sig(gd);
    if (k === gd.__cbmSig) return;       // same data (a resize or a theme repaint): leave it alone
    gd.__cbmSig = k;
    gd.setAttribute("data-cbm", "wait");
    if (gd.__cbmVisible) requestAnimationFrame(function () { playPlot(gd); });
  }

  function anim(el, frames, opts) {
    try { return el.animate(frames, Object.assign({ fill: "backwards" }, opts)); } catch (err) { return null; }
  }

  // on a phone a minimap is less than half its computer size, but its dots were drawn just as big and ran into one blot:
  // they shrink with the map (a tap still finds them: the chart looks for the nearest dot, not the drawn one). On any
  // other chart only the dots with initials in them do, so players close together can both be read
  function fitDots(gd) {
    if (window.innerWidth > 640) return;
    var k = gd.querySelector(".imagelayer image") ? Math.max(.58, Math.min(1, gd.clientWidth / 580)) : 1;
    gd.querySelectorAll(".cartesianlayer .scatterlayer .trace").forEach(function (g) {
      var words = g.querySelectorAll(".text text"), q = words.length ? .74 : k;   // dots with initials in them stay readable
      g.querySelectorAll(".points path").forEach(function (p) {
        var t = p.getAttribute("transform") || "";
        if (t && t.indexOf("scale(") < 0) p.setAttribute("transform", t + " scale(" + q.toFixed(2) + ")");
        p.__k = q;
      });
      if (g.querySelector(".points path")) words.forEach(function (t) { if (!t.__k) { t.__k = 1; t.style.fontSize = (parseFloat(getComputedStyle(t).fontSize) * .84).toFixed(1) + "px"; } });
    });
  }

  function playPlot(gd) {
    gd.removeAttribute("data-cbm");
    var ease = "cubic-bezier(.16,.8,.2,1)";
    // lines draw in, left to right
    gd.querySelectorAll(".scatterlayer .trace path.js-line").forEach(function (p, i) {
      var len = 0;
      try { len = p.getTotalLength(); } catch (err) {}
      if (!len) return;
      var dash = getComputedStyle(p).strokeDasharray;
      if (dash && dash !== "none") {     // dashed lines keep their dashes and fade in instead
        anim(p, [{ opacity: 0 }, { opacity: 1 }], { duration: 900, delay: 150 + i * 60, easing: "ease" });
        return;
      }
      anim(p, [{ strokeDasharray: len + " " + len, strokeDashoffset: len },
               { strokeDasharray: len + " " + len, strokeDashoffset: 0 }],
           { duration: 1800, delay: i * 60, easing: "cubic-bezier(.3,.6,.2,1)" });
    });
    // filled areas fade in under their lines
    gd.querySelectorAll(".scatterlayer .trace path.js-fill").forEach(function (p) {
      anim(p, [{ opacity: 0 }, { opacity: 1 }], { duration: 900, delay: 400, easing: "ease" });
    });
    // dots pop in, one after another
    var pts = gd.querySelectorAll(".cartesianlayer .scatterlayer .trace .points path");
    var n = pts.length;
    // Plotly places each dot with its own translate(x,y). An animated transform replaces that, so the move is kept in
    // every frame; without it the dots start in the chart's top-left corner and jump into place.
    function placed(el) {
      var m = /translate\(\s*([-\d.e]+)[ ,]+([-\d.e]+)\s*\)/.exec(el.getAttribute("transform") || "");
      return m ? "translate(" + m[1] + "px," + m[2] + "px) " : "";
    }
    pts.forEach(function (p, i) {
      var at = placed(p);
      p.style.transformBox = "fill-box"; p.style.transformOrigin = "center";   // each dot is drawn around its own 0,0
      var see = getComputedStyle(p).opacity;                                   // a see-through dot stays see-through as it lands
      anim(p, [{ transform: at + "scale(0)", opacity: 0 }, { transform: at + "scale(" + (p.__k || 1) + ")", opacity: see }],
           { duration: 700, delay: 200 + Math.min(1000 * i / Math.max(n, 1), 1000), easing: "cubic-bezier(.2,1.4,.4,1)" });
    });
    // the initials written on the dots fade in once their dot has landed
    gd.querySelectorAll(".cartesianlayer .scatterlayer .trace .text text").forEach(function (t, i, all) {
      anim(t, [{ opacity: 0 }, { opacity: 1 }],
           { duration: 400, delay: 500 + Math.min(1000 * i / Math.max(all.length, 1), 1000), easing: "ease" });
    });
    // bars grow from the zero line
    var horiz = {};
    (gd._fullData || []).forEach(function (t) { if (t.type === "bar") horiz[t.index] = t.orientation === "h"; });
    gd.querySelectorAll(".barlayer .trace").forEach(function (tr, ti) {
      var h = false;
      try { h = !!horiz[tr.__data__[0].trace.index]; } catch (err) {}
      tr.querySelectorAll(".point path").forEach(function (p, i) {
        var neg = false;
        try { neg = (p.parentNode.__data__ || p.__data__).s < 0; } catch (err) {}
        p.style.transformBox = "fill-box";
        p.style.transformOrigin = h ? (neg ? "right center" : "left center") : (neg ? "center top" : "center bottom");
        anim(p, [{ transform: h ? "scaleX(0)" : "scaleY(0)" }, { transform: "none" }],
             { duration: 1200, delay: Math.min(i * 40, 800), easing: ease });
      });
    });
    // radar shapes unfold from the middle
    gd.querySelectorAll(".polarlayer .polar").forEach(function (pl) {
      var bg = pl.querySelector(".bglayer path, .bg path") || pl;
      var svg = gd.querySelector("svg.main-svg");
      if (!svg) return;
      var a = bg.getBoundingClientRect(), o = svg.getBoundingClientRect();
      var cx = a.left - o.left + a.width / 2, cy = a.top - o.top + a.height / 2;
      gd.querySelectorAll(".polarlayer .trace").forEach(function (tr) {
        tr.style.transformBox = "view-box"; tr.style.transformOrigin = cx + "px " + cy + "px";
        anim(tr, [{ transform: "scale(0) rotate(-25deg)", opacity: 0 }, { transform: "none", opacity: 1 }],
             { duration: 1300, delay: 200, easing: ease });
      });
    });
    // heat grids and shaded bands fade in
    gd.querySelectorAll(".heatmaplayer, .shapelayer").forEach(function (el) {
      anim(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 1000, easing: "ease" });
    });
    // anything else drawn as a trace (box plots and such) fades in
    gd.querySelectorAll(".boxlayer .trace, .violinlayer .trace").forEach(function (el) {
      anim(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 900, easing: "ease" });
    });
  }

  function hook(gd) {
    if (gd.__cbmHooked) return;
    if (typeof gd.on !== "function" || !gd._fullLayout) return;   // not drawn yet; the next scan picks it up
    gd.__cbmHooked = true;
    plotSeen.observe(gd);
    gd.on("plotly_afterplot", function () { onPlot(gd); });
    onPlot(gd);
  }

  /* ---------- watching the page ---------- */
  var pending = new Set(), queued = false;
  function flush() {
    queued = false;
    pending.forEach(arm);
    pending.clear();
    D.querySelectorAll(".js-plotly-plot").forEach(hook);
  }
  function queue(b) { if (b) pending.add(b); if (!queued) { queued = true; requestAnimationFrame(flush); } }

  new MutationObserver(function (recs) {
    recs.forEach(function (r) {
      var t = r.target.nodeType === 1 ? r.target : r.target.parentElement;
      if (!t) return;
      if (r.type === "attributes" && t.classList && t.classList.contains("cb")) return;   // our own class changes
      if (t.closest && t.closest(".cbh-f, .cbh-n, .cbh-sort, .cbh-ser, .cbh-cap, .pl-pick")) return;   // the Home page's live figures write their own words many times a second, and the Players page's open map changes with every pick: not a new figure
      if (t.closest && t.closest(".js-plotly-plot")) { queue(null); return; }
      if (r.type === "childList") {
        r.addedNodes.forEach(function (nd) {
          if (nd.nodeType !== 1) return;
          if (nd.classList.contains("cb")) queue(nd);
          nd.querySelectorAll && nd.querySelectorAll(".cb").forEach(queue);
          if (nd.querySelector && nd.querySelector(".js-plotly-plot")) queue(null);
        });
      }
      var b = t.closest && t.closest(".cb");
      if (b && !(r.type === "attributes" && t.closest(".cb-tip"))) queue(b);
    });
  }).observe(D.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["style", "class"] });

  D.querySelectorAll(".cb").forEach(queue);
  setInterval(function () { D.querySelectorAll(".js-plotly-plot").forEach(hook); }, 1200);
})();

/* CB League tooltips: on a computer, the hovered box is copied into one floating box on the page itself, next to the
   pointer (above it and to the right, flipping to stay on screen). Living outside every table and scroll box, it can't be
   clipped by them. Phones keep the bar pinned to the bottom of the screen. */
(function () {
  if (window.__cbTips) return;
  window.__cbTips = true;
  var D = document, H = D.documentElement, fl = null;
  var mq = window.matchMedia ? matchMedia("(hover: hover) and (min-width: 641px)") : null;
  function box() {
    if (!fl || !fl.isConnected) { fl = D.createElement("div"); fl.className = "cb-tip cb-tip-float"; fl.setAttribute("aria-hidden", "true"); D.body.appendChild(fl); }
    return fl;
  }
  function hide() { if (fl) { fl.classList.remove("on"); fl._src = null; } H.classList.remove("cb-floating"); }
  function place(f, x, y) {
    var w = f.offsetWidth, h = f.offsetHeight, vw = window.innerWidth, vh = window.innerHeight;
    var left = x + 14, top = y - h - 14;
    if (left + w > vw - 8) left = x - w - 14;
    if (left < 8) left = 8;
    if (top < 8) top = y + 20;
    if (top + h > vh - 8) top = Math.max(8, vh - h - 8);
    f.style.left = left + "px"; f.style.top = top + "px";
  }
  D.addEventListener("mousemove", function (e) {
    if (mq && !mq.matches) { hide(); return; }
    var tap = e.target && e.target.closest ? e.target.closest(".cb-tap") : null;
    var tip = tap ? tap.querySelector(".cb-tip") : null;
    if (!tip || !tip.innerHTML.trim()) { hide(); return; }
    var f = box();
    if (f._src !== tip) { f.innerHTML = tip.innerHTML; f._src = tip; }
    f.classList.add("on"); H.classList.add("cb-floating");
    place(f, e.clientX, e.clientY);
  }, { passive: true });
  D.addEventListener("scroll", hide, { passive: true, capture: true });
  D.addEventListener("mouseleave", hide);
})();

/* CB League charts and fingers. A chart takes hold of any touch that starts on it (to drag a zoom box), so on a phone the
   page couldn't be scrolled from a chart or a minimap. The touch is kept from the chart, and the page scrolls as usual.
   A tap still shows the numbers of the dot or line under it: the browser turns it into mouse events, and if those leave
   nothing showing (they can end with the "mouse" leaving the chart), the chart is told once more where the finger was. */
(function () {
  if (window.__cbTouch) return;
  window.__cbTouch = true;
  var at = null;
  document.addEventListener("touchstart", function (e) {
    at = null;
    if (!e.target || !e.target.closest || !e.target.closest(".js-plotly-plot")) return;
    e.stopPropagation();
    if (e.touches.length === 1) at = { el: e.target, x: e.touches[0].clientX, y: e.touches[0].clientY };
  }, { passive: true, capture: true });
  document.addEventListener("touchmove", function (e) {
    if (at && (e.touches.length > 1 || Math.abs(e.touches[0].clientX - at.x) + Math.abs(e.touches[0].clientY - at.y) > 12)) at = null;
  }, { passive: true, capture: true });
  document.addEventListener("touchend", function () {
    var t = at; at = null;
    if (!t) return;
    [90, 380].forEach(function (ms) {
      setTimeout(function () {
        var plot = t.el.isConnected && t.el.closest(".js-plotly-plot"), shown = plot && plot.querySelector(".hoverlayer");
        if (!shown || shown.childNodes.length) return;
        t.el.dispatchEvent(new MouseEvent("mousemove", { clientX: t.x, clientY: t.y, bubbles: true, view: window }));
      }, ms);
    });
  }, { passive: true, capture: true });
  // and whether the page has been scrolled at all, for the phone's top bar (styles.py)
  document.addEventListener("scroll", function (e) {
    var t = e.target;
    if (t && t.getAttribute && t.getAttribute("data-testid") === "stMain") document.documentElement.classList.toggle("cb-scrolled", t.scrollTop > 6);
  }, { passive: true, capture: true });
})();

/* CB League background embers and light. The page arrives with fixed starting embers (styles.py), which stay put if this
   doesn't run. Here each ember gets a life of its own: it starts at a random spot near the warm parts of the painting
   (close to one of the starting points), with its own size, brightness and flicker, drifts on a gentle curved path like
   something carried on warm air, burns out, and a new one starts somewhere else. The light that runs along the painted
   spokes picks a random spoke each time and waits a random while before the next. Nothing runs with "reduce motion" on. */
(function () {
  if (window.__cbEmbers) return;
  window.__cbEmbers = true;
  var D = document;
  if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!Element.prototype.animate) return;
  function rnd(a, b) { return a + Math.random() * (b - a); }
  function pick(a) { return a[Math.floor(Math.random() * a.length)]; }
  function gauss() { return (Math.random() + Math.random() + Math.random() - 1.5) / 1.5; }   // roughly -1..1, mostly near 0
  function shown(el) { return el.isConnected && el.offsetWidth > 0 && !D.hidden; }

  function ember(sh, seeds, first) {
    if (!sh.isConnected) return;
    if (!shown(sh)) { setTimeout(function () { ember(sh, seeds, first); }, 2000); return; }
    var s = pick(seeds), phone = sh.classList.contains("cb-ph");
    var x = s.x + gauss() * .05, y = s.y + gauss() * .06;
    if (!phone && x < .15) x = .15 + Math.random() * .05;        // keep clear of the sidebar
    x = Math.min(.99, Math.max(.01, x)); y = Math.min(.98, Math.max(.02, y));
    var dim = Math.random() < .55, size = rnd(1.9, 3.5);
    var e = D.createElement("i");
    e.className = "emb live" + (dim ? " dim" : "");
    e.style.cssText = "left:calc(var(--W) * " + x.toFixed(4) + "); top:calc(var(--H) * " + y.toFixed(4) + "); --c:" + pick(seeds).c + "; --s:" + size.toFixed(1) + "px";
    sh.appendChild(e);
    var life = rnd(7, 18) * 1000, drifts = Math.random() < .6;
    var rise = drifts ? rnd(25, 110) : rnd(0, 8), wind = drifts ? rnd(-30, 30) : rnd(-3, 3);
    var wob = rnd(2, 9), wf = rnd(1, 2.5), ph = rnd(0, 6.28);
    var lo = dim ? .18 : .32, hi = dim ? .66 : 1, N = 14, k = [];
    for (var i = 0; i <= N; i++) {
      var t = i / N, fade = Math.min(1, t / .14, (1 - t) / .2);  // glow up, flicker, burn out
      var o = (lo + Math.random() * (hi - lo)) * Math.max(0, fade);
      var bend = t * t * wind + Math.sin(t * 6.28 * wf + ph) * wob * t;   // the drift leans more the higher it gets
      k.push({ offset: t, opacity: +o.toFixed(3), transform: "translate(" + bend.toFixed(1) + "px," + (-rise * t).toFixed(1) + "px)" });
    }
    var a = e.animate(k, { duration: life, easing: "ease-in-out", fill: "both" });
    if (first) a.currentTime = Math.random() * life * .85;          // on arrival the sky is already alight, not all starting at once
    a.onfinish = function () { e.remove(); setTimeout(function () { ember(sh, seeds, false); }, rnd(200, 2600)); };
  }

  function sweep(sh, spans, last) {
    if (!sh.isConnected) return;
    var wait = function (ms, l) { setTimeout(function () { sweep(sh, spans, l); }, ms); };
    if (!shown(sh)) { wait(2000, last); return; }
    var sp = spans.length > 1 ? pick(spans.filter(function (q) { return q !== last; })) : spans[0];
    var b = sp.querySelector("b"), len = sp.offsetWidth, bw = b.offsetWidth || 140, rare = sp.classList.contains("rare");
    var peak = rare ? .6 : rnd(.75, 1);
    b.animate([{ transform: "translateX(" + -bw + "px)", opacity: 0 }, { opacity: peak, offset: .16 },
               { opacity: peak * .8, offset: .7 }, { transform: "translateX(" + len + "px)", opacity: 0 }],
              { duration: rnd(rare ? 1500 : 2200, rare ? 2400 : 4200), easing: "cubic-bezier(.45,0,.4,1)" })
     .onfinish = function () { wait(rnd(900, 5500), sp); };
  }

  function start(sh) {
    if (sh.__cbLive) return;
    var seeds = [];
    sh.querySelectorAll(":scope > i.emb[data-x]").forEach(function (i) {
      seeds.push({ x: +i.getAttribute("data-x"), y: +i.getAttribute("data-y"), c: i.style.getPropertyValue("--c").trim() });
    });
    if (!seeds.length) return;
    sh.__cbLive = true;
    sh.classList.add("cb-live");
    for (var n = 0; n < seeds.length; n++) ember(sh, seeds, true);
    var spans = [].slice.call(sh.querySelectorAll(":scope > .sweep"));
    if (spans.length) setTimeout(function () { sweep(sh, spans, null); }, rnd(600, 2500));
  }
  function scan() { D.querySelectorAll(D.getElementById("cb-keep-air") ? "[data-testid=stMain] > .cb-shim" : ".cb-shim").forEach(start); }   // (keep.js holds the ones that stay)
  scan();
  setInterval(scan, 1500);       // a theme switch brings a new layer
})();
