/* CB League: Oreo, the league cat, lying on the league's name at the top of the menu. Added to the page once by page.py.
   He's in the menu's own header (and in the bar at the top of a phone), outside what Streamlit redraws, so he doesn't start over when the page
   changes. His eyes follow the mouse; between one and six in the morning he sleeps. Nothing moves while the tab is hidden, the menu is
   closed, or the reader has asked for less motion. Drawn from his photo (static/art/cat.webp): the ear cut on a slant, the white bib, toes and
   tail tip, the wide-set eyes. */
(function (W) {
  "use strict";
  if (W.__cbLogoUp) return; W.__cbLogoUp = true;
  var D = W.document;
  function q(e, s) { return e.querySelector(s); }
  function all(e, s) { return [].slice.call(e.querySelectorAll(s)); }

  var CAT = "<svg xmlns='http://www.w3.org/2000/svg' width='108' height='46' viewBox='0 0 108 46' aria-hidden='true'>"
    + "<path class='tr'/><path class='tl'/><path class='tt'/>"
    // lying on his front: his back, his far leg
    + "<path class='fur' d='M47 41.5V26C50 21 55 19.7 61 20C71.5 20.6 80 27 80.6 38Q80.7 41.5 77.5 41.5Z'/>"
    + "<path class='seam' d='M64.5 41C62.5 35 66 30.5 72.5 30.5'/>"
    + "<path class='bib' d='M26.5 33H47L44.3 41.2H29.2Z'/>"
    // front legs, only the toes white
    + "<g class='leg'><path class='fur' d='M21.7 33.5Q22.4 30 26 30.3Q30.6 30.7 30.7 35.5V40.3Q30.7 43.8 26.6 43.8Q22.3 43.8 22.3 40.3Z'/><path class='toe' d='M22.4 40.6Q26.5 38.9 30.7 40.6Q30.6 43.8 26.6 43.8Q22.5 43.8 22.4 40.6Z'/><path class='gap' d='M25.2 41.7V43.3M27.9 41.7V43.3'/></g>"
    + "<g class='leg'><path class='fur' d='M52.7 33.5Q52 30 48.4 30.3Q43.8 30.7 43.7 35.5V40.3Q43.7 43.8 47.8 43.8Q52.1 43.8 52.1 40.3Z'/><path class='toe' d='M43.7 40.6Q47.9 38.9 52 40.6Q51.9 43.8 47.8 43.8Q43.8 43.8 43.7 40.6Z'/><path class='gap' d='M46.5 41.7V43.3M49.2 41.7V43.3'/></g>"
    + "<g class='hd'>"
    + "<g class='er'><path class='fur' d='M24.6 21L22.5 7.7Q22.4 6.8 23.2 6.3L25.2 5Q26 4.5 26.6 5.2L34 12.5Z'/><path class='in' d='M25.5 16.8L24 8.6L26 7.2L31.2 12.8Z'/><path class='hr' d='M25.7 15.4L28.4 10.8M26.9 15.8L29.8 12M25.1 13.2L26.7 9'/></g>"
    + "<path class='fur' d='M44 14L52.5 7.3Q53.7 6.5 53.9 8L52.2 21.5Z'/><path class='in' d='M46.7 14.6L52 9.9L50.9 18Z'/><path class='hr' d='M50.6 16.4L48.7 13.3M49.7 16.9L47.4 14.5M51 14.2L50.2 11.8'/>"
    + "<path class='fur' d='M23.6 21.5C23.9 15.5 29.5 11.3 38 11.3C46.6 11.3 52.5 15.6 52.8 21.9C53 27.6 49.5 31.5 45.2 33.7C43.2 35.7 40.5 36.5 38 36.5C35.5 36.5 32.7 35.6 30.8 33.6C26.6 31.4 23.3 27.3 23.6 21.5Z'/>"
    + "<path class='shn' d='M36.3 23.3Q38 21.9 39.8 23.3'/>"
    + "<g class='ey'><g transform='rotate(7 31 22)'><ellipse class='ir' cx='31' cy='22' rx='3.4' ry='2.9'/><ellipse class='pu' cx='31' cy='22' rx='.95' ry='2.3'/><circle class='gl' cx='31.9' cy='20.9' r='.62'/></g>"
    + "<g transform='rotate(-7 45 22)'><ellipse class='ir' cx='45' cy='22' rx='3.4' ry='2.9'/><ellipse class='pu' cx='45' cy='22' rx='.95' ry='2.3'/><circle class='gl' cx='45.9' cy='20.9' r='.62'/></g></g>"
    + "<path class='lid' d='M27.9 22.4Q31 24.7 34.1 22.7M41.9 22.7Q45 24.7 48.1 22.4'/>"
    + "<path class='no' d='M35.9 26.6Q38 25.7 40.1 26.6Q39.9 28.3 38 29.1Q36.1 28.3 35.9 26.6Z'/><path class='mo' d='M38 29.1V30.5M35.3 31.2Q37.3 32 38 30.5Q38.7 32 40.7 31.2'/>"
    + "<path class='wu' d='M32.5 28.6Q24 26 15.5 28.5M32.5 29.5Q24 28.5 16.2 33.2M33 30.4Q26.5 31 20.5 37M43.5 28.6Q52 26 60.5 28.5M43.5 29.5Q52 28.5 59.8 33.2M43 30.4Q49.5 31 55.5 37'/><path class='wh' d='M32.5 28.6Q24 26 15.5 28.5M32.5 29.5Q24 28.5 16.2 33.2M33 30.4Q26.5 31 20.5 37M43.5 28.6Q52 26 60.5 28.5M43.5 29.5Q52 28.5 59.8 33.2M43 30.4Q49.5 31 55.5 37'/>"
    + "</g><g class='zz'><text x='57' y='13'>z</text><text x='62.5' y='8'>z</text></g></svg>";

  function oreo(el) {
    el.innerHTML = CAT + "<span class='nm'>CB League</span>";
    var pu = all(el, ".pu"), gl = all(el, ".gl"), hd = q(el, ".hd"), ey = q(el, ".ey"), er = q(el, ".er"), tl = q(el, ".tl"), tt = q(el, ".tt"), tr = q(el, ".tr");
    var T = 0, tx = 0, ty = 0, cx = 0, cy = 0, shut = 2.5, slow = 0, flick = 0, wide = 0, twitch = 5, seen = 9, sleep = false;
    function night() { var h = new Date().getHours(); return h >= 1 && h < 6; }
    return {
      frame: function (dt) {
        T += dt; seen += dt; var k = Math.min(1, dt * 9);
        if (seen > 6) { tx = Math.sin(T * .55) * .5; ty = -.1; }                                    // nothing's moving: he looks around
        cx += (tx - cx) * k; cy += (ty - cy) * k; if (flick > 0) flick -= dt; wide += ((flick > 0 ? 1 : 0) - wide) * k;
        var z = night() && seen > 6 && flick <= 0; if (z !== sleep) { sleep = z; el.classList.toggle("zzz", z); }
        // a blink now and then; petted (clicked), a slow one, which is how a cat says he likes you
        shut -= dt; var open = shut < .16 ? Math.abs(shut - .08) / .08 : 1; if (shut <= 0) shut = Math.random() < .2 ? .3 : 2.5 + Math.random() * 4;
        if (slow > 0) { slow -= dt; var u = 1.5 - slow; open = u < .5 ? 1 - u / .5 : u < .8 ? 0 : (u - .8) / .7; }
        open = Math.max(.05, open);
        ey.setAttribute("transform", "translate(0 " + (22 * (1 - open)).toFixed(2) + ") scale(1 " + open.toFixed(3) + ")");
        var p = "translate(" + (cx * 1.75).toFixed(2) + " " + (cy * .7).toFixed(2) + ")";
        pu.forEach(function (e) { e.setAttribute("transform", p); e.setAttribute("rx", (.95 + wide * 1.05).toFixed(2)); });
        gl.forEach(function (e) { e.setAttribute("transform", "translate(" + (cx * .8).toFixed(2) + " " + (cy * .4).toFixed(2) + ")"); });
        hd.setAttribute("transform", "translate(" + (cx * 1.1).toFixed(2) + " " + (cy * .7 + (sleep ? 1.6 + Math.sin(T * 1.3) * .35 : 0)).toFixed(2) + ") rotate(" + (cx * 2.5).toFixed(2) + " 38 32)");
        twitch -= dt; if (twitch < -.35) twitch = 5 + Math.random() * 7;                                // the cut ear twitches
        er.setAttribute("transform", twitch < 0 && !sleep ? "rotate(" + (-9 * Math.abs(Math.sin(twitch * 18))).toFixed(1) + " 29 17)" : "");
        // the tail: up, and over at the end
        var f = flick > 0, w = T * (f ? 7 : 1.4), a = (sleep ? .2 : 1) * (f ? 5 : 2.6), s = Math.sin(w) * a, s2 = Math.sin(w - .9) * a * 1.25;
        var d = "M77.5 38.5C" + (87 + s * .2).toFixed(1) + " 38.5 " + (84 + s).toFixed(1) + " 24 " + (84.5 + s).toFixed(1) + " 17.5C" + (85 + s).toFixed(1) + " 9.5 " + (94 + s2).toFixed(1) + " 8 " + (96 + s2).toFixed(1) + " " + (15.5 + Math.abs(s2) * .25).toFixed(1);
        tr.setAttribute("d", d); tl.setAttribute("d", d); tt.setAttribute("d", d); var L = tl.getTotalLength(); tt.style.strokeDasharray = "2.2 300"; tt.style.strokeDashoffset = -(L - 1.6);
      },
      move: function (x, y, r) { var dx = x - (r.left + 21), dy = y - (r.top + 16), n = Math.hypot(dx, dy) || 1, f = Math.min(1, n / 70); tx = dx / n * f; ty = dy / n * f; seen = 0; },
      poke: function () { slow = 1.5; flick = 1.5; seen = 0; }
    };
  }
  /* ---- putting him up, and keeping him going ---- */
  var CSS = `
.cbl{contain:layout style;position:relative;width:104px;height:55px;color:var(--i);user-select:none;-webkit-user-select:none;cursor:default}
.cbl svg{position:absolute;left:-13px;top:-4px;width:97.2px;height:41.4px;overflow:visible;display:block}
.cbl .nm{position:absolute;left:0;bottom:0;font-family:"Hanken Grotesk",sans-serif;font-size:15px;line-height:15px;font-weight:500;letter-spacing:.1px;white-space:nowrap}
.cbl .fur{fill:var(--fur);stroke:var(--rim);stroke-width:var(--rw);stroke-linejoin:round;paint-order:stroke}
.cbl .tl,.cbl .tt{fill:none;stroke:var(--fur);stroke-width:4.4;stroke-linecap:round} .cbl .tt{stroke:var(--w);stroke-width:4} .cbl .tr{fill:none;stroke:var(--rim);stroke-width:var(--tw);stroke-linecap:round}
.cbl .bib,.cbl .toe{fill:var(--w)} .cbl .gap{stroke:#5b6068;stroke-width:.55;stroke-linecap:round;fill:none} .cbl .seam{fill:none;stroke:var(--sheen);stroke-width:.8;stroke-linecap:round}
.cbl .in{fill:var(--ear)} .cbl .hr{fill:none;stroke:var(--earh);stroke-width:.5;stroke-linecap:round} .cbl .shn{fill:none;stroke:var(--sheen);stroke-width:.7;stroke-linecap:round}
.cbl .ir{fill:var(--y)} .cbl .pu{fill:#07080a} .cbl .gl{fill:#fff;opacity:.9} .cbl .no{fill:var(--nose)} .cbl .mo{fill:none;stroke:var(--nose);stroke-width:.65;stroke-linecap:round}
.cbl .wu{fill:none;stroke:var(--wu);stroke-width:1.1;stroke-linecap:round} .cbl .wh{fill:none;stroke:#F4F6F7;stroke-width:.5;stroke-linecap:round} .cbl .lid{fill:none;stroke:var(--nose);stroke-width:.9;stroke-linecap:round;opacity:0} .cbl.zzz .ey{opacity:0} .cbl.zzz .lid{opacity:1}
.cbl .zz{opacity:0;fill:var(--i);font:600 7px "Hanken Grotesk",sans-serif} .cbl.zzz .zz{opacity:.7}
/* in the menu's header, and in the bar at the top of a phone */
[data-testid="stSidebarHeader"] .cbl{margin:0 auto 0 10px} [data-testid="stHeader"] .cbl{display:none}
@media (max-width:640px){[data-testid="stHeader"] .cbl{display:block;position:absolute;left:58px;top:7px;z-index:1;transform:scale(.82);transform-origin:0 0}}
`;
  var still = W.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var SLOT = { menu: "[data-testid=stSidebarHeader]", bar: "[data-testid=stHeader]" }, up = {};
  var st = D.createElement("style"); st.id = "cb-logo-css"; st.textContent = CSS; D.head.appendChild(st);
  function hang() {
    Object.keys(SLOT).forEach(function (k) {
      var at = q(D, SLOT[k]), o = up[k]; if (!at || o && at.contains(o.el)) return;
      if (!o) { var el = D.createElement("div"); el.className = "cbl"; el.setAttribute("role", "img"); el.setAttribute("aria-label", "CB League, with Oreo the cat"); o = up[k] = oreo(el); o.el = el; o.frame(0);
        if (!still) el.addEventListener("click", o.poke); }
      if (k === "menu") at.insertBefore(o.el, at.firstChild); else at.appendChild(o.el);                  // (the same one again when Streamlit draws his place anew, so he carries on)
    });
  }
  hang(); new MutationObserver(hang).observe(D.getElementById("root") || D.body, { childList: true, subtree: true });
  if (still) return;
  var was = 0, look = 0, mouse = null;
  D.addEventListener("pointermove", function (e) { mouse = [e.clientX, e.clientY]; }, { passive: true });
  function on(o) { var r = o.el.getBoundingClientRect(); o.r = r; return o.el.isConnected && r.width > 0 && r.right > 0 && r.bottom > 0; }
  (function loop(t) {
    W.requestAnimationFrame(loop); var dt = (t - was) / 1000; if (dt < .03) return; was = t; dt = Math.min(dt, .1);          // about thirty times a second is plenty
    var see = t - look > 400; if (see) look = t;
    for (var k in up) { var o = up[k]; if (see || o.on === undefined) o.on = on(o); if (!o.on) continue;
      if (mouse) o.move(mouse[0], mouse[1], o.r);
      o.frame(dt); }
    mouse = null;
  })(0);
})(window);
