/* شريط السوق: بيقرا data/gold-readings.json — القراءات المحفوظة بوقتها ومصدرها.
   عيار ٢٤ هو الرقم السوقي المقروء؛ باقي العيارات محسوبة من عيار ٢٤ ومكتوب عليها كده. */
(function () {
  if (window.__mktStrip) return;
  window.__mktStrip = 1;
  var DATA = 'data/gold-readings.json';
  var API = 'https://mirsad-readings.elsayedabosama1.workers.dev/v1/readings/latest';
  var FORCED_STALE = false;
  var PAGE = 'market.html';
  var D = null;
  function num(v) { return (v === null || v === undefined || v === '' || isNaN(v)) ? null : Number(v); }
  function fmt(v, d) {
    var n = num(v);
    if (n === null) return null;
    try { return n.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: d }); }
    catch (e) { return String(n); }
  }
  function card(lbl, v, unit, d, sub) {
    var f = fmt(v, d);
    if (f === null) return '';
    return '<div class="mk"><small>' + lbl + '</small><b>' + f + ' <span>' + unit + '</span></b>' +
      (sub ? '<i style="display:block;font-style:normal;font-size:9px;opacity:.7">' + sub + '</i>' : '') + '</div>';
  }
  function when(iso) {
    if (!iso) return '';
    var d = new Date(String(iso).replace(' ', 'T'));
    if (isNaN(d)) return '';
    try { return d.toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' }); } catch (e) { return ''; }
  }
  function ageH(r) {
    var t = Date.parse(String((r && r.observed_at) || '').replace(' ', 'T'));
    return isNaN(t) ? null : (Date.now() - t) / 3600000;
  }
  function stale(r) { var h = ageH(r); return h === null || h > 2; }
  function draw() {
    var v = document.getElementById('v');
    if (!v || !D || !D.latest) return;
    var pg = v.querySelector('.pg');
    if (!pg) return;
    var by = {};
    D.latest.forEach(function (r) { by[r.instrument_id] = r; });
    var k24 = by['GOLD24K-EGP'], k21 = by['GOLD21K-EGP'], usd = by['USD-EGP'], lb = by['GOLDPOUND-EGP'];
    // حارس الطزاجة: قراءة أقدم من ساعتين مبتتعرضش في الشريط كأنها سعر لحظي
    var staleGold = FORCED_STALE || !k24 || stale(k24);
    if (staleGold) {
      var st = k24 ? when(k24.observed_at) : '';
      var sn = '<small class="mkn" style="color:#b3261e">قديم — آخر قراءة ' + (st || '—') +
        ' · الأرقام مش لحظية · <a href="' + PAGE + '" style="color:inherit;text-decoration:underline">السوق والعملات</a></small>';
      var sold = document.getElementById('mxStrip');
      if (sold) { if (sold.getAttribute('data-sig') !== sn) { sold.innerHTML = sn; sold.setAttribute('data-sig', sn); } return; }
      var sw = document.createElement('div');
      sw.id = 'mxStrip'; sw.className = 'mkt'; sw.style.margin = '0 0 10px';
      sw.innerHTML = sn; sw.setAttribute('data-sig', sn);
      pg.parentNode.insertBefore(sw, pg);
      return;
    }
    var html = card('الدهب عيار ٢٤', k24 && k24.value, 'جنيه/جرام', 0, '') +
               card('الدهب عيار ٢١', k21 && k21.value, 'جنيه/جرام', 0, (k21 && k21.reliability === 'quoted') ? '' : 'محسوبة من ٢٤') +
               card('الدولار', usd && usd.value, 'جنيه', 2, '') +
               card('الجنيه الذهب', lb && lb.value, 'جنيه', 0, '٨ جم × ٢١');
    if (!html) return;
    var t = k24 ? when(k24.observed_at) : '';
    var inner = html +
      '<small class="mkn">من منصة مِرصد' + (t ? ' · قراءة عيار ٢٤ ' + t : '') +
      ' · <a href="' + PAGE + '" style="color:inherit;text-decoration:underline">السوق والعملات</a></small>';
    var old = document.getElementById('mxStrip');
    if (old) {
      if (old.getAttribute('data-sig') !== inner) { old.innerHTML = inner; old.setAttribute('data-sig', inner); }
      return;
    }
    var w = document.createElement('div');
    w.id = 'mxStrip';
    w.className = 'mkt';
    w.style.margin = '0 0 10px';
    w.innerHTML = inner;
    w.setAttribute('data-sig', inner);
    pg.parentNode.insertBefore(w, pg);
  }
  function load() {
    fetch(API + '?t=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (d) {
        if (d && d.latest && d.latest.length) { D = d; FORCED_STALE = false; }
        else { throw new Error('empty'); }
        draw(); setTimeout(draw, 1200);
      })
      .catch(function () {
        // مسار رجوع: الملف الثابت، وكل حاجة بتتعرض معلمة «قديم»
        fetch(DATA + '?t=' + Date.now(), { cache: 'no-store' })
          .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
          .then(function (d) { D = d; FORCED_STALE = true; draw(); setTimeout(draw, 1200); })
          .catch(function () { });
      });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', load);
  else load();
  window.addEventListener('pageshow', function () { if (D) draw(); });
})();
