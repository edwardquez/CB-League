/* The Wrapped player: draws one player's slides, moves between them and runs the soundtrack.
   A slide is a <template> (its look) and a class that extends Slide (what it does); see bo7/<player>.html.
   In a template, {{name}} is filled in from the slide's renderVals(), <sc-if value="{{x}}"> shows its contents while x is
   true, and <sc-for list="{{xs}}" as="x"> repeats them. A slide only ever redraws the parts that changed, so a video
   keeps playing while the text over it moves on. Every player's slides are in the page; one set is loaded at a time, so going
   from one player to the next never stops the music. The picture behind the slide and the rows beside it (copy a link, save a
   picture or a video, full screen) belong to the page, never to a slide. */
(() => {
  'use strict';
  const HOLE = /\{\{([\s\S]+?)\}\}/g, ONE = /^\s*\{\{([\s\S]+?)\}\}\s*$/, SVG = 'http://www.w3.org/2000/svg';
  const get = (v, path) => path.trim().split('.').reduce((o, k) => (o === undefined || o === null ? undefined : o[k]), v);
  const fill = (s, v) => s.replace(HOLE, (_, p) => { const x = get(v, p); return x === undefined || x === null ? '' : String(x); });
  const props = (s) => { const o = new Map(); s.split(';').forEach((d) => { const i = d.indexOf(':'); if (i > 0) o.set(d.slice(0, i).trim(), d.slice(i + 1).trim()); }); return o; };

  class Slide {
    constructor(p) { this.props = p || {}; this.state = {}; }
    setState(next) { if (!this.host) return; this.state = { ...this.state, ...(typeof next === 'function' ? next(this.state) : next) }; this.host.stale(); }
    componentDidMount() {}
    componentWillUnmount() {}
    renderVals() { return {}; }
  }

  // ---- a piece of template, live on the page: nodes, how to refresh them, how to let go of them
  class Block {
    constructor(tpls) { this.tpls = tpls; this.ups = []; this.offs = []; }
    build(v, into, before) { this.nodes = []; this.tpls.forEach((t) => { const n = this.make(t, v); if (n) n.forEach((x) => { into.insertBefore(x, before || null); this.nodes.push(x); }); }); return this; }
    update(v) { this.ups.forEach((f) => f(v)); }
    drop() { this.offs.forEach((f) => f()); }
    // everything between two markers belongs to an <sc-if> or <sc-for>
    clear(a, b) { while (a.nextSibling && a.nextSibling !== b) a.nextSibling.remove(); }

    make(t, v) {
      if (t.nodeType === 3) return this.text(t, v);
      if (t.nodeType !== 1) return null;
      const tag = t.localName;
      if (tag === 'sc-if' || tag === 'sc-for') return this.flow(t, v, tag === 'sc-for');
      const el = t.cloneNode(false); this.attrs(el, v);
      const kids = new Block([...t.childNodes]); kids.ups = this.ups; kids.offs = this.offs; kids.build(v, el);
      return [el];
    }

    text(t, v) {
      const s = t.nodeValue;
      if (!s.includes('{{')) return s.trim() || s.includes(' ') ? [document.createTextNode(s)] : null;
      const svg = t.parentElement && t.parentElement.namespaceURI === SVG, out = [];
      s.split(HOLE).forEach((p, i) => {
        if (!(i % 2)) { if (p) out.push(document.createTextNode(p)); return; }
        const at = document.createTextNode(''); let el = null, was;
        const put = (vals) => { const x = get(vals, p); if (x === was && el) return; was = x;
          if (x === undefined || x === null || typeof x === 'boolean') { if (el) { el.remove(); el = null; } return; }
          if (!el) { el = svg ? document.createElementNS(SVG, 'tspan') : document.createElement('span'); at.parentNode.insertBefore(el, at); } if (el.textContent !== String(x)) el.textContent = String(x); };
        const hold = svg ? document.createElementNS(SVG, 'g') : document.createDocumentFragment(); hold.appendChild(at); put(v); out.push(...hold.childNodes); this.ups.push(put); });
      return out;
    }

    attrs(el, v) {
      [...el.attributes].forEach(({ name, value }) => {
        if (name.startsWith('hint-') || name.startsWith('data-dc')) { el.removeAttribute(name); return; }
        if (!value.includes('{{')) return;
        const one = value.match(ONE), path = one && one[1];
        if (name === 'ref') { el.removeAttribute(name); const f = get(v, path); if (typeof f === 'function') { this.refs.push(() => f(el)); this.offs.push(() => f(null)); } return; }
        if (name.startsWith('on')) { el.removeAttribute(name); let f = get(v, path); const kind = name.slice(2) === 'change' ? 'input' : name.slice(2);
          el.addEventListener(kind, (e) => { if (typeof f === 'function') f(e); }); this.ups.push((n) => { f = get(n, path); }); return; }
        if (name === 'style') { let was = props(fill(value, v)); el.setAttribute('style', fill(value, v));
          this.ups.push((n) => { const now = props(fill(value, n)); now.forEach((x, k) => { if (was.get(k) !== x) el.style.setProperty(k, x); }); was.forEach((_, k) => { if (!now.has(k)) el.style.removeProperty(k); }); was = now; }); return; }
        let was = {};
        const put = (n) => { const x = path ? get(n, path) : fill(value, n); if (x === was) return; was = x;
          if (name === 'value' && 'value' in el) { if (el.value !== String(x)) el.value = String(x); if (!el.hasAttribute('value') || el.getAttribute('value').includes('{{')) el.setAttribute('value', String(x)); return; }
          if (x === undefined || x === null || (x === false && !name.startsWith('aria-'))) el.removeAttribute(name); else el.setAttribute(name, String(x)); };
        put(v); this.ups.push(put); });
      if (el.localName === 'video' || el.localName === 'audio') { if (el.hasAttribute('muted')) el.muted = true; }
    }

    flow(t, v, many) {
      const a = document.createComment(''), b = document.createComment(''), hold = document.createDocumentFragment(); hold.append(a, b);
      const path = (t.getAttribute(many ? 'list' : 'value') || '').match(ONE)[1], as = t.getAttribute('as'), kids = [...t.childNodes]; let live = [];
      const sub = (vals, i, x) => (many ? { ...vals, [as]: x, $index: i } : vals);
      const add = (vals) => { const k = new Block(kids); k.refs = this.refs; return k.build(vals, b.parentNode, b); };
      const put = (vals) => { const x = get(vals, path), list = many ? (Array.isArray(x) ? x : []) : (x ? [1] : []);
        while (live.length > list.length) { const k = live.pop(); k.drop(); k.nodes.forEach((n) => n.remove()); if (!live.length) this.clear(a, b); }
        live.forEach((k, i) => k.update(sub(vals, i, list[i]))); for (let i = live.length; i < list.length; i += 1) live.push(add(sub(vals, i, list[i]))); };
      put(v); this.ups.push(put); this.offs.push(() => live.forEach((k) => k.drop())); return [...hold.childNodes];
    }
  }
  Block.prototype.refs = [];

  // ---- one slide on the stage
  class Host {
    constructor(name, stage) { const s = SLIDES[name]; this.stage = stage; css.textContent = s.css; this.logic = new s.Logic({}); this.logic.host = this;
      this.box = document.createElement('div'); this.refs = []; Block.prototype.refs = this.refs;
      this.block = new Block(s.nodes).build(this.logic.renderVals(), this.box); stage.insertBefore(this.box, stage.lastChild); this.settle(); this.logic.componentDidMount(); }
    settle() { this.refs.splice(0).forEach((f) => f()); }
    stale() { if (this.due) return; this.due = true; queueMicrotask(() => { this.due = false; if (!this.logic.host) return; Block.prototype.refs = this.refs; this.block.update(this.logic.renderVals()); this.settle(); }); }
    drop() { this.logic.componentWillUnmount(); this.logic.host = null; this.block.drop(); this.box.querySelectorAll('video, audio').forEach((m) => { m.pause(); }); this.box.remove(); }
  }

  const SLIDES = {}, css = document.createElement('style');
  document.head.appendChild(css);

  // ---- the whole story: which slide is up, and the sound. Two songs, each one unbroken file; everything loud in a slide
  // goes through the same mixer, as quiet background
  class Story {
    constructor({ order, gain, songs }, at) {
      this.N = order; this.G = gain; this.src = songs; this.VOL = { song: .8, piano: .8, clip: 0.3, crate: 0.45 };
      this.i = 0; this.on = false; this.T = {}; this.cur = null; this.wait = [];
      this.root = document.getElementById('stage'); this.eq = document.createElement('button'); this.eq.id = 'eq'; this.eq.type = 'button'; this.eq.innerHTML = '<span></span>'.repeat(4); this.root.appendChild(this.eq);
      this.root.addEventListener('click', (e) => { const a = e.composedPath().find((n) => n.nodeType === 1 && n.localName === 'a' && (n.getAttribute('href') || '').startsWith('#')); if (!a) return;
        const i = this.N.indexOf(a.getAttribute('href').slice(1)); e.preventDefault(); if (i < 0) return; this.begin(true); this.show(i); this.scene(i); });
      this.eq.addEventListener('click', () => this.toggle());
      this.make(this.song(at)); this.look = setInterval(() => this.knock(), 200);
      document.addEventListener('visibilitychange', () => { if (!this.begun || !this.on) return; if (document.hidden) this.T[this.cur].el.pause(); else { this.wake(); this.play(this.cur); } });
      this.show(at);
    }
    show(i) { if (this.host) this.host.drop(); this.i = i; this.host = new Host(this.N[i], this.root); this.sound(); share.show();
      SLIDES[this.N[i]].next.forEach((u) => { if (seen.has(u)) return; seen.add(u); const l = document.createElement('link'); l.rel = 'prefetch'; l.href = own(u); if (CROSS) l.crossOrigin = 'anonymous'; document.head.appendChild(l); }); }
    // another player's slides, on the same songs
    swap({ order, gain }, at) { this.N = order; Object.assign(this.G, gain); this.show(at); if (this.begun) this.scene(at); }
    song(i) { return i > this.N.indexOf('Pack') ? 'piano' : 'song'; }
    sound() { const t = this.on ? 'Sound On' : 'Sound Off'; this.eq.className = this.on ? 'pm-on' : ''; this.eq.title = t; this.eq.setAttribute('aria-label', t);
      this.eq.style.color = ['Guess', 'Nights', 'Race', 'People', 'Card'].includes(this.N[this.i]) ? '#1F2F37' : '#EEF0EA'; }
    toggle() { if (!this.begun) { this.begin(true); return; } const on = !this.on; this.on = on; this.sound(); this.ramp(this.bus, on ? 1 : 0, on ? .8 : .4); if (on) { this.wake(); this.play(this.cur); } else this.later(() => { if (!this.on) this.T[this.cur].el.pause(); }, 500); }
    later(f, ms) { this.wait.push(setTimeout(f, ms)); }
    make(k) { if (!this.T[k]) { const el = new Audio(); if (CROSS) el.crossOrigin = 'anonymous'; el.preload = 'auto'; el.loop = true; el.src = this.src[k]; this.T[k] = { el }; } return this.T[k]; }
    node(v, to) { if (!this.ctx) return { v }; const g = this.ctx.createGain(); g.gain.value = v; g.connect(to); return g; }
    // smooth S-shaped fade, so nothing starts or stops with an edge
    ramp(g, to, s) { if (!g) return; if (!g.gain) { g.v = to; this.plain(); return; } const p = g.gain, n = this.ctx.currentTime, a = p.value, c = new Float32Array(33); for (let k = 0; k < 33; k += 1) c[k] = a + (to - a) * (.5 - .5 * Math.cos(Math.PI * k / 32)); p.cancelScheduledValues(0); p.setValueAtTime(a, n); try { p.setValueCurveAtTime(c, n + .005, Math.max(.05, s)); } catch (e) { p.linearRampToValueAtTime(to, n + s); } }
    plain() { Object.values(this.T).forEach((t) => { if (t.g) t.el.volume = Math.max(0, Math.min(1, t.g.v * this.dip.v * this.bus.v)); }); }
    wake() { if (this.ctx && this.ctx.state !== 'running') { const q = this.ctx.resume(); if (q && q.catch) q.catch(() => {}); } }
    play(k) { const q = this.T[k] && this.T[k].el.play(); if (q && q.catch) q.catch(() => {}); }
    begin(tapped, ctx) { if (this.begun) return; this.begun = true; clearInterval(this.look); this.on = true; this.sound(); this.ctx = ctx || null; const AC = window.AudioContext || window.webkitAudioContext;
      if (!this.ctx) try { this.ctx = new AC(); } catch (e) { this.ctx = null; }
      const out = this.ctx && this.ctx.destination; this.bus = this.node(1, out); this.dip = this.node(1, this.bus); this.crate = this.node(this.VOL.crate, this.bus); this.clips = this.node(this.VOL.clip, this.bus);
      this.even = () => { const c = this.ctx.createDynamicsCompressor(); c.threshold.value = -32; c.ratio.value = 5; c.knee.value = 12; c.attack.value = .004; c.release.value = .3; return c; };   // evens out loud and quiet moments
      ['song', 'piano'].forEach((k) => { const t = this.make(k); t.g = this.node(0, this.dip); if (this.ctx) this.ctx.createMediaElementSource(t.el).connect(t.g); else t.el.volume = 0; const q = t.el.play(); if (q && q.then) q.then(() => { if (this.cur !== k) { t.el.pause(); t.el.currentTime = 0; } }, () => {}); });
      window.__wr = { turn: () => this.go('piano'), clip: (el, crate) => { if (el.__wr) return; el.__wr = 1; if (this.ctx) try { const s = this.ctx.createMediaElementSource(el); if (crate) { s.connect(this.crate); return; } const c = this.even(), g = this.node(this.G[(el.currentSrc || el.src).split('?')[0].split('/').slice(-2).join('/')] || 1, this.clips); s.connect(c); c.connect(g); return; } catch (e) {} el.volume = crate ? .4 : .15; } };
      this.wake(); const k = this.song(this.i); this.cur = k; this.T[k].el.currentTime = 0; this.play(k); this.ramp(this.T[k].g, this.VOL[k], tapped ? 2.5 : 5); this.watch = setInterval(() => this.listen(), 80); }
    // start on the cover if the browser allows sound already, otherwise with the first tap
    knock() { if (this.begun || this.knocked || !document.hasFocus()) return; this.knocked = true; const AC = window.AudioContext || window.webkitAudioContext; let c; try { c = new AC(); } catch (e) { return; }
      const t0 = performance.now(), see = () => { if (this.begun || c.state === 'closed') return; if (c.state === 'running') { this.begin(false, c); return; } if (performance.now() - t0 > 1200) { c.close(); return; } this.later(see, 60); }; const q = c.resume(); if (q && q.catch) q.catch(() => {}); see(); }
    scene(i) { this.go(this.song(i)); }
    go(k) { const old = this.cur; if (k === old) return; this.cur = k; const t = this.T[k], o = this.T[old];
      this.ramp(o.g, 0, 6); this.later(() => { if (this.cur !== old) o.el.pause(); }, 6300);   // six seconds down, and the next song comes up underneath
      this.later(() => { if (this.cur !== k) return; t.el.currentTime = 0; if (this.on) this.play(k); this.ramp(t.g, this.VOL[k], 3.8); }, 2000); }
    listen() { const cs = this.N[this.i] === 'Map' ? this.root.querySelector('audio') : null, low = !!cs && !cs.paused && !cs.ended && cs.currentTime < 9.4;
      if (low === !!this.low) return; this.low = low; this.ramp(this.dip, low ? .28 : 1, low ? 1.2 : 2.8); }   // the song keeps playing under the case, then rises as the map lands
  }
  const seen = new Set(), CROSS = /^https?:/.test(document.documentElement.dataset.media || '') && !(document.documentElement.dataset.media || '').startsWith(document.baseURI.split('/').slice(0, 3).join('/') + '/');

  // clips from another address (the online copy) have to say so, or the browser won't let the sound mixer or the pack touch them
  // a file the page asks to work with (a clip's sound, a picture in the foil) gets its own address, so the browser never hands back a
  // copy it kept from a plain load, which comes without the permission and gets blocked
  const own = (u) => (CROSS && /^https?:/.test(u) && !u.includes('?') ? `${u}?app` : u);
  if (CROSS) { const I = window.Image, S = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src'); window.Image = function Img(w, h) { const i = new I(w, h); i.crossOrigin = 'anonymous';
    Object.defineProperty(i, 'src', { configurable: true, get() { return S.get.call(i); }, set(u) { S.set.call(i, own(String(u))); } }); return i; }; }

  // ---- the frame around it: the slides are drawn at 390 by 844 and scaled to the room there is. With room beside the slide,
  // the rows stand there; without, they go in one line under it. The last slide has a second line, for saving the whole
  // thing, and the frame grows by that much so the slide keeps its size
  const $ = (id) => document.getElementById(id), root = document.documentElement;
  const outer = (() => { try { return window.parent.document ? window.parent : window; } catch (e) { return window; } })();   // the app around this page
  const fit = () => { const W = window.innerWidth, H = window.innerHeight, alone = !!document.fullscreenElement, solo = root.classList.contains('solo');
    const side = !alone && !solo && (W - 390 * ((H - 72) / 844)) / 2 >= 232; root.classList.toggle('side', side);
    const own = window.frameElement, more = !alone && !solo && !side && !$('whole').hidden ? '44px' : '0px'; if (own && own.style.getPropertyValue('--more') !== more) own.style.setProperty('--more', more);
    const h = alone ? H : side ? H - 72 : H - $('act').offsetHeight, k = Math.max(.1, Math.min(W / 390, h / 844));
    $('stage').style.zoom = k; $('frame').style.width = `${390 * k}px`; $('frame').style.height = `${844 * k}px`; };

  const full = () => { const own = window.frameElement, label = (on) => { say('full', on ? 'Exit Full Screen' : 'Full Screen'); fit(); };
    // phones without a full screen mode (iPhone): the frame itself grows over the page instead
    const solo = (on) => { root.classList.toggle('solo', on); if (own) own.classList.toggle('wr-solo', on); try { outer.document.documentElement.classList.toggle('wr-lock', on); } catch (e) { /* nothing to lock */ } label(on); };
    $('full').onclick = () => { if (root.classList.contains('solo')) { solo(false); return; } if (document.fullscreenElement) { document.exitFullscreen(); return; }
      if (document.fullscreenEnabled && root.requestFullscreen) root.requestFullscreen().catch(() => solo(true)); else solo(true); };
    document.addEventListener('fullscreenchange', () => label(!!document.fullscreenElement)); document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && root.classList.contains('solo')) solo(false); }); };

  // ---- sharing: a link that opens on this slide, and its picture and video, which are ready-made files (share/<player>/)
  const say = (id, long, short) => { $(id).innerHTML = ''; [['l', long], ['s', short || long]].forEach(([c, t]) => { const x = document.createElement('span'); x.className = c; x.textContent = t; $(id).appendChild(x); }); };
  const NAMES = { copy: ['Copy Link to This Slide', 'Copy Link'], image: ['Save as Image', 'Save Image'], video: ['Save as Video', 'Save Video'], whole: ['Save Full Wrapped'], minute: ['Save 60-Second Version'] };
  // on the last slide, whose clip that saves; and whose Wrapped the whole thing is
  const label = (id) => { const s = Wrapped.story, l = s && s.N[s.i] === 'Tape' && s.host.logic; return id === 'whole' ? [`Save ${WHO.name}’s Full Wrapped`, 'Save Full Wrapped'] : id === 'video' && l ? [`Save ${l.W[l.state.c]}’s Clip`, 'Save Clip'] : NAMES[id]; };
  // slides that hide something until it's opened can't give it away in a picture
  const OPEN = { Guess: (s) => s.locked, Truths: (s) => s.picked !== null, Map: (s) => s.ph === 'done', UAV: (s) => s.ph === 'who', Side: (s) => s.ph === 'done', Pack: (s) => s.ph === 'done' };
  const share = {
    ready: {}, back: {},
    slide() { const s = Wrapped.story, n = s.N[s.i]; return { n, st: s.host.logic.state, whose: n === 'Tape' ? s.host.logic.W[s.host.logic.state.c] : '', tab: n === 'Super' || n === 'Tape' ? `-${s.host.logic.state.c + 1}` : n === 'Pack' ? `-${s.host.logic.state.back ? 6 : s.host.logic.state.k + 1}` : '' }; },   // the picture is of the tab or card in front
    show() { Object.keys(this.back).forEach((id) => { clearTimeout(this.back[id]); }); this.back = {}; this.ready = {}; const n = WHO.order[Wrapped.story ? Wrapped.story.i : WHO.at], end = n === 'Tape' && WHO.video.includes('Full'); $('video').hidden = !WHO.video.includes(n);
      ['whole', 'minute'].forEach((id) => { $(id).hidden = !end; }); Object.keys(NAMES).forEach((id) => { if (id !== this.busy) say(id, ...label(id)); }); fit(); },
    note(id, long, short, ms) { say(id, long, short); clearTimeout(this.back[id]); this.back[id] = setTimeout(() => { say(id, ...label(id)); delete this.back[id]; }, ms || 2000); },
    // the last slide moves on by itself from player to player
    keep() { const t = label('video'); if (!this.back.video && this.busy !== 'video' && $('video').firstChild && $('video').firstChild.textContent !== t[0]) say('video', ...t); },
    link() { const at = outer.location, q = new URLSearchParams({ season: root.dataset.season, player: WHO.name, slide: this.slide().n }); return `${at.origin}${at.pathname.replace(/^\/~\/\+/, '')}?${q}`; },
    async copy() { const t = this.link(); let ok = false; try { await navigator.clipboard.writeText(t); ok = true; } catch (e) { const a = document.createElement('textarea'); a.value = t; a.style.cssText = 'position:fixed;left:0;top:0;opacity:0'; document.body.appendChild(a); a.select(); try { ok = document.execCommand('copy'); } catch (x) { /* neither way */ } a.remove(); }
      this.note('copy', ok ? 'Link Copied' : 'Couldn’t Copy the Link', ok ? 'Copied' : 'Didn’t Copy'); },
    // the file itself; the long ones count up while they come in
    async fetch(id, url) { const a = await fetch(own(url), CROSS ? { mode: 'cors' } : {}); if (!a.ok) throw new Error(a.status); const all = +a.headers.get('content-length'); if (!a.body || !a.body.getReader || !all) return [await a.arrayBuffer()];
      const rd = a.body.getReader(), out = []; let n = 0, was = -1; for (;;) { const { done, value } = await rd.read(); if (done) return out; out.push(value); n += value.length; const p = Math.floor(n / all * 100); if (all > 2e7 && p !== was) { was = p; say(id, `Saving… ${p}%`); } } },
    async save(id) { const { n, st, tab, whose } = this.slide(), jpg = id === 'image', part = { whole: 'Full', minute: 'Short' }[id]; if (this.busy) return;
      if (!part && OPEN[n] && !OPEN[n](st)) { this.note(id, 'Open the Slide First', 'Open It First'); return; }
      const who = WHO.name.toLowerCase(), ext = jpg ? 'jpg' : 'mp4';
      // the clips on the last slide are the other players' own Clip of the Season
      const path = part ? `${who}/${part}` : !jpg && n === 'Tape' ? `${whose.toLowerCase()}/Clip` : `${who}/${n}${tab}`, name = `${path.replace('/', '-wrapped-').toLowerCase().replace('short', '60-seconds')}.${ext}`;
      let f = this.ready[path + ext];
      if (!f) { this.busy = id; clearTimeout(this.back[id]); delete this.back[id]; say(id, 'Saving…');
        try { f = new File(await this.fetch(id, `${root.dataset.media}share/${path}.${ext}`), name, { type: jpg ? 'image/jpeg' : 'video/mp4' }); } catch (e) { f = null; }
        this.busy = null; if (!f) { this.note(id, 'Couldn’t Save It', 'Didn’t Save'); return; } }
      // on a phone, the phone's own share sheet: into the photos, or straight into a chat
      const nav = outer.navigator, sheet = window.matchMedia('(hover: none) and (pointer: coarse)').matches && nav.canShare && nav.canShare({ files: [f] });
      if (sheet) { const again = this.ready[path + ext]; this.ready[path + ext] = f;
        try { await nav.share({ files: [f] }); this.note(id, 'Saved', 'Done'); return; } catch (e) { if (e.name === 'AbortError') { this.note(id, ...label(id), 1); return; }
          if (e.name === 'NotAllowedError' && !again) { this.note(id, 'Ready, Tap Again', 'Tap Again', 6000); return; } } }   // it took too long to fetch for the tap to still count
      const u = URL.createObjectURL(f), a = document.createElement('a'); a.href = u; a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 60000); this.note(id, 'Saved'); },
    start() { Object.keys(NAMES).forEach((id) => { say(id, ...NAMES[id]); $(id).onclick = () => (id === 'copy' ? this.copy() : this.save(id)); }); },
  };

  // ---- whose Wrapped it is. The app says who through .wr-now; going to somebody from the last slide tells the app
  let WHO = null, asked;
  // the words beside the slide take the app's own colours, light or dark
  const tint = () => { try { const cs = outer.getComputedStyle(outer.document.documentElement); ['ink', 'muted', 'rule', 'blue'].forEach((k) => { const x = cs.getPropertyValue(`--cb-${k}`).trim(); if (x) root.style.setProperty(`--${k}`, x); }); } catch (e) { /* on its own page */ }
    const n = now(); root.classList.toggle('night', !!n && n.dark === '1'); };
  const now = () => { try { const e = outer.document.querySelector('.wr-now'); return e && e.dataset; } catch (e) { return null; } };
  const load = (name, slide) => { const t = $(`w-${name.toLowerCase()}`); if (!t) return; WHO = { name: t.dataset.name, slide: slide || '' };
    Object.keys(SLIDES).forEach((k) => delete SLIDES[k]); $('slides').replaceChildren(document.importNode(t.content, true)); };   // its script runs now, and ends in Wrapped.start
  const scenery = (url) => { const old = $('back').lastElementChild; if (old && old.dataset.u === url) return; const n = document.createElement('i'); n.dataset.u = url; const i = new window.Image();
    i.onload = () => { n.style.backgroundImage = `url("${i.src}")`; $('back').appendChild(n); if (old) n.animate([{ opacity: 0 }, { opacity: 1 }], 700).onfinish = () => { [...$('back').children].forEach((x) => { if (x !== n && x.compareDocumentPosition(n) & 4) x.remove(); }); }; }; i.src = url; };

  window.Slide = Slide;
  window.Wrapped = {
    add(name, Logic) { const t = document.getElementById(`slide-${name}`), nodes = [...t.content.childNodes], st = nodes.find((n) => n.localName === 'style'), pre = nodes.filter((n) => n.localName === 'link');
      if (CROSS) t.content.querySelectorAll('video, audio').forEach((m) => m.setAttribute('crossorigin', 'anonymous'));
      SLIDES[name] = { Logic, css: st ? st.textContent : '', next: pre.map((l) => l.getAttribute('href')), nodes: nodes.filter((n) => n !== st && !pre.includes(n)) }; },
    // a player's slides are in
    start(o) { const at = Math.max(0, o.order.findIndex((n) => n.toLowerCase() === WHO.slide.toLowerCase())); Object.assign(WHO, { at, order: o.order, video: o.video || [] }); document.title = `${WHO.name}’s Wrapped`; scenery(o.back);
      if (this.story) this.story.swap(o, at); else this.story = new Story(o, at); },
    // from the last slide to somebody else's first
    open(name) { this.story.begin(true); load(name); try { const b = outer.document.querySelector(`.st-key-wr_to_${name.toLowerCase()} button`); if (b) b.click(); } catch (e) { /* on its own page */ } },
    run() { full(); share.start(); tint(); setInterval(tint, 500); window.addEventListener('resize', fit); fit(); const d = now(), first = document.querySelector('template[data-name]').dataset.name; asked = d && d.player; load(asked || first, d && d.slide);
      // on a phone, the app's own bar steps aside while a slide is under it
      const bar = () => { try { const m = outer.document.querySelector('[data-testid="stMain"]'), own = window.frameElement; if (m && own) own.classList.toggle('wr-down', m.scrollTop > 40); } catch (e) { /* on its own page */ } };
      setInterval(() => { share.keep(); bar(); const n = now(); if (!n || n.player === asked) return; asked = n.player; if (asked !== WHO.name) load(asked); }, 120); },
  };
})();
