package org.mirsad.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.widget.EditText;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceError;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceResponse;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import androidx.work.Constraints;
import androidx.work.ExistingPeriodicWorkPolicy;
import androidx.work.NetworkType;
import androidx.work.PeriodicWorkRequest;
import androidx.work.WorkManager;
import java.util.concurrent.TimeUnit;

public class MainActivity extends Activity {
    // الصفحة الحية هي الأصل، والنسخة اللي جوّه التطبيق احتياطي لما النت يقطع
    static final String LIVE = "https://elsayedabosama1-cmyk.github.io/mirsad/";
    static final String ASSET_PAGE = "file:///android_asset/index.html";
    // بيانات الموقع الحية (news/market/egx) بتتقرا من مسار الموقع على Pages
    static final String PAGES_DATA = "https://elsayedabosama1-cmyk.github.io/mirsad/data/";
    static final String RAW_DATA_PREFIX = "/elsayedabosama1-cmyk/mirsad/main/data/";
    private WebView web;
    private ValueCallback<Uri[]> fileCb;
    private boolean assetFallback = false;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        WorkManager.getInstance(this).enqueueUniquePeriodicWork("check", ExistingPeriodicWorkPolicy.KEEP,
            new PeriodicWorkRequest.Builder(CheckWorker.class, 15, TimeUnit.MINUTES)
                .setConstraints(new Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build());
        web = new WebView(this);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true); // مطلوب لنسخة assets الاحتياطية فقط
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        if (Build.VERSION.SDK_INT >= 26) s.setSafeBrowsingEnabled(true);
        web.addJavascriptInterface(new Object() {
            @JavascriptInterface
            public void setTopics(String t) {
                getSharedPreferences("notif", MODE_PRIVATE).edit().putString("topics", t == null ? "" : t).apply();
            }

            @JavascriptInterface
            public void saveImage(String b64, String name) {
                try {
                    byte[] data = android.util.Base64.decode(b64, android.util.Base64.DEFAULT);
                    if (Build.VERSION.SDK_INT >= 29) {
                        android.content.ContentValues v = new android.content.ContentValues();
                        v.put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, name);
                        v.put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
                        v.put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, "Pictures/Mirsad");
                        Uri u = getContentResolver().insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v);
                        java.io.OutputStream o = getContentResolver().openOutputStream(u);
                        o.write(data);
                        o.close();
                    } else {
                        java.io.File d = getExternalFilesDir(android.os.Environment.DIRECTORY_PICTURES);
                        d.mkdirs();
                        java.io.FileOutputStream o = new java.io.FileOutputStream(new java.io.File(d, name));
                        o.write(data);
                        o.close();
                    }
                    runOnUiThread(() -> android.widget.Toast.makeText(MainActivity.this, "تم الحفظ في المعرض", android.widget.Toast.LENGTH_SHORT).show());
                } catch (Exception e) {
                    runOnUiThread(() -> android.widget.Toast.makeText(MainActivity.this, "تعذّر حفظ الصورة", android.widget.Toast.LENGTH_SHORT).show());
                }
            }

            @JavascriptInterface
            public void share(String t) {
                Intent i = new Intent(Intent.ACTION_SEND);
                i.setType("text/plain");
                i.putExtra(Intent.EXTRA_TEXT, t);
                startActivity(Intent.createChooser(i, "مشاركة"));
            }
        }, "Android");
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView w, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                if (p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                java.util.ArrayList<String> mt = new java.util.ArrayList<>();
                if (p.getAcceptTypes() != null) for (String t : p.getAcceptTypes()) if (t != null && t.contains("/")) mt.add(t);
                if (!mt.isEmpty()) i.putExtra(Intent.EXTRA_MIME_TYPES, mt.toArray(new String[0]));
                try { startActivityForResult(i, 2); } catch (Exception e) { fileCb = null; cb.onReceiveValue(null); return false; }
                return true;
            }
            @Override
            public boolean onJsConfirm(WebView w, String u, String m, JsResult r) {
                new AlertDialog.Builder(MainActivity.this).setMessage(m)
                    .setPositiveButton("تأكيد", (d, k) -> r.confirm())
                    .setNegativeButton("إلغاء", (d, k) -> r.cancel())
                    .setOnCancelListener(d -> r.cancel()).show();
                return true;
            }
            @Override
            public boolean onJsAlert(WebView w, String u, String m, JsResult r) {
                new AlertDialog.Builder(MainActivity.this).setMessage(m)
                    .setPositiveButton("تمام", (d, k) -> r.confirm())
                    .setOnCancelListener(d -> r.confirm()).show();
                return true;
            }
            @Override
            public boolean onJsPrompt(WebView w, String u, String m, String def, JsPromptResult r) {
                EditText et = new EditText(MainActivity.this);
                if (def != null) et.setText(def);
                new AlertDialog.Builder(MainActivity.this).setMessage(m).setView(et)
                    .setPositiveButton("تأكيد", (d, k) -> r.confirm(et.getText().toString()))
                    .setNegativeButton("إلغاء", (d, k) -> r.cancel())
                    .setOnCancelListener(d -> r.cancel()).show();
                return true;
            }
        });
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                // لا نسمح إلا بموقع مرصد المحدد أو صفحة النسخة المحلية المضمّنة.
                if (isTrustedWebUrl(u) || ASSET_PAGE.equals(u.toString())) return false;
                // امنع الإطارات الخارجية؛ الروابط الخارجية في الصفحة الرئيسية تفتح بالمتصفح.
                if (r.isForMainFrame() && ("https".equals(u.getScheme()) || "http".equals(u.getScheme()))) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
                }
                return true;
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest req) {
                // الصفحة بتطلب data/*.json من raw.githubusercontent؛ بنرد عليها من مسار الموقع
                // على Pages بدل الريبو، عشان التطبيق يقرا نفس اللي الموقع بيقراه.
                Uri u = req.getUrl();
                String host = u.getHost() == null ? "" : u.getHost();
                String path = u.getPath() == null ? "" : u.getPath();
                if ("https".equals(u.getScheme()) && "raw.githubusercontent.com".equals(host)
                        && path.startsWith(RAW_DATA_PREFIX) && !path.contains("..")
                        && path.matches("/elsayedabosama1-cmyk/mirsad/main/data/[A-Za-z0-9_-]+\\.json")) {
                    String file = path.substring(path.lastIndexOf('/') + 1);
                    String query = u.getEncodedQuery();
                    String live = PAGES_DATA + file + (query == null ? "" : "?" + query);
                    try {
                        HttpURLConnection c = (HttpURLConnection) new URL(live).openConnection();
                        c.setConnectTimeout(8000);
                        c.setReadTimeout(8000);
                        c.setRequestProperty("Cache-Control", "no-store");
                        int code = c.getResponseCode();
                        if (code >= 200 && code < 300) {
                            return new WebResourceResponse("application/json", "UTF-8", c.getInputStream());
                        }
                    } catch (Exception ignored) { }
                    return null;
                }
                return null;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                // شريط الأرقام (الدهب/الدولار) من data/market.json — الموقع نفسه مش بيعرضه
                if (!(isTrustedWebUrl(Uri.parse(url)) || url.startsWith("file:///android_asset/"))) return;
                try {
                    InputStream in = getResources().openRawResource(R.raw.mirsad_extras);
                    ByteArrayOutputStream bo = new ByteArrayOutputStream();
                    byte[] buf = new byte[4096];
                    int n;
                    while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
                    in.close();
                    v.evaluateJavascript(bo.toString("UTF-8"), null);
                } catch (Exception ignored) { }
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                // مفيش نت أو الموقع وقع: نرجع للنسخة المحفوظة جوّه التطبيق بدل شاشة خطأ
                if (r.isForMainFrame() && !assetFallback) {
                    assetFallback = true;
                    v.loadUrl(ASSET_PAGE);
                }
            }
        });
        if (b == null) web.loadUrl(LIVE);
        else web.restoreState(b);
    }

    private static boolean isTrustedWebUrl(Uri u) {
        return u != null && "https".equals(u.getScheme())
            && "elsayedabosama1-cmyk.github.io".equals(u.getHost())
            && (u.getPort() == -1 || u.getPort() == 443);
    }

    @Override
    protected void onActivityResult(int req, int res, Intent d) {
        super.onActivityResult(req, res, d);
        if (req == 2 && fileCb != null) {
            fileCb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, d));
            fileCb = null;
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle o) { super.onSaveInstanceState(o); web.saveState(o); }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.goBack&&window.goBack()", v -> {
            if (!"true".equals(v)) {
                if (web.canGoBack()) web.goBack(); else finish();
            }
        });
    }
}
