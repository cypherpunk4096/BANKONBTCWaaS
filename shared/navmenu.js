/* navmenu.js — ONE point of access to every view, in the style of the accordioned GNOME applications menu.
 * The web twin of bankon-qt/navmenu.py. No dependencies; any BANKON page (Console, WaaS, the dApp) mounts it:
 *
 *   <script src="/shared/navmenu.js"></script>
 *   BankonNav.mount(document.querySelector('#somewhere'), () => [
 *     { title: '📊 Main', items: [ { label: 'Overview', go: () => select('overview') }, … ] },
 *     { title: '🧰 Tools', items: [ { label: 'WaaS', href: 'http://127.0.0.1:8088' } ] },
 *   ], { label: '☰ ₿ANKON' });
 *
 * Groups are read fresh each time the menu opens. A search box filters every item across every group;
 * one section is open at a time (remembered per page); Enter opens the first match, Esc closes; Ctrl+K opens.
 */
(function (global) {
  'use strict';
  var CSS = '.bnav-btn{color:#F7931A;font-weight:800;border:1px solid #F7931A;border-radius:6px;padding:.2rem .6rem;background:transparent;cursor:pointer}' +
    '.bnav-btn:hover{background:#1a1200}.bnav-pop{position:absolute;z-index:9999;width:300px;max-height:70vh;overflow:auto;background:#070d14;' +
    'border:1px solid #F7931A;border-radius:8px;padding:6px;box-shadow:0 8px 28px rgba(0,0,0,.6)}' +
    '.bnav-q{width:100%;box-sizing:border-box;background:#0a121b;border:1px solid #14405c;border-radius:5px;padding:5px 8px;color:#eef3f8;margin-bottom:4px}' +
    '.bnav-h{display:block;width:100%;text-align:left;background:transparent;border:0;border-bottom:1px solid #0e2738;color:#F7931A;font-weight:700;padding:6px 8px;cursor:pointer}' +
    '.bnav-h:hover{background:#0f1a26}.bnav-i{display:block;width:100%;text-align:left;background:transparent;border:0;color:#d6e3ef;padding:4px 10px 4px 26px;cursor:pointer;text-decoration:none;font:inherit}' +
    '.bnav-i:hover,.bnav-i:focus{background:#14202e;color:#fff;outline:none}.bnav-none{color:#5a6b7b;padding:6px 10px}';
  function css() { if (document.getElementById('bnav-css')) return; var s = document.createElement('style'); s.id = 'bnav-css'; s.textContent = CSS; document.head.appendChild(s); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  var KEY = 'bnav-open:' + location.pathname;
  function load() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function save(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }

  function mount(host, groupsFn, opts) {
    css(); opts = opts || {};
    var btn = el('button', 'bnav-btn', opts.label || '☰'); btn.title = 'Every view in one menu — search, or open a section (Ctrl+K)';
    host.appendChild(btn);
    var pop = null;
    function close() { if (pop) { pop.remove(); pop = null; document.removeEventListener('mousedown', outside, true); } }
    function outside(ev) { if (pop && !pop.contains(ev.target) && ev.target !== btn) close(); }
    function open() {
      if (pop) { close(); return; }
      var groups = groupsFn() || [], openTitle = load() || (groups[0] && groups[0].title);
      pop = el('div', 'bnav-pop'); var q = el('input', 'bnav-q'); q.placeholder = 'search every view…  (Enter opens · Esc closes)'; pop.appendChild(q);
      var secs = [], none = el('div', 'bnav-none', 'nothing matches'); none.style.display = 'none';
      groups.forEach(function (g) {
        var h = el('button', 'bnav-h'), body = el('div'), items = [];
        (g.items || []).forEach(function (it) {
          var a = el(it.href ? 'a' : 'button', 'bnav-i', it.label); if (it.title) a.title = it.title;
          if (it.href) { a.href = it.href; a.target = it.target || '_blank'; a.rel = 'noopener'; a.onclick = close; }
          else a.onclick = function () { close(); try { it.go && it.go(); } catch (e) { console.error('navmenu', e); } };
          body.appendChild(a); items.push(a);
        });
        var s = { g: g, h: h, body: body, items: items, open: g.title === openTitle };
        h.onclick = function () { secs.forEach(function (o) { o.open = (o === s) ? !o.open : false; paint(o); }); if (s.open) save(g.title); };
        secs.push(s); pop.appendChild(h); pop.appendChild(body); paint(s);
      });
      pop.appendChild(none);
      function paint(s, hits) {
        var n = hits != null ? hits : s.items.length;
        s.h.textContent = (s.open ? '▾  ' : '▸  ') + s.g.title + '   (' + n + ')';
        s.body.style.display = s.open ? '' : 'none';
      }
      q.oninput = function () {
        var t = q.value.trim().toLowerCase(), any = false;
        secs.forEach(function (s) {
          var hits = 0; s.items.forEach(function (a) { var ok = !t || a.textContent.toLowerCase().indexOf(t) >= 0; a.style.display = ok ? '' : 'none'; if (ok) hits++; });
          if (t) { s.h.style.display = hits ? '' : 'none'; s.body.style.display = hits ? '' : 'none'; s.h.textContent = '▾  ' + s.g.title + '   (' + hits + ')'; }
          else { s.h.style.display = ''; paint(s); }
          if (hits) any = true;
        });
        none.style.display = t && !any ? '' : 'none';
      };
      q.onkeydown = function (ev) {
        if (ev.key === 'Escape') { close(); return; }
        if (ev.key === 'Enter') { for (var i = 0; i < secs.length; i++) for (var j = 0; j < secs[i].items.length; j++) { var a = secs[i].items[j]; if (a.style.display !== 'none' && secs[i].body.style.display !== 'none') { a.click(); return; } } }
      };
      var r = btn.getBoundingClientRect();
      pop.style.left = Math.max(8, Math.min(window.scrollX + r.left, window.scrollX + document.documentElement.clientWidth - 308)) + 'px';
      pop.style.top = (window.scrollY + r.bottom + 4) + 'px';
      document.body.appendChild(pop); q.focus();
      document.addEventListener('mousedown', outside, true);
    }
    btn.onclick = open;
    document.addEventListener('keydown', function (ev) { if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') { ev.preventDefault(); open(); } });
    return { open: open, close: close };
  }
  global.BankonNav = { mount: mount };
})(window);
