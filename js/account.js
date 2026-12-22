/* حساب مرصد — تسجيل الدخول بجوجل، ومزامنة المحفوظات وتنبيهات الحساب.
   ملف مستقل: بيضيف زرار الحساب في الهيدر، وشاشة الحساب، ويوصل شاشة الإشعارات بالسيرفر.
   مبيغيّرش أي حاجة في منطق الموقع نفسه: بيغلّف banner() وfav() بس. */
(function () {
  'use strict';
  var API = 'https://mirsad-readings.elsayedabosama1.workers.dev';
  var CLIENT_ID = '841131873887-1a9b1ujdtj7ftn3q0196cr5lbhvqikoi.apps.googleusercontent.com';
  var KEY = 'rmAcct', NONCE_KEY = 'rmAcctNonce';
  var A = null;

  function load() { try { A = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { A = null; } return A; }
  function store(v) { A = v; try { v ? localStorage.setItem(KEY, JSON.stringify(v)) : localStorage.removeItem(KEY); } catch (e) {} }
  function signed() { return !!(A && A.token); }
  function e(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]; }); }
  function toast(m) { try { window.toast(m); } catch (x) {} }
  function goHome() { try { if (window.S) { S.view = 'home'; S.cat = 'الكل'; S.admin = 0; } window.render(); } catch (x) {} }

  function nonce() {
    var b = new Uint8Array(32); crypto.getRandomValues(b);
    var s = ''; for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  function api(path, opts) {
    opts = opts || {};
    var h = { 'Content-Type': 'application/json' };
    if (signed()) h.Authorization = 'Bearer ' + A.token;
    return fetch(API + path, { method: opts.method || 'GET', headers: h, body: opts.body ? JSON.stringify(opts.body) : undefined })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (r.status === 401 && signed()) { store(null); paint(); }
          if (!r.ok) { var err = new Error((j && j.error && j.error.message) || ('خطأ ' + r.status)); err.code = j && j.error && j.error.code; err.status = r.status; throw err; }
          return j;
        });
      });
  }

  var STYLE = '<style id="acctStyle">' +
    '.acct-btn{display:inline-flex;align-items:center;gap:6px;border:0;background:#0e2147;color:#fff;font:inherit;cursor:pointer;padding:5px 10px;border-radius:999px;margin-inline-end:6px}' +
    '.acct-btn.plain{background:transparent;padding:4px 4px}' +
    '.acct-btn .av{width:26px;height:26px;border-radius:50%;object-fit:cover;background:#c9a968;color:#0e2147;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:13px}' +
    '.acct-btn .nm{max-width:92px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;font-weight:700}' +
    '.acct-hero{display:flex;align-items:center;gap:12px;margin:6px 0 14px}' +
    '.acct-hero img,.acct-hero .av{width:56px;height:56px;border-radius:50%;object-fit:cover;background:#c9a968;color:#0e2147;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:20px}' +
    '.acct-hero b{display:block;font-size:1.05rem}.acct-hero small{color:#64748b}' +
    '.acct-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 0;border-bottom:1px solid #e6edf7}' +
    '.acct-row:last-child{border-bottom:0}.acct-row b{font-size:.98rem}.acct-row small{display:block;color:#64748b;font-weight:400}' +
    '.acct-sw{position:relative;width:46px;height:26px;border-radius:20px;background:#cbd5e1;border:0;cursor:pointer;flex:0 0 auto;transition:background .15s}' +
    '.acct-sw.on{background:#0e2147}.acct-sw i{position:absolute;top:3px;right:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:right .15s}' +
    '.acct-sw.on i{right:23px}' +
    '.acct-note{background:#fff7e6;border:1px solid #f0d59a;border-radius:12px;padding:10px 14px;font-size:.9rem;margin-top:10px}' +
    '.acct-danger{color:#b91c1c;font-weight:800}' +
    '@media (min-width:780px){' +
      '#sh .acct-sheet{max-width:520px}' +
      '#sh .acct-row{display:block;padding:14px 0}' +
      '#sh .acct-row>button{margin-top:10px}' +
      '#sh .pgs{padding-left:0;padding-right:0}' +
    '}' +
    '</style>';

  function initials(n) { n = String(n || '').trim(); return n ? n.slice(0, 1).toUpperCase() : '؟'; }

  function buttonHTML() {
    if (signed() && A.user) {
      var img = A.user.picture ? '<img class="av" src="' + e(A.user.picture) + '" alt="" referrerpolicy="no-referrer">' : '<span class="av">' + e(initials(A.user.name || A.user.email)) + '</span>';
      return '<button class="acct-btn plain" onclick="acctSheet()" aria-label="حسابي" title="' + e(A.user.name || A.user.email) + '">' + img + '</button>';
    }
    return '<button class="acct-btn" onclick="acctSheet()" aria-label="الدخول بجوجل"><span style="font-weight:800;font-size:13px">دخول</span><span class="av" style="background:#fff">' +
      '<svg width="15" height="15" viewBox="0 0 48 48" aria-hidden="true"><path fill="#4285F4" d="M45 24c0-1.6-.1-2.7-.4-3.9H24v7.5h11.9c-.2 2-1.5 5-4.4 7l6.7 5.2C42.2 36 45 30.6 45 24z"/><path fill="#34A853" d="M24 46c6 0 11-2 14.6-5.4l-6.9-5.4C29.8 36.4 27.1 37.3 24 37.3c-5.9 0-10.9-3.9-12.7-9.3l-7.1 5.5C7.8 40.9 15.3 46 24 46z"/><path fill="#FBBC05" d="M11.3 28c-.5-1.4-.8-2.9-.8-4.5s.3-3.1.8-4.5l-7.1-5.5C2.8 16.4 2 20.1 2 23.5s.8 7.1 2.2 10z"/><path fill="#EA4335" d="M24 10.7c3.3 0 6.3 1.1 8.6 3.3l6.1-6.1C35 4.4 30 2 24 2 15.3 2 7.8 7.1 4.2 14.5l7.1 5.5C13.1 14.6 18.1 10.7 24 10.7z"/></svg></span></button>';
  }

  function visible(el) { return !!(el && el.getClientRects().length && getComputedStyle(el).display !== 'none'); }

  function paint() {
    var html = buttonHTML();
    var hosts = [document.querySelector('#ban .bbs'), document.querySelector('header'), document.querySelector('#bn')];
    var target = null;
    for (var i = 0; i < hosts.length; i++) { if (visible(hosts[i])) { target = hosts[i]; break; } }
    hosts.forEach(function (h) { if (h && h !== target) { var o = h.querySelector('.acct-btn'); if (o) o.remove(); } });
    if (!target) return;
    var old = target.querySelector('.acct-btn');
    if (old) { old.outerHTML = html; return; }
    target.insertAdjacentHTML('afterbegin', html);
  }

  function signInBox() {
    return '<div class="art acct-sheet"><div class="bar"><button onclick="closeSheet()">رجوع</button></div>' +
      '<h3>حسابي في مِرصد</h3>' +
      '<p class="mut">سجّل الدخول بجوجل عشان محفوظاتك وتنبيهاتك تفضل معاك على الموبايل والمتصفح.</p>' +
      '<div id="acctG" style="min-height:44px"></div>' +
      '<div id="acctErr" class="mut" style="color:#b91c1c"></div>' +
      '<p class="mut" style="margin-top:14px;font-size:.85rem">الدخول اختياري. من غير حساب الموقع شغال عادي، بس المحفوظات بتفضل على الجهاز لوحده.</p>' +
      '</div>';
  }

  function profileBox() {
    var u = A.user || {};
    return '<div class="art acct-sheet"><div class="bar"><button onclick="closeSheet()">رجوع</button></div>' +
      '<div class="acct-hero">' + (u.picture ? '<img src="' + e(u.picture) + '" alt="" referrerpolicy="no-referrer">' : '<span class="av">' + e(initials(u.name || u.email)) + '</span>') +
      '<div><b>' + e(u.name || 'بدون اسم') + '</b><small>' + e(u.email || '') + '</small></div></div>' +
      '<div class="acct-row"><div><b>المحفوظات</b><small>متزامنة مع حسابك</small></div><button class="pb" style="width:auto;padding:6px 16px" onclick="acctSync(1)">مزامنة</button></div>' +
      '<div class="acct-row"><div><b>التنبيهات</b><small>محفوظة على حسابك</small></div><button class="pb" style="width:auto;padding:6px 16px" onclick="acctPrefsSheet()">تعديل</button></div>' +
      '<div class="acct-row"><div><b>حذف الحساب</b><small>نهائي، وبيشيل المحفوظات والتنبيهات</small></div><button class="ob acct-danger" style="width:auto;padding:6px 16px" onclick="acctDeleteSheet()">حذف</button></div>' +
      '<div class="acct-row"><div><b>الخروج</b><small>بيخرج من الجهاز ده بس</small></div><button class="ob" style="width:auto;padding:6px 16px" onclick="acctLogout()">خروج</button></div>' +
      '</div>';
  }

  function acctSheet() {
    load();
    if (signed()) { window.sheet(profileBox()); return; }
    window.sheet(signInBox());
    mountGoogle();
  }

  function loadGis() {
    if (window.google && google.accounts && google.accounts.id) return Promise.resolve();
    if (loadGis.p) return loadGis.p;
    loadGis.p = new Promise(function (res, rej) {
      var s = document.createElement('script');
      s.src = 'https://accounts.google.com/gsi/client';
      s.async = true; s.defer = true;
      s.onload = function () { res(); };
      s.onerror = function () { rej(new Error('تعذّر تحميل جوجل')); };
      document.head.appendChild(s);
    });
    return loadGis.p;
  }

  function mountGoogle() {
    var n = nonce();
    try { sessionStorage.setItem(NONCE_KEY, n); } catch (x) {}
    loadGis().then(function () {
      var el = document.getElementById('acctG');
      if (!el) return;
      google.accounts.id.initialize({
        client_id: CLIENT_ID, nonce: n, ux_mode: 'popup',
        callback: function (resp) { onCredential(resp && resp.credential); }
      });
      google.accounts.id.renderButton(el, { theme: 'outline', size: 'large', text: 'signin_with', shape: 'pill', locale: 'ar', width: 260 });
    }).catch(function () {
      var el = document.getElementById('acctG');
      if (el) el.innerHTML = '<p class="mut" style="color:#b91c1c">تعذّر تحميل زر جوجل. اتأكد إن النت شغال وإنك بتفتح الموقع من المتصفح.</p>';
    });
  }

  function onCredential(cred) {
    var errEl = document.getElementById('acctErr');
    if (!cred) { if (errEl) errEl.textContent = 'الدخول ما اكتملش. جرّب تاني.'; return; }
    var n = '';
    try { n = sessionStorage.getItem(NONCE_KEY) || ''; } catch (x) {}
    if (errEl) errEl.textContent = 'بنتحقق…';
    fetch(API + '/v1/auth/google', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id_token: cred, nonce: n }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error((j && j.error && j.error.message) || ('تعذّر الدخول (' + r.status + ')')); return j; }); })
      .then(function (j) {
        store({ token: j.token, expires_at: j.expires_at, user: j.user });
        try { sessionStorage.removeItem(NONCE_KEY); } catch (x) {}
        toast(j.is_new ? 'أهلًا بيك في مِرصد' : 'أهلًا بيك تاني');
        closeSheet(); paint();
        acctSync(0).then(function () { acctPrefsPull(); });
      })
      .catch(function (err) { if (errEl) errEl.textContent = err.message || 'تعذّر الدخول'; });
  }

  function localSaved() { try { return Array.isArray(D.saved) ? D.saved.slice() : []; } catch (x) { return []; } }

  function acctSync(showToast) {
    if (!signed()) return Promise.resolve();
    var local = localSaved();
    return api('/v1/favorites').then(function (j) {
      var server = (j.favorites || []).map(function (f) { return f.article_id; });
      var merged = server.slice();
      local.forEach(function (id) { if (merged.indexOf(id) < 0) merged.push(id); });
      var missing = local.filter(function (id) { return server.indexOf(id) < 0; });
      try { D.saved = merged; save(); render(); } catch (x) {}
      return Promise.all(missing.map(function (id) { return api('/v1/favorites', { method: 'POST', body: { article_id: id } }).catch(function () {}); }))
        .then(function () { if (showToast) toast('المحفوظات اتزامنت (' + merged.length + ')'); });
    }).catch(function (err) {
      if (err && err.status === 401) toast('الجلسة انتهت، سجّل دخول تاني');
      else if (showToast) toast('تعذّرت المزامنة');
    });
  }

  function afterFav(id) {
    if (!signed()) return;
    var on = false;
    try { on = D.saved.indexOf(id) >= 0; } catch (x) {}
    if (on) api('/v1/favorites', { method: 'POST', body: { article_id: id } }).catch(function () {});
    else api('/v1/favorites/' + encodeURIComponent(id), { method: 'DELETE' }).catch(function () {});
  }

  function cats() { try { return (typeof CATS !== 'undefined' && CATS) ? CATS.slice() : []; } catch (x) { return []; } }
  function label(c) { try { return window.lbl('c:' + c) || c; } catch (x) { return c; } }
  function localTopics() { try { return Array.isArray(D.topics) ? D.topics.slice() : []; } catch (x) { return []; } }

  function acctPrefsSheet() {
    if (!signed()) { acctSheet(); return; }
    api('/v1/prefs').then(function (p) {
      var picked = Array.isArray(p.sections) && p.sections.length ? p.sections : localTopics();
      var rows = cats().map(function (c) {
        var on = picked.indexOf(c) >= 0;
        return '<label><input type="checkbox" class="acct-cat" value="' + e(c) + '"' + (on ? ' checked' : '') + '> ' + e(label(c)) + '</label>';
      }).join('');
      window.sheet('<div class="art acct-sheet"><div class="bar"><button onclick="closeSheet()">رجوع</button></div><h3>التنبيهات</h3>' +
        '<div class="acct-row"><div><b>تشغيل التنبيهات</b><small>إيقافها بيوقف كل الإشعارات على حسابك</small></div>' +
        '<button id="acctEn" class="acct-sw' + (p.enabled ? ' on' : '') + '" onclick="acctToggleEn()"><i></i></button></div>' +
        '<p class="mut" style="margin:10px 0 4px">اختار الأقسام اللي عاوز تنبيه بيها. لو ما اخترتش حاجة، هتوصلك تنبيهات بكل الأخبار.</p>' +
        '<div class="pgs" id="acctCats" style="max-height:none">' + rows + '</div>' +
        '<button class="pb" style="margin-top:12px;width:100%" onclick="acctPrefsSave()">حفظ على حسابي</button>' +
        '<div class="acct-note">التنبيهات محفوظة على حسابك، فأي جهاز تدخل منه بجوجل هيلاقي نفس الاختيارات.</div></div>');
    }).catch(function () { toast('تعذّر تحميل التنبيهات'); });
  }

  function acctToggleEn() { var b = document.getElementById('acctEn'); if (b) b.classList.toggle('on'); }

  function acctPrefsSave() {
    var el = document.getElementById('acctEn');
    var on = el && el.classList.contains('on');
    var picked = [].slice.call(document.querySelectorAll('.acct-cat:checked')).map(function (x) { return x.value; });
    api('/v1/prefs', { method: 'PUT', body: { enabled: !!on, sections: picked } }).then(function () {
      try { D.topics = picked; save(); if (window.pushTopics) pushTopics(); } catch (x) {}
      closeSheet(); toast('اتحفظت على حسابك');
    }).catch(function () { toast('تعذّر الحفظ'); });
  }

  function acctPrefsPull() {
    if (!signed()) return Promise.resolve();
    return api('/v1/prefs').then(function (p) {
      if (!p || !p.updated_at) {
        return api('/v1/prefs', { method: 'PUT', body: { enabled: true, sections: localTopics() } }).catch(function () {});
      }
      try { D.topics = Array.isArray(p.sections) ? p.sections.slice() : []; D.notifOff = p.enabled === false; save(); } catch (x) {}
    }).catch(function () {});
  }

  function acctDeleteSheet() {
    window.sheet('<div class="art acct-sheet"><div class="bar"><button onclick="closeSheet()">رجوع</button></div><h3>حذف الحساب</h3>' +
      '<p>هيتحذف حسابك نهائيًا: بيانات الحساب، والمحفوظات، وتنبيهاتك، وكل الجلسات على كل الأجهزة. مفيش رجوع بعد التأكيد.</p>' +
      '<button class="pb" style="width:100%;background:#b91c1c;margin-top:8px" onclick="acctDeleteNow()">تأكيد حذف الحساب</button>' +
      '<p class="mut" style="margin-top:12px;font-size:.85rem">لو عايز تفاصيل أكتر، <a href="https://elsayedabosama1-cmyk.github.io/mirsad-news/delete-account.html" target="_blank" rel="noopener">صفحة حذف الحساب</a>.</p></div>');
  }

  function acctDeleteNow() {
    api('/v1/me', { method: 'DELETE' }).then(function () {
      store(null);
      try { D.saved = []; save(); } catch (x) {}
      closeSheet(); paint(); toast('اتحذف حسابك'); goHome();
    }).catch(function (err) { toast(err && err.message ? err.message : 'تعذّر الحذف'); });
  }

  function acctLogout() {
    api('/v1/auth/logout', { method: 'POST' }).catch(function () {}).then(function () {
      store(null); closeSheet(); paint(); toast('خرجت من حسابك');
    });
  }

  function mount() {
    if (!document.getElementById('acctStyle')) document.body.insertAdjacentHTML('beforeend', STYLE);
    paint();
  }

  load();
  window.acctSheet = acctSheet;
  window.acctSync = acctSync;
  window.acctPrefsSheet = acctPrefsSheet;
  window.acctPrefsSave = acctPrefsSave;
  window.acctToggleEn = acctToggleEn;
  window.acctDeleteSheet = acctDeleteSheet;
  window.acctDeleteNow = acctDeleteNow;
  window.acctLogout = acctLogout;
  window.acctAfterFav = afterFav;

  var _banner = window.banner;
  if (typeof _banner === 'function') { window.banner = function () { var r = _banner.apply(this, arguments); paint(); return r; }; }
  var _fav = window.fav;
  if (typeof _fav === 'function') { window.fav = function (id) { var r = _fav.apply(this, arguments); afterFav(id); return r; }; }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount);
  else mount();

  if (signed()) { setTimeout(function () { acctSync(0); acctPrefsPull(); }, 1200); }
})();
