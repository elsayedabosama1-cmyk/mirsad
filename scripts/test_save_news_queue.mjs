// اختبار سلوكي لدالة الحفظ في لوحة الإدارة: أي حالة غير منشورة تروح لطابور المراجعة،
// ومفيش أي كتابة على news.json في الحالة دي.
//
// بنستخرج نص saveNews من index.html ونشغّله في بيئة معزولة بدوال وهمية، لأن الصفحة
// نفسها محتاجة متصفح وجلسة مالك.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const start = html.indexOf('async function saveNews(){');
const end = html.indexOf('function shrink(f,m){', start);
if (start < 0 || end < 0) throw new Error('مش لاقي saveNews في index.html');
const source = html.slice(start, end).trim();

let pass = 0, fail = 0;
const check = (name, ok, extra) => {
  if (ok) { pass++; console.log('ok   ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + JSON.stringify(extra) : '')); }
};

function harness(form, opts = {}) {
  const calls = { mutate: [], pushQueue: [], save: 0, render: 0, toast: [] };
  const sandbox = {
    collect: () => ({ t: 'عنوان الخبر', b: 'نص الخبر', cat: 'أخبار مصر', src: '', au: '', gov: '', kw: '', vid: '', srcUrl: '', note: '', brand: '', an: '', img: '', imgs: [], fb: [], ...form }),
    toast: (m) => calls.toast.push(m),
    gn: () => (opts.edit ? { id: opts.edit, st: 'published' } : null),
    dup: () => false,
    now: () => 1700000000000,
    $: () => ({ disabled: false, textContent: '' }),
    D: { me: 'محرر', drafts: [] },
    S: { edit: opts.edit || null, fromInbox: opts.fromInbox || null, vfile: null, img: '', imgs: [] },
    USR: { email: 'e@x', name: 'محرر' },
    upImg: async () => '',
    upVid: async () => '',
    mutate: async (fn, msg) => { calls.mutate.push(msg); },
    pushQueue: async (item) => { calls.pushQueue.push(item); return opts.queueOk !== false; },
    mutF: async () => {},
    AD: { review: {} },
    localStorage: { removeItem() {} },
    navigator: { onLine: true },
    confirm: () => true,
    save: () => { calls.save++; },
    render: () => { calls.render++; },
  };
  vm.createContext(sandbox);
  vm.runInContext(source + '\n;globalThis.__saveNews = saveNews;', sandbox);
  return { run: () => sandbox.__saveNews(), calls };
}

// 1) حفظ خبر جديد للمراجعة: طابور فقط، وصفر كتابة على news.json
let h = harness({ mode: 'review' });
await h.run();
check('حفظ بحالة review بيروح للطابور', h.calls.pushQueue.length === 1, h.calls.pushQueue.length);
check('العنصر المحفوظ حالته review', h.calls.pushQueue[0] && h.calls.pushQueue[0].st === 'review', h.calls.pushQueue[0] && h.calls.pushQueue[0].st);
check('مفيش أي كتابة على news.json', h.calls.mutate.length === 0, h.calls.mutate);
check('رسالة النجاح بتقول طابور المراجعة', String(h.calls.toast.pop() || '').includes('طابور'), h.calls.toast);

// 2) النشر المباشر: ملف news.json فقط، ومفيش طابور
h = harness({ mode: 'now' });
await h.run();
check('النشر العادي بيكتب في news.json', h.calls.mutate.length === 1, h.calls.mutate);
check('النشر العادي مش بيروح للطابور', h.calls.pushQueue.length === 0, h.calls.pushQueue.length);

// 3) الجدولة: طابور كمان (حالة scheduled مش منشورة)
h = harness({ mode: 'later', when: '2099-01-01T10:00' });
await h.run();
check('الجدولة بتروح للطابور', h.calls.pushQueue.length === 1 && h.calls.pushQueue[0].st === 'scheduled', h.calls.pushQueue[0] && h.calls.pushQueue[0].st);
check('الجدولة مش بتكتب على news.json', h.calls.mutate.length === 0, h.calls.mutate);

// 4) لو دفع الطابور فشل: مفيش كتابة على news.json كمان
h = harness({ mode: 'review' }, { queueOk: false });
await h.run();
check('فشل الطابور ما بيكتبش على news.json', h.calls.mutate.length === 0, h.calls.mutate);
check('فشل الطابور بيظهر كخطأ', String(h.calls.toast.join(' ') || '').includes('تعذّر'), h.calls.toast);

// 5) تعديل خبر موجود (old) بحالة review: بيفضل على مسار الملف زي الأول
h = harness({ mode: 'review' }, { edit: 'n1' });
await h.run();
check('تعديل خبر موجود بيمشي على مسار الملف', h.calls.mutate.length === 1, h.calls.mutate);

console.log(`\n${pass} نجح، ${fail} فشل`);
process.exit(fail ? 1 : 0);
