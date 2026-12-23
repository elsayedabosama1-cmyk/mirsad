package org.mirsad.app

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** الموقع هو مصدر البيانات الوحيد: نفس الملفات اللي الموقع بيقرا منها. */
const val SITE = "https://elsayedabosama1-cmyk.github.io/mirsad-news/"

val Context.store by preferencesDataStore("mirsad")
private val LAST_OK = longPreferencesKey("last_ok_ms")

// ---------- النماذج ----------

data class Reading(
    val id: String,
    val value: Double?,
    val unit: String,
    val observedAt: String,
    val sourceId: String,
    val reliability: String,
    val note: String,
)

data class GoldData(
    val generatedAt: String,
    val rowsTotal: Int,
    val rows: Map<String, Reading>,
    val checkDiff: Double?,
    val checkPct: Double?,
    val overLimit: Boolean,
    val errors: List<String>,
)

data class EgxIndex(
    val key: String,
    val name: String,
    val value: Double?,
    val changePct: Double?,
    val prevClose: Double?,
    val live: Boolean,
    val asOf: String,
)

data class EgxData(
    val updatedAt: String,
    val sessionLabel: String,
    val indices: List<EgxIndex>,
)

data class NewsItem(
    val id: String,
    val title: String,
    val body: String,
    val cat: String,
    val src: String,
    val srcUrl: String,
    val img: String,
    val at: Long,
    val kw: List<String>,
    val gov: String,
    val brand: String,
    val origin: String = "",
    val by: String = "",
)

data class NewsData(
    val version: Int,
    val items: List<NewsItem>,
    val cats: List<String>,
)

data class Update(val name: String, val versionCode: Int, val url: String)

// ---------- التحليل ----------

object Parse {

    fun gold(raw: String): GoldData {
        val o = JSONObject(raw)
        val rows = LinkedHashMap<String, Reading>()
        val arr = o.optJSONArray("latest")
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val r = arr.optJSONObject(i) ?: continue
                val id = r.optString("instrument_id")
                if (id.isEmpty()) continue
                rows[id] = Reading(
                    id = id,
                    value = if (r.isNull("value")) null else r.optDouble("value"),
                    unit = r.optString("unit"),
                    observedAt = r.optString("observed_at"),
                    sourceId = r.optString("source_id"),
                    reliability = r.optString("reliability"),
                    note = r.optString("note"),
                )
            }
        }
        // data/gold.json — نفس الملف اللي صفحة السوق على الموقع بتقرا منه،
        // فالأرقام في التطبيق والموقع بتبقى واحدة بالظبط.
        if (rows.isEmpty() && o.has("gold24")) {
            val at = o.optString("updatedAt")
            val src = o.optString("price_source").ifBlank { "readings" }
            fun add(id: String, key: String, unit: String) {
                if (!o.has(key) || o.isNull(key)) return
                val v = o.optDouble(key, Double.NaN)
                if (v.isNaN()) return
                rows[id] = Reading(id, v, unit, at, src, "quoted", "")
            }
            add("GOLD24K-EGP", "gold24", "EGP")
            add("GOLD22K-EGP", "gold22", "EGP")
            add("GOLD21K-EGP", "gold21", "EGP")
            add("GOLD18K-EGP", "gold18", "EGP")
            add("GOLD14K-EGP", "gold14", "EGP")
            add("GOLDPOUND-EGP", "goldPound", "EGP")
            add("USD-EGP", "usdGoldDollar", "EGP")
        }
        val check = o.optJSONObject("check")
        val errs = ArrayList<String>()
        val ea = o.optJSONArray("errors")
        if (ea != null) for (i in 0 until ea.length()) errs.add(ea.optString(i))
        var diff: Double? = if (check == null || check.isNull("diff")) null else check.optDouble("diff")
        var pct: Double? = if (check == null || check.isNull("pct")) null else check.optDouble("pct")
        var over = check != null && check.optBoolean("over_limit", false)
        val gaps = o.optJSONArray("gaps")
        if (gaps != null) {
            for (i in 0 until gaps.length()) {
                val g = gaps.optJSONObject(i) ?: continue
                val d = g.optDouble("gap_egp", Double.NaN)
                if (d.isNaN()) continue
                val cur = diff
                if (cur == null || d > cur) {
                    diff = d
                    pct = g.optDouble("gap_pct", pct ?: 0.0)
                }
            }
        }
        if (o.has("confirmed")) over = !o.optBoolean("confirmed", true)
        return GoldData(
            generatedAt = o.optString("updatedAt").ifBlank { o.optString("generated_at") },
            rowsTotal = o.optInt("rows_total", rows.size),
            rows = rows,
            checkDiff = diff,
            checkPct = pct,
            overLimit = over,
            errors = errs,
        )
    }

    fun egx(raw: String): EgxData {
        val o = JSONObject(raw)
        val idx = o.optJSONObject("indices")
        val out = ArrayList<EgxIndex>()
        val order = listOf("egx30", "egx70", "egx100")
        if (idx != null) {
            for (k in order) {
                val i = idx.optJSONObject(k) ?: continue
                out.add(
                    EgxIndex(
                        key = k,
                        name = i.optString("name", k.uppercase()),
                        value = if (i.isNull("value")) null else i.optDouble("value"),
                        changePct = if (i.isNull("changePct")) null else i.optDouble("changePct"),
                        prevClose = if (i.isNull("prevClose")) null else i.optDouble("prevClose"),
                        live = i.optBoolean("live", false),
                        asOf = i.optString("asOf"),
                    )
                )
            }
        }
        val session = o.optJSONObject("session")
        return EgxData(
            updatedAt = o.optString("updatedAt"),
            sessionLabel = session?.optString("label").orEmpty(),
            indices = out,
        )
    }

    /** كلمات مفتاحية موسومة في البيانات: h (هاشتاجات) و kw (كلمات مفصولة بفاصلة). */
    private fun tags(n: JSONObject): List<String> {
        val out = ArrayList<String>()
        val h = n.optJSONArray("h")
        if (h != null) for (i in 0 until h.length()) {
            val v = h.optString(i).trim()
            if (v.isNotEmpty() && !out.contains(v)) out.add(v)
        }
        for (part in n.optString("kw").split(',', '،')) {
            val v = part.trim()
            if (v.isNotEmpty() && !out.contains(v)) out.add(v)
        }
        return out
    }

    private fun stripSourceLine(body: String): String = body
        .replace(Regex("(?im)\\n?\\s*المصدر\\s*[:：]\\s*[^\\n]*\\s*$"), "")
        .trim()

    fun news(raw: String, now: Long = System.currentTimeMillis()): NewsData {
        val o = JSONObject(raw)
        val arr = o.optJSONArray("news")
        val items = ArrayList<NewsItem>()
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val n = arr.optJSONObject(i) ?: continue
                val st = n.optString("st")
                val rawAt = n.optLong("at", 0L)
                val importedAt = n.optLong("imported", 0L)
                // RSS records without a publisher timestamp were historically stamped at import time.
                // Treat that timestamp as unknown rather than presenting an old story as breaking news.
                val at = if (n.optString("origin") == "rss" && importedAt > 0L && rawAt == importedAt) 0L else rawAt
                val live = st == "published" || (st == "scheduled" && at in 1..now)
                if (!live) continue
                val title = n.optString("t").trim()
                if (title.isEmpty()) continue
                items.add(
                    NewsItem(
                        id = n.optString("id"),
                        title = title,
                        body = stripSourceLine(n.optString("b").trim()),
                        cat = n.optString("cat").trim(),
                        src = n.optString("src").trim(),
                        srcUrl = n.optString("srcUrl").trim(),
                        img = n.optString("img").trim(),
                        at = at,
                        kw = tags(n),
                        gov = n.optString("gov").trim(),
                        brand = n.optString("brand").trim(),
                        origin = n.optString("origin").trim(),
                        by = n.optString("by").trim(),
                    )
                )
            }
        }
        items.sortByDescending { it.at }
        val cats = ArrayList<String>()
        val home = o.optJSONObject("home")
        val ord = home?.optJSONArray("order")
        if (ord != null) {
            for (i in 0 until ord.length()) {
                val c = ord.optString(i).trim()
                if (c.isNotEmpty()) cats.add(c)
            }
        }
        if (cats.isEmpty()) {
            for (it in items) if (it.cat.isNotEmpty() && !cats.contains(it.cat)) cats.add(it.cat)
        }
        return NewsData(version = o.optInt("version", 0), items = items, cats = cats)
    }
}

// ---------- الشبكة والتخزين ----------

// سبب فشل تحميل البيانات — بيتعرض للمستخدم برسالة مختلفة لكل حالة.
enum class FetchIssue { NO_NETWORK, TIMEOUT, SERVER, DATA }

fun issueOf(e: Throwable): FetchIssue = when (e) {
    is java.net.UnknownHostException -> FetchIssue.NO_NETWORK
    is java.net.ConnectException -> FetchIssue.NO_NETWORK
    is java.net.SocketTimeoutException -> FetchIssue.TIMEOUT
    is java.io.IOException -> FetchIssue.SERVER
    else -> FetchIssue.DATA
}

object Api {
    private const val MAX_BYTES = 12 * 1024 * 1024

    suspend fun text(url: String): String = withContext(Dispatchers.IO) {
        val c = URL(url).openConnection() as HttpURLConnection
        // ملف الأخبار بقى حوالي ١ ميجا، فالمهلة القديمة (١٥/٢٠ ثانية) كانت بتقطع على شبكة موبايل.
        c.connectTimeout = 20000
        c.readTimeout = 45000
        c.setRequestProperty("Cache-Control", "no-store")
        c.setRequestProperty("Accept", "application/json")
        try {
            val code = c.responseCode
            if (code !in 200..299) throw java.io.IOException("HTTP $code")
            val bytes = java.io.ByteArrayOutputStream()
            c.inputStream.use { input ->
                val buf = ByteArray(16 * 1024)
                var total = 0
                while (true) {
                    val n = input.read(buf)
                    if (n < 0) break
                    total += n
                    if (total > MAX_BYTES) throw java.io.IOException("response too large")
                    bytes.write(buf, 0, n)
                }
            }
            bytes.toString("UTF-8")
        } finally {
            c.disconnect()
        }
    }

    suspend fun downloadable(url: String): Boolean = withContext(Dispatchers.IO) {
        val c = URL(url).openConnection() as HttpURLConnection
        c.instanceFollowRedirects = true
        c.requestMethod = "HEAD"
        c.connectTimeout = 15000
        c.readTimeout = 20000
        c.setRequestProperty("Cache-Control", "no-store")
        try {
            val code = c.responseCode
            code in 200..299 && c.contentLengthLong > 0L
        } catch (_: Exception) {
            false
        } finally {
            c.disconnect()
        }
    }
}

class Repo(private val ctx: Context) {

    data class Snapshot(
        val news: NewsData?,
        val gold: GoldData?,
        val egx: EgxData?,
        val fetchedAt: Long,
        val stale: Boolean,
        val errors: List<String>,
        val issues: List<FetchIssue> = emptyList(),
    )

    private val dir = File(ctx.filesDir, "cache").apply { mkdirs() }

    private suspend fun pull(
        name: String,
        url: String,
        errors: MutableList<String>,
        issues: MutableList<FetchIssue>,
        validate: (String) -> Boolean,
    ): String? = withContext(Dispatchers.IO) {
        val target = File(dir, name)
        try {
            val body = Api.text(url + (if (url.contains("?")) "&" else "?") + "t=" + System.currentTimeMillis())
            require(validate(body)) { "Invalid data payload: $name" }

            // Write to a temporary file first. A failed/partial download must never replace
            // the last known-good cache used when the device is offline.
            val temp = File.createTempFile("$name.", ".tmp", dir)
            try {
                temp.writeText(body)
                if (!temp.renameTo(target)) {
                    throw IllegalStateException("Could not commit cache file: $name")
                }
            } finally {
                temp.delete()
            }
            body
        } catch (e: Exception) {
            errors.add(name)
            issues.add(issueOf(e))
            val cached = runCatching { target.takeIf { it.isFile }?.readText() }.getOrNull()
            cached?.takeIf { runCatching { validate(it) }.getOrDefault(false) }
        }
    }

    suspend fun load(): Snapshot {
        val errors = ArrayList<String>()
        val issues = ArrayList<FetchIssue>()
        val newsRaw = pull("news.json", SITE + "data/news.json", errors, issues) { raw ->
            runCatching {
                JSONObject(raw).optJSONArray("news") != null && runCatching { Parse.news(raw); true }.getOrDefault(false)
            }.getOrDefault(false)
        }
        val goldRaw = pull("gold.json", SITE + "data/gold.json", errors, issues) { raw ->
            runCatching { Parse.gold(raw).rows.containsKey("GOLD24K-EGP") }.getOrDefault(false)
        }
        val egxRaw = pull("egx.json", SITE + "data/egx.json", errors, issues) { raw ->
            runCatching { Parse.egx(raw).indices.size == 3 }.getOrDefault(false)
        }

        val news = newsRaw?.let { runCatching { Parse.news(it) }.getOrNull() }
        val gold = goldRaw?.let { runCatching { Parse.gold(it) }.getOrNull() }
        val egx = egxRaw?.let { runCatching { Parse.egx(it) }.getOrNull() }

        val now = System.currentTimeMillis()
        if (errors.isEmpty()) {
            runCatching { ctx.store.edit { it[LAST_OK] = now } }
        }
        val lastOk = runCatching { ctx.store.data.first()[LAST_OK] }.getOrNull() ?: 0L
        val newest = listOf("news.json", "gold.json", "egx.json")
            .map { File(dir, it) }
            .filter { it.exists() }
            .maxOfOrNull { it.lastModified() } ?: 0L
        val fetchedAt = maxOf(lastOk, newest)
        return Snapshot(news, gold, egx, fetchedAt, errors.isNotEmpty(), errors, issues)
    }

    suspend fun checkUpdate(): Update? {
        val manifest = JSONObject(
            Api.text("https://elsayedabosama1-cmyk.github.io/policies/latest.json")
        )
        val app = manifest.optJSONObject("apps")?.optJSONObject("mirsad") ?: return null
        val version = app.optString("version").trim()
        val code = app.optInt("versionCode", 0)
        val apk = app.optString("apk").trim()
        if (version.isEmpty() || code <= 0 || apk.isEmpty()) return null

        val parsedUrl = runCatching { URL(apk) }.getOrNull() ?: return null
        if (parsedUrl.protocol != "https" || parsedUrl.host != "github.com") return null
        if (!parsedUrl.path.contains("/releases/download/")) return null
        if (!Api.downloadable(apk)) return null

        return Update("مرصد $version", code, apk)
    }
}

// ---------- تنسيق ----------

object Fmt {
    private const val TZ = "Africa/Cairo"

    fun parseWhen(s: String?): Long? {
        if (s.isNullOrBlank()) return null
        val t = s.trim().replace(' ', 'T')
        return try {
            when {
                t.endsWith("Z") -> {
                    val f = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", java.util.Locale.US)
                    f.timeZone = java.util.TimeZone.getTimeZone("UTC")
                    f.parse(t.dropLast(1))?.time
                }
                t.length >= 19 -> java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", java.util.Locale.US)
                    .parse(t.substring(0, 19))?.time
                else -> java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).parse(t)?.time
            }
        } catch (e: Exception) {
            null
        }
    }

    private fun fmt(t: Long, pattern: String): String {
        val f = java.text.SimpleDateFormat(pattern, java.util.Locale.US)
        f.timeZone = java.util.TimeZone.getTimeZone(TZ)
        return f.format(java.util.Date(t))
    }

    fun clock(t: Long?): String = if (t == null || t <= 0) "—" else fmt(t, "HH:mm")
    fun stamp(t: Long?): String = if (t == null || t <= 0) "—" else fmt(t, "HH:mm dd/MM")
    fun dayTime(t: Long?): String = if (t == null || t <= 0) "—" else fmt(t, "dd/MM HH:mm")
    fun whenIso(s: String?): String = stamp(parseWhen(s))
    fun clockIso(s: String?): String = clock(parseWhen(s))

    fun num(v: Double?, maxFrac: Int = 2): String {
        if (v == null) return "—"
        val nf = java.text.NumberFormat.getNumberInstance(java.util.Locale.US)
        nf.maximumFractionDigits = maxFrac
        nf.minimumFractionDigits = 0
        return nf.format(v)
    }
}
