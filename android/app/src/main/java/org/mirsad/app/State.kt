package org.mirsad.app

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

data class UiState(
    val loading: Boolean = true,
    val news: NewsData? = null,
    val gold: GoldData? = null,
    val fetchedAt: Long = 0L,
    val stale: Boolean = false,
    val errors: List<String> = emptyList(),
    val issues: List<FetchIssue> = emptyList(),
)

data class Prefs(
    val theme: ThemeMode = ThemeMode.SYSTEM,
    val fontScale: Float = 1f,
    val notif: Boolean = true,
    val saved: List<NewsItem> = emptyList(),
    val watch: List<String> = emptyList(),
    val lastSeenAt: Long = 0L,
)

private val K_THEME = stringPreferencesKey("theme")
private val K_FONT = floatPreferencesKey("font")
private val K_NOTIF = booleanPreferencesKey("notif")
private val K_SAVED = stringPreferencesKey("saved")
private val K_WATCH = stringPreferencesKey("watch")
private val K_SEEN = longPreferencesKey("seen")

fun NewsItem.toJson(): String = JSONObject().apply {
    put("id", id); put("t", title); put("b", body); put("cat", cat)
    put("src", src); put("srcUrl", srcUrl); put("img", img); put("at", at)
    put("kw", JSONArray(kw)); put("gov", gov); put("brand", brand)
}.toString()

fun savedFromJson(raw: String?): List<NewsItem> {
    if (raw.isNullOrBlank()) return emptyList()
    return try {
        val arr = JSONArray(raw)
        (0 until arr.length()).mapNotNull { i ->
            val o = arr.optJSONObject(i) ?: return@mapNotNull null
            val kws = ArrayList<String>()
            val ka = o.optJSONArray("kw")
            if (ka != null) for (k in 0 until ka.length()) kws.add(ka.optString(k))
            NewsItem(
                id = o.optString("id"), title = o.optString("t"), body = o.optString("b"),
                cat = o.optString("cat"), src = o.optString("src"), srcUrl = o.optString("srcUrl"),
                img = o.optString("img"), at = o.optLong("at"), kw = kws,
                gov = o.optString("gov"), brand = o.optString("brand"),
            )
        }
    } catch (e: Exception) {
        emptyList()
    }
}

class AppVm @JvmOverloads constructor(app: Application, private val autoLoad: Boolean = true) : AndroidViewModel(app) {
    private val repo = Repo(app)

    var state by mutableStateOf(UiState())
        private set
    var prefs by mutableStateOf(Prefs())
        private set
    var update by mutableStateOf<Update?>(null)
        private set
    var updateMsg by mutableStateOf<String?>(null)
        private set

    /** حالة الحساب: نفس الـAPI ونفس قاعدة البيانات اللي الموقع بيستخدمها. */
    var account by mutableStateOf(AccountState())
        private set

    internal fun updateAccount(f: (AccountState) -> AccountState) { account = f(account) }

    init {
        if (autoLoad) {
            viewModelScope.launch { loadPrefs() }
            load()
            // اختياري بالكامل: لو مفيش جلسة أو الشبكة واقعة، التطبيق بيفتح عادي.
            startAccount()
        }
    }

    /** للاختبارات والصور فقط: تثبيت حالة معروفة بدون شبكة. */
    fun setPreviewState(news: NewsData?, gold: GoldData?) {
        state = state.copy(
            loading = false, news = news, gold = gold,
            fetchedAt = System.currentTimeMillis(), stale = false,
        )
    }

    private suspend fun loadPrefs() {
        val p = runCatching { getApplication<Application>().store.data.first() }.getOrNull() ?: return
        prefs = Prefs(
            theme = when (p[K_THEME]) {
                "light" -> ThemeMode.LIGHT
                "dark" -> ThemeMode.DARK
                else -> ThemeMode.SYSTEM
            },
            fontScale = p[K_FONT] ?: 1f,
            notif = p[K_NOTIF] ?: true,
            saved = savedFromJson(p[K_SAVED]),
            watch = (p[K_WATCH] ?: "").split('|').filter { it.isNotBlank() },
            lastSeenAt = p[K_SEEN] ?: 0L,
        )
        // الإشعارات بتتظبط على مستوى التطبيق مع كل تشغيل، مش لما المستخدم يفتح
        // الإعدادات ويلعب في المفتاح. من غير السطر ده الفحص الدوري ما بيتسجّلش
        // خالص على تثبيت جديد، فمافيش تنبيهات مهما كان المفتاح مفعّل.
        Notifier.apply(getApplication(), prefs.notif)
    }

    /** تحميل قابل للانتظار — أي كود محتاج الأخبار قبل ما يكمّل بيستنى ده. */
    internal suspend fun loadOnce() {
        val snap = withContext(Dispatchers.IO) { repo.load() }
        state = state.copy(
            loading = false, news = snap.news, gold = snap.gold, fetchedAt = snap.fetchedAt,
            stale = snap.stale, errors = snap.errors, issues = snap.issues,
        )
    }

    fun load(force: Boolean = false) {
        viewModelScope.launch {
            if (force) state = state.copy(loading = true)
            loadOnce()
        }
    }

    fun setTheme(m: ThemeMode) {
        prefs = prefs.copy(theme = m)
        viewModelScope.launch {
            getApplication<Application>().store.edit {
                it[K_THEME] = when (m) { ThemeMode.LIGHT -> "light"; ThemeMode.DARK -> "dark"; else -> "system" }
            }
        }
    }

    fun setFont(v: Float) {
        prefs = prefs.copy(fontScale = v)
        viewModelScope.launch { getApplication<Application>().store.edit { it[K_FONT] = v } }
    }

    fun setNotif(on: Boolean) {
        prefs = prefs.copy(notif = on)
        viewModelScope.launch { getApplication<Application>().store.edit { it[K_NOTIF] = on } }
        Notifier.apply(getApplication(), on)
    }

    fun toggleSave(n: NewsItem) {
        val list = prefs.saved.toMutableList()
        val i = list.indexOfFirst { it.id == n.id }
        if (i >= 0) list.removeAt(i) else list.add(0, n)
        prefs = prefs.copy(saved = list)
        viewModelScope.launch {
            val arr = JSONArray()
            list.forEach { arr.put(JSONObject(it.toJson())) }
            getApplication<Application>().store.edit { it[K_SAVED] = arr.toString() }
        }
        // نفس سلوك الموقع: كل حفظ أو إلغاء حفظ بيتنقل للحساب فورًا لو داخل.
        pushFavorite(n.id, add = i < 0)
    }

    internal fun replaceSaved(list: List<NewsItem>) {
        prefs = prefs.copy(saved = list)
        viewModelScope.launch {
            val arr = JSONArray()
            list.forEach { arr.put(JSONObject(it.toJson())) }
            getApplication<Application>().store.edit { it[K_SAVED] = arr.toString() }
        }
    }

    fun isSaved(id: String): Boolean = prefs.saved.any { it.id == id }

    fun addWatch(term: String) {
        val t = term.trim()
        if (t.isEmpty() || prefs.watch.contains(t)) return
        val list = prefs.watch + t
        prefs = prefs.copy(watch = list)
        viewModelScope.launch {
            getApplication<Application>().store.edit { it[K_WATCH] = list.joinToString("|") }
        }
    }

    fun removeWatch(term: String) {
        val list = prefs.watch - term
        prefs = prefs.copy(watch = list)
        viewModelScope.launch {
            getApplication<Application>().store.edit { it[K_WATCH] = list.joinToString("|") }
        }
    }

    fun markSeen() {
        val now = System.currentTimeMillis()
        prefs = prefs.copy(lastSeenAt = now)
        viewModelScope.launch { getApplication<Application>().store.edit { it[K_SEEN] = now } }
    }

    fun checkUpdate() {
        viewModelScope.launch {
            updateMsg = "بيفحص…"
            update = try {
                val u = repo.checkUpdate()
                updateMsg = when {
                    u == null -> "مفيش نسخة منشورة على GitHub."
                    u.versionCode <= BuildConfig.VERSION_CODE -> "عندك أحدث نسخة (${BuildConfig.VERSION_NAME})."
                    else -> "فيه نسخة أحدث: ${u.name}"
                }
                u
            } catch (e: Exception) {
                updateMsg = "تعذّر الفحص: ${e.message}"
                null
            }
        }
    }
}

object Notifier {
    fun apply(ctx: android.content.Context, on: Boolean) {
        val wm = androidx.work.WorkManager.getInstance(ctx)
        if (!on) {
            wm.cancelUniqueWork("check")
            return
        }
        val req = androidx.work.PeriodicWorkRequest.Builder(CheckWorker::class.java, 15, java.util.concurrent.TimeUnit.MINUTES)
            .setConstraints(
                androidx.work.Constraints.Builder()
                    .setRequiredNetworkType(androidx.work.NetworkType.CONNECTED).build()
            ).build()
        wm.enqueueUniquePeriodicWork("check", androidx.work.ExistingPeriodicWorkPolicy.KEEP, req)
    }
}
