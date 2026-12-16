/* شريط الدهب والدولار: بيقرا data/market.json مباشرة — نفس مصدر التطبيق بالظبط */
(function () {
  if (window.__mktStrip) return;
  window.__mktStrip = 1;
  var DATA = 'https://elsayedabosama1-cmyk.github.io/mirsad/data/';
  var M = null;
  function num(v) { return (v === null || v === undefined || v === '' || isNaN(v)) ? null : Number(v); }
  function fmt(v, d) {
    var n = num(v);
    if (n === null) return null;
    try { return n.toLocaleString('ar-EG', { minimumFractionDigits: 0, maximumFractionDigits: d }); }
    catch (e) { return String(n); }
  }
  function card(lbl, v, unit, d) {
    var f = fmt(v, d);
    if (f === null) return '';
    return '<div class="mk"><small>' + lbl + '</small><b>' + f + ' <span>' + unit + '</span></b></div>';
  }
  function stamp() {
    var t = M && (M.updatedAt || M.updated);
    if (!t) return '';
    try {
      var d = (typeof t === 'number') ? new Date(t) : new Date(String(t));
      return ' · آخر تحديث ' + d.toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' });
    } catch (e) { return ''; }
  }
  function draw() {
    var v = document.getElementById('v');
    if (!v || !M) return;
    var pg = v.querySelector('.pg');
    if (!pg) return;
    var html = card('الدهب عيار ٢١', M.gold21, 'جنيه/جرام', 0) +
               card('الدهب عيار ٢٤', M.gold24, 'جنيه/جرام', 0) +
               card('الدولار', M.usd, 'جنيه', 2) +
               card('الجنيه الذهب', M.goldPound, 'جنيه', 0);
    if (!html) return;
    var inner = html + '<small class="mkn">من منصة مِرصد' + stamp() + '</small>';
    var old = document.getElementById('mxStrip');
    if (old) { if (old.getAttribute('data-sig') !== inner) { old.innerHTML = inner; old.setAttribute('data-sig', inner); } return; }
    var w = document.createElement('div');
    w.id = 'mxStrip';
    w.className = 'mkt';
    w.style.margin = '0 0 10px';
    w.innerHTML = inner;
    w.setAttribute('data-sig', inner);
    pg.parentNode.insertBefore(w, pg);
  }
  function load() {
    try {
      fetch(DATA + 'market.json?t=' + Date.now(), { cache: 'no-store' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) {
          if (!j) return;
          M = j;
          try { localStorage.setItem('rmMKT', JSON.stringify(j)); } catch (e) { }
          draw();
        }).catch(function () { });
    } catch (e) { }
  }
  try { M = JSON.parse(localStorage.getItem('rmMKT') || 'null'); } catch (e) { }
  load();
  setInterval(load, 180000);
  setInterval(draw, 2500);
  addEventListener('load', draw);
})();
