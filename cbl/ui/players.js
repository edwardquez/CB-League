/* CB League: the Players page. Which map of Every Map is open, and which mode everything is showing, are picked here, so nothing is worked
   out again on the way. The page (pages/3_Players.py) draws the bars and every mode's numbers; this opens the map that's picked under them.
   Only attributes are set on what the page drew (data-on, data-mode, aria-…), and the card is empty when it comes, so the page can redraw
   any of it (another player, another theme) and this puts the picks back. */
(function () {
  if (window.__cbPlayers) return;
  window.__cbPlayers = true;
  var D = document, S = { sig: null, sel: 0, mode: "ALL" }, calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var one = function (q) { return D.querySelector(q); }, all = function (e, q) { return [].slice.call(e.querySelectorAll(q)); };
  function put(e, k, v) { if (v === null) { if (e.hasAttribute(k)) e.removeAttribute(k); } else if (e.getAttribute(k) !== v) e.setAttribute(k, v); }
  function el(tag, cls, text) { var e = D.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function arrow(d, label) {
    var b = el("button", "pl-btn"); b.type = "button"; b.setAttribute("data-step", d); b.setAttribute("aria-label", label);
    b.innerHTML = "<svg viewBox='0 0 12 12' aria-hidden='true'><path d='" + (d < 0 ? "M10 6H2M5.4 2.6L2 6l3.4 3.4" : "M2 6h8M6.6 2.6L10 6l-3.4 3.4") + "'/></svg>";
    return b;
  }

  /* the map that's open: [picture, over it, its name, score, K-D, damage, MAR, its place among the maps with a VOD (or -1), what the button says, its id] */
  function card(box, m, many) {
    var now = JSON.stringify(m) + many;
    if (box.__pl === now && box.firstChild) return;
    box.__pl = now; box.textContent = "";
    var pic = el("span", "im"); if (m[0]) { pic.appendChild(el("img")); pic.firstChild.src = m[0]; pic.firstChild.alt = ""; }
    var tx = el("div", "tx"), nm = el("div", "nm"), st = el("div", "st"), go = el("div", "go");
    nm.appendChild(el("div", "tp", m[1])); nm.appendChild(el("div", "n", m[2])); tx.appendChild(nm);
    [[m[3], ""], [m[4], "K–D"], [m[5], "Damage"], [m[6], "MAR"]].forEach(function (q) { var s = el("span"); s.appendChild(el("b", "", q[0])); if (q[1]) s.appendChild(D.createTextNode(q[1])); st.appendChild(s); });
    tx.appendChild(st);
    if (m[7] >= 0) {                                    // (motion.js presses the page's own button for it, so the app doesn't load all over again)
      var a = el("a", "pl-btn p cbgo", m[8]); a.href = "Film_Room?map=" + encodeURIComponent(m[9]) + "&at=0"; a.target = "_self";
      a.setAttribute("data-g", "cbpr_pl"); a.setAttribute("data-n", m[7]); go.appendChild(a);
    }
    if (many) { var ar = el("div", "ar"); ar.appendChild(arrow(-1, "Previous map")); ar.appendChild(arrow(1, "Next map")); go.appendChild(ar); }
    [pic, tx, go].forEach(function (e) { box.appendChild(e); });
  }

  function apply() {
    var ch = one(".pl-ch"), md = one(".pl-md"), box = one(".pl-pick");
    if (!ch || !box) return;
    var bars = all(ch, "button[data-i]"), sig = ch.getAttribute("data-sig"), data = ch.getAttribute("data-maps");
    if (S.data !== data) { S.data = data; S.maps = JSON.parse(data); }
    if (S.sig !== sig) { S.sig = sig; S.sel = S.maps.length - 1; S.fresh = true; }
    var mode = md && md.querySelector(".pl-tabs [data-m='" + S.mode + "']") ? S.mode : "ALL";
    if (S.fresh) { S.fresh = false; S.sel = last(bars, mode); }
    S.sel = Math.max(0, Math.min(S.sel, S.maps.length - 1));
    put(ch, "data-mode", mode);
    bars.forEach(function (b, i) { var on = i === S.sel; put(b, "data-on", on ? "" : null); put(b, "aria-pressed", String(on)); put(b, "tabindex", on ? "0" : "-1"); });
    if (md) { put(md, "data-mode", mode); all(md, ".pl-tabs button").forEach(function (b) { put(b, "aria-pressed", String(b.getAttribute("data-m") === mode)); }); }
    card(box, S.maps[S.sel], bars.length > 1);
  }
  function of(b, mode) { return mode === "ALL" || b.getAttribute("data-m") === mode; }
  function last(bars, mode) { for (var i = bars.length - 1; i >= 0; i--) if (of(bars[i], mode)) return i; return bars.length - 1; }
  function now() { var c = one(".pl-ch"); return c && c.getAttribute("data-mode") || "ALL"; }
  function pick(mode, sel) {
    var bars = all(one(".pl-ch"), "button[data-i]");
    if (mode !== null) S.mode = mode;
    S.sel = sel !== null ? sel : mode === "ALL" || of(bars[S.sel], mode) ? S.sel : last(bars, mode);        // (a mode's own latest map, unless one of its maps is open)
    apply();
  }
  function step(d) {                                    // the one before or after, among the maps of the mode that's showing
    var bars = all(one(".pl-ch"), "button[data-i]"), m = now(), i = S.sel, n = bars.length;
    do i = (i + d + n) % n; while (i !== S.sel && !of(bars[i], m));
    pick(null, i);
  }
  function show(q) {                                    // bring it onto the screen if it isn't all there
    var e = one(q), r = e && e.getBoundingClientRect(), h = one("[data-testid=stHeader]"), top = innerWidth <= 768 && h ? h.getBoundingClientRect().height : 0;
    if (!r || r.top >= top && r.bottom <= innerHeight) return;
    var m = one("[data-testid=stMain]"), up = r.top - top - 14, down = r.bottom - innerHeight + 18;
    m.scrollBy({ top: r.top < top || r.height > innerHeight - top - 32 ? up : Math.min(up, down), behavior: calm ? "auto" : "smooth" });
  }

  D.addEventListener("click", function (e) {
    var t = e.target && e.target.closest ? e.target : null, b;
    if (!t) return;
    if ((b = t.closest(".pl-ch button[data-i]"))) pick(null, +b.getAttribute("data-i"));
    else if ((b = t.closest(".pl-pick [data-step]"))) { step(+b.getAttribute("data-step")); }
    else if ((b = t.closest(".pl-tabs button"))) pick(b.getAttribute("data-m"), null);
    else if ((b = t.closest(".pl-best button"))) {
      var i = b.getAttribute("data-i"), m = b.getAttribute("data-m");
      pick(m || "ALL", i ? +i : null); show(m ? ".pl-md" : ".pl-every");
    }
  });
  // the arrow keys on a bar, and a finger or a pressed mouse moved along them: with a whole season on a phone each one is a few pixels wide
  D.addEventListener("keydown", function (e) {
    var b = e.target && e.target.closest && e.target.closest(".pl-ch button[data-i]"), d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!b || !d || e.ctrlKey || e.metaKey || e.altKey) return;
    e.preventDefault(); step(d); var n = one(".pl-ch button[data-on]"); if (n) n.focus({ preventScroll: true });
  });
  var held = false;
  D.addEventListener("pointerdown", function (e) { var b = e.target && e.target.closest && e.target.closest(".pl-ch button[data-i]"); held = !!b; if (b && b.hasPointerCapture && b.hasPointerCapture(e.pointerId)) b.releasePointerCapture(e.pointerId); }, { passive: true });
  D.addEventListener("pointermove", function (e) {
    if (!held || !e.buttons) return;
    var t = D.elementFromPoint(e.clientX, e.clientY), b = t && t.closest && t.closest(".pl-ch button[data-i]");
    if (b && +b.getAttribute("data-i") !== S.sel) pick(null, +b.getAttribute("data-i"));
  }, { passive: true });
  ["pointerup", "pointercancel"].forEach(function (k) { D.addEventListener(k, function () { held = false; }, { passive: true }); });

  apply();
  new MutationObserver(apply).observe(D.getElementById("root") || D.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-sig", "data-maps"] });
})();
