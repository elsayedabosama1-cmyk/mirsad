/* شريط أرقام مرصد: بيقرا data/market.json من الموقع ويحطه فوق الصفحة الرئيسية. */
(function () {
  if (window.__mirsadExtras) return;
  window.__mirsadExtras = 1;
  var DATA = 'https://elsayedabosama1-cmyk.github.io/mirsad/data/';
  var M = null, EGX = null;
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
      return ' · ' + d.toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' });
    } catch (e) { return ''; }
  }
  function draw() {
    var v = document.getElementById('v');
    if (!v || !M) return;
    var pg = v.querySelector('.pg');
    if (!pg) return;
    if (document.getElementById('mxStrip')) return;
    var siteEgx = !!(pg.querySelector('.egxbar') || pg.querySelector('.egxh'));
    var html = card('الدهب عيار ٢١', M.gold21, 'جنيه/جرام', 0) +
               card('الدهب عيار ٢٤', M.gold24, 'جنيه/جرام', 0) +
               card('الدولار', M.usd, 'جنيه', 2) +
               (siteEgx ? '' : card('إيجي إكس ٣٠', M.egx30, 'نقطة', 2));
    if (!html) return;
    var w = document.createElement('div');
    w.id = 'mxStrip';
    w.className = 'mkt';
    w.style.margin = '0 0 10px';
    w.innerHTML = html + '<small class="mkn">من منصة مِرصد' + stamp() + '</small>';
    // قبل شبكة الصفحة نفسها، مش جوّاها (الصفحة grid وبيغطي الهيرو)
    pg.parentNode.insertBefore(w, pg);
  }
  function load() {
    try {
      fetch(DATA + 'market.json?t=' + Date.now(), { cache: 'no-store' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { if (j) { M = j; draw(); } }).catch(function () { });
      fetch(DATA + 'egx.json?t=' + Date.now(), { cache: 'no-store' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { EGX = j; draw(); }).catch(function () { });
    } catch (e) { }
  }
  load();
  setInterval(load, 180000);
  setInterval(draw, 5000);
})();
