/* CB League: keeps the app dressed while a page changes. Added to the page once by page.py.
   When another page is picked, Streamlit takes the old page out, the app's own styling with it, and only then sends the new one.
   Whatever stays on screen in between (the menu, the holiday lights) would show undressed for a moment. So a copy of the styling
   waits outside Streamlit's part of the page, switched off, and is on only while the real one is missing. The browser calls
   check() after a change and before it paints, so the gap never shows. */
(function () {
  if (window.__cbKeep) return;
  window.__cbKeep = true;
  var D = document, live = {}, copy = {}, KINDS = ["base", "lights"];       // styles.py's and holiday.py's, by the mark they start with
  KINDS.slice().reverse().forEach(function (k) {
    var s = copy[k] = D.createElement("style");
    s.id = "cb-keep-" + k; s.media = "not all"; D.body.insertBefore(s, D.body.firstChild);
  });
  function is(s, k) { return s.isConnected && s.textContent.slice(0, 80).indexOf("cb-keep:" + k) >= 0; }
  function find(k) { var a = D.querySelectorAll(".stApp style"); for (var i = 0; i < a.length; i++) if (is(a[i], k)) return a[i]; return null; }
  function check() {
    KINDS.forEach(function (k) {
      var c = copy[k], l = live[k];
      if (!l || !is(l, k)) l = live[k] = find(k);
      if (l && l.textContent !== c.was) { c.textContent = c.was = l.textContent; if (k === "base") room(l.parentNode); }      // the first time, and when the theme changes
      var on = !l && c.was ? "all" : "not all";
      if (c.media !== on) c.media = on;
    });
    if (air.length && !air[0].isConnected) hang();
  }
  // The embers come with the styling, and would go out and start over with every page. One set of them is hung in
  // the main area, outside Streamlit's part of it, and stays; the ones each page brings are left hidden.
  var air = [], hide = null;
  function hang() { var m = D.querySelector("[data-testid=stMain]"); if (m) air.forEach(function (e) { m.appendChild(e); }); }
  function room(from) {
    air.forEach(function (e) { e.remove(); });
    air = [].map.call(from.querySelectorAll(".cb-shim"), function (e) {
      var c = e.cloneNode(true); c.classList.remove("cb-live"); c.querySelectorAll(".emb.live").forEach(function (i) { i.remove(); }); return c;
    });
    hang();
    if (!hide) { hide = D.createElement("style"); hide.id = "cb-keep-air"; hide.textContent = "[data-testid=stElementContainer] .cb-shim { display:none !important; }"; D.body.insertBefore(hide, D.body.firstChild); }
  }
  // the Dark Mode switch goes out with the old page too: a still copy holds its place, from the click until the new one is there.
  // (Not on a phone, where the menu slides away as a page is picked.)
  var spot = null, SIDE = ".stApp .st-key-cb_side", ghost = null;
  function drop() { if (ghost) { ghost.remove(); ghost = null; } }
  D.addEventListener("click", function (e) {
    var a = e.target && e.target.closest && e.target.closest("[data-testid=stSidebarNavLink]"), s = D.querySelector(SIDE), q = s && s.getBoundingClientRect();
    spot = a && s && window.innerWidth > 640 && q.left >= 0 ? { el: s, still: s.cloneNode(true), css: "position:fixed;z-index:1000000;pointer-events:none;left:" + q.left + "px;top:" + q.top + "px;width:" + q.width + "px" } : null;
  }, true);
  function hold() {
    if (ghost ? D.querySelector(SIDE + " label") : !spot || spot.el.isConnected) { drop(); return; }
    if (ghost || D.querySelector(SIDE + " label")) return;
    ghost = D.createElement("div"); ghost.setAttribute("aria-hidden", "true"); ghost.inert = true; ghost.style.cssText = spot.css;
    spot.still.style.setProperty("margin", "0", "important"); ghost.appendChild(spot.still); D.body.appendChild(ghost); spot = null;
    var g = ghost; setTimeout(function () { if (g === ghost) drop(); }, 6000);
  }
  // The menu opening or closing on a computer: the page has its new width and place at once (styles.py), and glides there from where it was
  var was = null, still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  function page() { return D.querySelector("[data-testid=stMainBlockContainer]"); }
  D.addEventListener("click", function (e) {
    var b = e.target && e.target.closest && e.target.closest("[data-testid=stExpandSidebarButton], [data-testid=stSidebarCollapseButton]"), p = b && page();
    was = p && window.innerWidth > 768 ? p.getBoundingClientRect().left : null;
  }, true);
  function glide() {
    var p = page(), d = p && was !== null ? was - p.getBoundingClientRect().left : 0; was = null;
    if (!d || still || !p.animate) return;
    p.animate([{ transform: "translateX(" + d + "px)" }, { transform: "none" }], { duration: 300, easing: "cubic-bezier(.3,.1,.2,1)" });
  }
  // One screen for another (a tab, a series, a map): Streamlit puts the new screen's pieces in one by one and takes out what is left of the
  // old one only when the page is through, so for a moment parts of both show. styles.screen() leaves a mark at the top of what
  // changes, saying which screen it is. When the mark changes, everything the old screen left after it goes at once, in the frame the new
  // one's first piece comes in. The block keeps its height until the page is through, so the scroll doesn't jump.
  var busy = [];
  function running() { var a = D.querySelector("[data-testid=stApp]"); return a && a.getAttribute("data-test-script-state") === "running"; }
  function fresh(m, box) {
    var a = box.querySelectorAll("[data-stale=false]");
    for (var i = a.length - 1; i >= 0; i--) if (!a[i].contains(m)) return !!(m.compareDocumentPosition(a[i]) & 4);
    return false;
  }
  function tell(d) { setTimeout(function () { D.dispatchEvent(new CustomEvent("cb-at", { detail: d })); }, 0); }
  function lift(o) { o.box.removeAttribute("data-cbsw"); o.box.style.minHeight = ""; }
  var ran = false;
  function swap() {
    var ms = D.getElementsByClassName("cb-at"), now = running();
    if (ran && !now) tell({});                                       // (motion.js's menus: the page is through)
    ran = now;
    for (var i = 0; i < ms.length; i++) {
      var m = ms[i], box = m.closest("[data-testid=stVerticalBlock]"), k = m.getAttribute("data-k"), v = m.getAttribute("data-at");
      if (!box) continue;
      var at = box.__cbAt = box.__cbAt || {};
      if (at[k] !== undefined && at[k] !== v && running() && !busy.some(function (o) { return o.box === box; })) busy.push({ box: box, m: m, on: false });
      if (at[k] !== v) tell({ k: k, v: v });
      at[k] = v;
    }
    if (!busy.length) return;
    var run = running();
    busy = busy.filter(function (o) {
      if (!run || !o.box.isConnected) { lift(o); return false; }
      if (!o.on && o.m.isConnected && fresh(o.m, o.box)) { o.on = true; o.box.style.minHeight = o.box.offsetHeight + "px"; o.box.setAttribute("data-cbsw", ""); }
      return true;
    });
  }
  var root = D.getElementById("root") || D.body;
  new MutationObserver(function () { check(); hold(); }).observe(root, { childList: true, subtree: true });
  new MutationObserver(swap).observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-at", "data-stale", "data-test-script-state"] });
  new MutationObserver(glide).observe(root, { subtree: true, attributes: true, attributeFilter: ["data-collapsed"] });
  check(); swap();
})();
