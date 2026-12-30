/* CB League: the Glossary's search box. Added to the page once, by the Glossary (page.py).
   Typing leaves only the terms that match: by name first (or by what else people call it: data-w), with a button for the ones that only mention it.
   The page is drawn by Streamlit, so nothing here changes its words or adds to them: a term that's out gets data-off, and what matched is lit with the
   browser's own highlighter. After a redraw (another season) the same search is put back. */
(function () {
  if (window.__cbGloss) return;
  window.__cbGloss = true;
  var D = document, all = false, last = "", due = 0, roll = 0;
  function box() { return D.querySelector(".cbgf"); }
  function plain(t) { return (t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[\u2019']/g, "").replace(/[\u2013\u2014\u2212-]/g, " ").replace(/\s+/g, " ").trim(); }
  function off(e, no) { if (no) { if (!e.hasAttribute("data-off")) e.setAttribute("data-off", ""); } else if (e.hasAttribute("data-off")) e.removeAttribute("data-off"); }
  function say(e, t) { if (e && e.textContent !== t) e.textContent = t; }
  // every word typed starts a word in the text ("deaths tr" finds Deaths Traded; "ate" doesn't find Rotate)
  function has(text, words) {
    var t = " " + text, one = function (w) { return t.indexOf(" " + w) >= 0 || t.indexOf("(" + w) >= 0 || t.indexOf("/" + w) >= 0; };
    return words.every(function (w) { var two = w.split("/"); return one(w) || two.length > 1 && two.every(function (x) { return x.length > 2 && one(x); }); });      // (over/under is two words, k/d is one)
  }
  function light(words, on) {
    if (!window.CSS || !CSS.highlights || !window.Highlight) return;
    CSS.highlights.delete("cbgf"); if (!words.length) return;
    var h = new Highlight(), n = 0;
    on.forEach(function (e) {
      var w = D.createTreeWalker(e, NodeFilter.SHOW_TEXT), t;
      while ((t = w.nextNode()) && n < 900) {
        var s = t.nodeValue.toLowerCase();
        words.forEach(function (q) { for (var i = s.indexOf(q); i >= 0; i = s.indexOf(q, i + q.length)) if (i === 0 || /[^a-z0-9]/.test(s[i - 1])) { var r = new Range(); r.setStart(t, i); r.setEnd(t, i + q.length); h.add(r); n++; } });
      }
    });
    CSS.highlights.set("cbgf", h);
  }
  function look(moved) {
    var f = box(); if (!f) return;
    var i = f.querySelector("input"), q = plain(i.value), words = q ? q.split(" ") : [], T = [].slice.call(D.querySelectorAll(".cb-term"));
    if (q !== last) { all = false; last = q; }
    f.classList.toggle("typed", !!q); D.documentElement.classList.toggle("cbgf-on", !!q);
    var named = [], told = [];
    T.forEach(function (e) {
      if (!e.__name || e.__of !== e.firstElementChild) { e.__of = e.firstElementChild; e.__name = plain(e.firstElementChild.innerText + " " + (e.getAttribute("data-w") || "")); e.__all = e.__name + " " + plain(e.textContent); }
      if (q && has(e.__name, words)) named.push(e); else if (q && has(e.__all, words)) told.push(e);
    });
    var show = !q ? T : all || !named.length ? named.concat(told) : named, mar = D.getElementById("mar"), wide = !q || has(plain(mar && mar.getAttribute("data-w")), words);
    T.forEach(function (e) { off(e, show.indexOf(e) < 0); });
    if (mar) off(mar, !wide);
    D.querySelectorAll(".cbg-set").forEach(function (s) { off(s, !!q && !s.querySelector(".cb-term:not([data-off])")); });
    var film = D.getElementById("film"); if (film) off(film, !!q && !show.some(function (e) { return e.closest("[data-film]"); }));
    say(f.querySelector("em"), q ? show.length + (wide ? 1 : 0) + " Found" : T.length + " Terms");
    var m = D.querySelector(".cbgf-m"), rest = named.length ? told.length : 0;
    if (m) { m.hidden = !q || !rest; say(m, all ? "Only by Name" : rest + " More Mention" + (rest === 1 ? "s It" : " It")); }
    var none = D.querySelector(".cbgf-n"); if (none) none.hidden = !q || show.length > 0 || wide;
    light(words, q ? show : []);
    if (moved && q) {                                      // typed from further down the page: back up to where the answers start
      var M = D.querySelector("[data-testid=stMain]"), top = D.querySelector(".cbgf-top"); if (!M || !top) return;
      var y = top.getBoundingClientRect().top - M.getBoundingClientRect().top; if (y < 60) M.scrollTop += y - (innerWidth > 768 ? 70 : 126);
    }
  }
  function on(e) { return e.target && e.target.closest && e.target.closest(".cbgf"); }
  D.addEventListener("input", function (e) { if (on(e)) look(true); });
  D.addEventListener("click", function (e) {
    if (e.target.closest && e.target.closest(".cbgf-m")) { all = !all; look(true); return; }
    var f = on(e); if (!f) return;
    var i = f.querySelector("input"); if (e.target.closest(".cbf-x")) { i.value = ""; look(false); }
    i.focus();
  });
  D.addEventListener("keydown", function (e) {
    var f = on(e);
    if (f && e.key === "Escape") { var i = f.querySelector("input"); if (i.value) { i.value = ""; look(false); } else i.blur(); }
    else if (f && e.key === "Enter") f.querySelector("input").blur();                 // (a phone's keyboard goes away, and the answers have the screen)
  });
  // held at the top: what scrolls by doesn't show above it
  D.addEventListener("scroll", function () {
    if (roll) return; roll = requestAnimationFrame(function () {
      roll = 0; var f = box(), M = f && D.querySelector("[data-testid=stMain]"), e = f && f.closest("[data-testid=stElementContainer]"); if (!M || !e) return;
      f.classList.toggle("stuck", M.scrollTop > 0 && e.getBoundingClientRect().top <= parseFloat(getComputedStyle(e).top) + M.getBoundingClientRect().top + 1);
    });
  }, true);
  // off the page, or a season picked: the marks go, or go back on
  new MutationObserver(function () { if (due) return; due = requestAnimationFrame(function () { due = 0; if (box()) look(false); else if (last || D.documentElement.classList.contains("cbgf-on")) { last = ""; all = false; D.documentElement.classList.remove("cbgf-on"); light([], []); } }); })
    .observe(D.getElementById("root") || D.body, { childList: true, subtree: true });
  look(false);
})();
