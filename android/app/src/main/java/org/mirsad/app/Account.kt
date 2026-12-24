package org.mirsad.app

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.ContextWrapper
import android.content.SharedPreferences
import android.util.Base64
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.exceptions.GetCredentialProviderConfigurationException
import androidx.credentials.exceptions.GetCredentialUnsupportedException
import androidx.credentials.exceptions.NoCredentialException
import androidx.lifecycle.viewModelScope
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.SecureRandom

/**
 * حساب مِرصد: نفس الـAPI ونفس قاعدة البيانات اللي الموقع بيستخدمها.
 * الدخول بمصافحة جوجل الأصلية (Credential Manager)، والجلسة بتتخزن مشفّرة على الجهاز.
 *
 * العقود الكاملة في worker/API-ACCOUNTS.md. ملخص اللي بيهم التطبيق:
 * - كل محاولة دخول بتولّد nonce جديد، بيتبعت لجوجل جوه التوكن، وبيتبعت تاني في نفس الطلب للسيرفر.
 * - السيرفر بيرجّع session token، وكل طلب بعده `Authorization: Bearer <token>`.
 * - الجلسة ٩٠ يوم، وممكن تتلغي (خروج) أو تنتهي؛ الحالتين بيتمسحوا من الجهاز ويطلب دخول جديد.
 */

const val API_BASE = "https://mirsad-readings.elsayedabosama1.workers.dev"

/** الـWeb Client ID — نفس اللي الوركر بيتحقق منه في `aud` (مش الـAndroid Client ID). */
const val WEB_CLIENT_ID = "841131873887-1a9b1ujdtj7ftn3q0196cr5lbhvqikoi.apps.googleusercontent.com"

data class AccountUser(
    val id: String = "",
    val email: String = "",
    val name: String = "",
    val picture: String = "",
)

data class AccountState(
    val checked: Boolean = false,
    val signedIn: Boolean = false,
    val user: AccountUser? = null,
    val favorites: Int = 0,
    val enabled: Boolean = true,
    val sections: List<String> = emptyList(),
    val prefsLoaded: Boolean = false,
    val busy: Boolean = false,
    val error: String? = null,
    val note: String? = null,
)

/** خطأ من الـAPI بشكل موحّد: الكود اللي السيرفر بيرجّعه + رسالة عربية جاهزة للعرض. */
class ApiError(
    val code: String,
    val userMessage: String,
    val retryAfter: Int? = null,
) : Exception(userMessage)

/** الجلسة مشفّرة على الجهاز: مفيش توكن خام على القرص. */
class AccountStore private constructor(private val sp: SharedPreferences) {

    var token: String?
        get() = sp.getString("token", null)
        set(v) {
            val e = sp.edit()
            if (v == null) e.remove("token") else e.putString("token", v)
            e.apply()
        }

    var user: AccountUser?
        get() {
            val raw = sp.getString("user", null) ?: return null
            return runCatching {
                val o = JSONObject(raw)
                AccountUser(
                    id = o.optString("id"),
                    email = o.optString("email"),
                    name = o.optString("name"),
                    picture = o.optString("picture"),
                )
            }.getOrNull()
        }
        set(u) {
            val e = sp.edit()
            if (u == null) e.remove("user") else e.putString(
                "user",
                JSONObject().apply {
                    put("id", u.id); put("email", u.email)
                    put("name", u.name); put("picture", u.picture)
                }.toString(),
            )
            e.apply()
        }

    fun clear() = sp.edit().clear().apply()

    companion object {
        private const val FILE = "mirsad_account"

        @Volatile
        private var cached: AccountStore? = null

        /**
         * بتفتح الجلسة المشفّرة مرة واحدة لكل عملية. لو المفتاح على الجهاز اتغيّر
         * (استرجاع نسخة احتياطية، ريسيت للـkeystore) القراءة بترمي استثناء — بنمسح الملف
         * ونعيد التهيئة عشان التطبيق يفتح عادي ويسأل على دخول جديد، مش يتقفل.
         */
        fun open(ctx: Context): AccountStore {
            cached?.let { return it }
            synchronized(this) {
                cached?.let { return it }
                val app = ctx.applicationContext
                val store = try {
                    create(app)
                } catch (e: Throwable) {
                    runCatching { app.deleteSharedPreferences(FILE) }
                    create(app)
                }
                cached = store
                return store
            }
        }

        private fun create(ctx: Context): AccountStore {
            val sp = EncryptedSharedPreferences.create(
                ctx,
                FILE,
                MasterKey.Builder(ctx).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build(),
                EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
            )
            // قراءة أولى بتفشل لو المفتاح مش مطابق للملف، فبنكتشفها هنا بدري.
            sp.getString("token", null)
            return AccountStore(sp)
        }
    }
}

/** nonce جديد لكل محاولة دخول: ٣٢ بايت عشوائي بترميز base64url (٤٣ حرف). */
internal fun newNonce(): String {
    val bytes = ByteArray(32)
    SecureRandom().nextBytes(bytes)
    return Base64.encodeToString(bytes, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
}

/** الأكواد اللي معناها إن الجلسة ماتت — بنمسحها من الجهاز ونطلب دخول جديد. */
internal fun isSessionDead(code: String?): Boolean =
    code == "unauthorized" || code == "session_expired" || code == "session_revoked"

object AccountApi {
    private fun userFrom(o: JSONObject) = AccountUser(
        id = o.optString("id"),
        email = o.optString("email"),
        name = o.optString("name"),
        picture = o.optString("picture"),
    )

    private fun strList(arr: JSONArray?): List<String> {
        if (arr == null) return emptyList()
        val out = ArrayList<String>()
        for (i in 0 until arr.length()) {
            val v = arr.optString(i)
            if (v.isNotEmpty()) out.add(v)
        }
        return out
    }

    internal fun errorFrom(status: Int, obj: JSONObject): ApiError {
        val err = obj.optJSONObject("error")
        val code = err?.optString("code").orEmpty().ifEmpty { "http_$status" }
        val msg = err?.optString("message").orEmpty().ifEmpty { "تعذّر الاتصال بمِرصد." }
        val ra = err?.optInt("retry_after", -1) ?: -1
        return ApiError(code, msg, if (ra > 0) ra else null)
    }

    private fun req(
        method: String,
        path: String,
        token: String? = null,
        body: JSONObject? = null,
    ): JSONObject {
        val c = URL(API_BASE + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.connectTimeout = 15000
        c.readTimeout = 20000
        c.setRequestProperty("Accept", "application/json")
        if (token != null) c.setRequestProperty("Authorization", "Bearer $token")
        if (body != null) {
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            c.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        }
        val code = c.responseCode
        val stream = if (code in 200..299) c.inputStream else (c.errorStream ?: c.inputStream)
        val text = runCatching { stream?.use { s -> s.readBytes().toString(Charsets.UTF_8) } ?: "" }
            .getOrDefault("")
        c.disconnect()
        val obj = runCatching { JSONObject(text) }.getOrElse { JSONObject() }
        if (code !in 200..299) throw errorFrom(code, obj)
        return obj
    }

    fun signIn(idToken: String, nonce: String): Pair<String, AccountUser> {
        val o = req(
            "POST", "/v1/auth/google",
            body = JSONObject().apply {
                put("id_token", idToken)
                put("nonce", nonce)
            },
        )
        return o.optString("token") to userFrom(o.optJSONObject("user") ?: JSONObject())
    }

    fun me(token: String): Pair<AccountUser, Int> {
        val o = req("GET", "/v1/me", token)
        return userFrom(o.optJSONObject("user") ?: JSONObject()) to o.optInt("favorites_count", 0)
    }

    fun favoriteIds(token: String): List<String> {
        val o = req("GET", "/v1/favorites", token)
        val arr = o.optJSONArray("favorites") ?: return emptyList()
        val out = ArrayList<String>()
        for (i in 0 until arr.length()) {
            val id = arr.optJSONObject(i)?.optString("article_id") ?: ""
            if (id.isNotEmpty()) out.add(id)
        }
        return out
    }

    fun addFavorite(token: String, id: String) {
        req("POST", "/v1/favorites", token, JSONObject().put("article_id", id))
    }

    fun removeFavorite(token: String, id: String) {
        req("DELETE", "/v1/favorites/" + URLEncoder.encode(id, "UTF-8"), token)
    }

    fun prefs(token: String): Pair<Boolean, List<String>> {
        val o = req("GET", "/v1/prefs", token)
        return o.optBoolean("enabled", true) to strList(o.optJSONArray("sections"))
    }

    fun savePrefs(token: String, enabled: Boolean, sections: List<String>) {
        req(
            "PUT", "/v1/prefs", token,
            JSONObject().apply {
                put("enabled", enabled)
                put("sections", JSONArray(sections))
            },
        )
    }

    fun logout(token: String) {
        req("POST", "/v1/auth/logout", token)
    }

    fun deleteAccount(token: String) {
        req("DELETE", "/v1/me", token)
    }
}

// ---------- المصافحة مع جوجل ----------

/** LocalContext في Compose ممكن يبقى wrapper حوالين الـActivity، فبنطلع الـActivity الحقيقية. */
internal fun Context.findActivity(): Activity? {
    var c: Context? = this
    while (c is ContextWrapper) {
        if (c is Activity) return c
        c = c.baseContext
    }
    return null
}

private suspend fun googleIdToken(activity: Activity, nonce: String): String {
    val cm = CredentialManager.create(activity)
    val option = GetGoogleIdOption.Builder()
        .setFilterByAuthorizedAccounts(false)
        .setServerClientId(WEB_CLIENT_ID)
        .setNonce(nonce)
        .setAutoSelectEnabled(false)
        .build()
    val request = GetCredentialRequest.Builder().addCredentialOption(option).build()
    val result = cm.getCredential(context = activity, request = request)
    val cred = result.credential
    if (cred is CustomCredential && cred.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL) {
        return GoogleIdTokenCredential.createFrom(cred.data).idToken
    }
    throw IllegalStateException("نوع بيانات الدخول غير مدعوم.")
}

/**
 * كل فشل بيتحوّل لرسالة عربية مفهومة. الحالات المميزة:
 * مفيش حساب جوجل على الجهاز، خدمات جوجل بلاي قديمة/مش متاحة، المستخدم لغى،
 * والجلسة انتهت — وكل واحدة ليها إجراء مختلف عند المستخدم.
 */
internal fun friendly(e: Throwable): String = when {
    e is GetCredentialCancellationException -> "اتلغى الدخول."
    e is NoCredentialException ->
        "مفيش حساب جوجل متاح على الجهاز. ضيف حساب من إعدادات أندرويد وجرّب تاني."
    e is GetCredentialProviderConfigurationException ->
        "خدمات جوجل بلاي مش متاحة أو قديمة على الجهاز. حدّثها وجرّب تاني."
    e is GetCredentialUnsupportedException -> "الدخول بجوجل مش مدعوم على الجهاز ده."
    e is ApiError -> when {
        isSessionDead(e.code) -> "الجلسة انتهت. سجّل الدخول تاني."
        e.code == "invalid_token" || e.code == "token_expired" -> "توكن جوجل مش صالح. جرّب تاني."
        e.code == "nonce_mismatch" || e.code == "nonce_required" -> "التحقق من جوجل فشل. جرّب تاني."
        e.code == "email_not_verified" -> "إيميل حساب جوجل مش متأكد."
        e.code == "rate_limited" ->
            e.retryAfter?.let { "محاولات كتير. استنى $it ثانية وجرّب تاني." }
                ?: "محاولات كتير. استنى شوية وجرّب تاني."
        e.code == "auth_not_configured" || e.code == "jwks_unavailable" ->
            "خدمة الدخول مش متاحة دلوقتي. جرّب بعد شوية."
        e.code == "delete_incomplete" -> "الحذف ما اكتملش. جرّب تاني أو كلّم الدعم."
        else -> e.userMessage
    }
    e is GetCredentialException -> "تعذّر الدخول بجوجل على الجهاز ده."
    e is java.net.UnknownHostException || e is java.net.SocketTimeoutException ->
        "مفيش اتصال بالنت. اتأكد من الشبكة وجرّب تاني."
    else -> e.message ?: "حصل خطأ."
}

// ---------- ربط الحساب بـAppVm ----------

private fun AppVm.store() = AccountStore.open(getApplication<Application>())

/** بيتنادى مرة عند فتح التطبيق. مبيوقفش حاجة: لو مفيش جلسة، الحالة تبقى «مش داخل» وخلاص. */
fun AppVm.startAccount() {
    viewModelScope.launch {
        val st = try {
            store()
        } catch (e: Throwable) {
            updateAccount {
                it.copy(
                    checked = true, signedIn = false,
                    error = "تعذّر فتح بيانات الجلسة على الجهاز. جرّب تسجيل الدخول من جديد.",
                )
            }
            return@launch
        }
        val tok = st.token
        if (tok == null) {
            updateAccount { it.copy(checked = true, signedIn = false, user = null) }
            return@launch
        }
        updateAccount { it.copy(signedIn = true, user = st.user) }
        try {
            val (u, n) = withContext(Dispatchers.IO) { AccountApi.me(tok) }
            st.user = u
            updateAccount { it.copy(checked = true, signedIn = true, user = u, favorites = n, error = null) }
            loadAccountPrefs()
        } catch (e: Throwable) {
            val code = (e as? ApiError)?.code
            if (isSessionDead(code)) {
                st.clear()
                updateAccount { AccountState(checked = true, error = "الجلسة انتهت. سجّل الدخول تاني.") }
            } else {
                // مشكلة شبكة مثلًا: بنسيب المستخدم داخل ونحاول تاني بعدين.
                updateAccount { it.copy(checked = true) }
            }
        }
    }
}

fun AppVm.signInWithGoogle(activity: Activity) {
    if (account.busy) return
    updateAccount { it.copy(busy = true, error = null, note = null) }
    viewModelScope.launch {
        try {
            val nonce = newNonce()
            val idToken = googleIdToken(activity, nonce)
            val (token, user) = withContext(Dispatchers.IO) { AccountApi.signIn(idToken, nonce) }
            val st = store()
            st.token = token
            st.user = user
            updateAccount {
                it.copy(
                    busy = false, checked = true, signedIn = true, user = user,
                    error = null, note = "تم الدخول",
                )
            }
            syncFavorites()
            loadAccountPrefs()
        } catch (e: Throwable) {
            updateAccount { it.copy(busy = false, error = friendly(e)) }
        }
    }
}

fun AppVm.signOut() {
    val st = runCatching { store() }.getOrNull()
    val tok = st?.token
    st?.clear()
    updateAccount { AccountState(checked = true) }
    if (tok != null) {
        viewModelScope.launch {
            withContext(Dispatchers.IO) { runCatching { AccountApi.logout(tok) } }
        }
    }
}

fun AppVm.deleteAccount() {
    val tok = runCatching { store() }.getOrNull()?.token ?: return
    updateAccount { it.copy(busy = true, error = null) }
    viewModelScope.launch {
        try {
            withContext(Dispatchers.IO) { AccountApi.deleteAccount(tok) }
            runCatching { store() }.getOrNull()?.clear()
            replaceSaved(emptyList())
            updateAccount { AccountState(checked = true, note = "اتحذف حسابك") }
        } catch (e: Throwable) {
            if (isSessionDead((e as? ApiError)?.code)) {
                runCatching { store() }.getOrNull()?.clear()
                updateAccount { AccountState(checked = true, error = "الجلسة انتهت. سجّل الدخول تاني.") }
            } else {
                updateAccount { it.copy(busy = false, error = friendly(e)) }
            }
        }
    }
}

/** نفس سلوك الموقع: اللي على الجهاز بس بيترفع، واللي على الحساب بس بيتنزّل. */
fun AppVm.syncFavorites() {
    val tok = runCatching { store() }.getOrNull()?.token ?: return
    if (account.busy) return
    updateAccount { it.copy(busy = true, error = null, note = null) }
    viewModelScope.launch {
        try {
            val server = withContext(Dispatchers.IO) { AccountApi.favoriteIds(tok) }
            val local = prefs.saved
            val localIds = local.map { it.id }.toSet()
            val serverIds = server.toSet()
            val push = localIds - serverIds
            withContext(Dispatchers.IO) {
                push.forEach { id -> runCatching { AccountApi.addFavorite(tok, id) } }
            }
            // المحفوظ محفوظ بالـid بس على السيرفر، فمحتاجين الأخبار المحمّلة نحوّله لعناصر.
            var pool = state.news?.items ?: emptyList()
            if (pool.isEmpty() && server.any { it !in localIds }) {
                // انتظار فعلي: load() بترمي شغل في كوروتين وترجع فورًا، فالكود اللي
                // بعدها كان بيقرا الأخبار قبل وصولها ويسقط المفضلة من على الجهاز.
                runCatching { loadOnce() }
                pool = state.news?.items ?: emptyList()
            }
            // مفضلات لسه مش في القائمة المحمّلة (خبر قديم أو لسه ما وصلش) بتتحفظ
            // كـ"معلّقة" وتتحاول تاني في المزامنة الجاية، بدل ما تختفي.
            val sp = getApplication<Application>().getSharedPreferences("favorites", Context.MODE_PRIVATE)
            val pending = sp.getStringSet("pending", emptySet())?.toSet() ?: emptySet()
            val wanted = (server.filter { it !in localIds } + pending).distinct()
            val pulled = wanted.mapNotNull { id -> pool.firstOrNull { it.id == id } }
            val stillMissing = wanted.filter { id -> pool.none { it.id == id } }
            withContext(Dispatchers.IO) { sp.edit().putStringSet("pending", stillMissing.toSet()).apply() }
            if (pulled.isNotEmpty()) replaceSaved(pulled + local)
            val total = (localIds + serverIds).size
            updateAccount {
                it.copy(busy = false, favorites = total, note = "المحفوظات متزامنة")
            }
        } catch (e: Throwable) {
            if (isSessionDead((e as? ApiError)?.code)) {
                runCatching { store() }.getOrNull()?.clear()
                updateAccount { AccountState(checked = true, error = "الجلسة انتهت. سجّل الدخول تاني.") }
            } else {
                updateAccount { it.copy(busy = false, error = friendly(e)) }
            }
        }
    }
}

fun AppVm.pushFavorite(id: String, add: Boolean) {
    if (!account.signedIn) return
    val tok = runCatching { store() }.getOrNull()?.token ?: return
    viewModelScope.launch {
        try {
            withContext(Dispatchers.IO) {
                if (add) AccountApi.addFavorite(tok, id) else AccountApi.removeFavorite(tok, id)
            }
            val n = if (add) account.favorites + 1 else (account.favorites - 1).coerceAtLeast(0)
            updateAccount { it.copy(favorites = n) }
        } catch (e: Throwable) {
            if (isSessionDead((e as? ApiError)?.code)) {
                runCatching { store() }.getOrNull()?.clear()
                updateAccount { AccountState(checked = true, error = "الجلسة انتهت. سجّل الدخول تاني.") }
            }
            // غير كده: الحفظ المحلي حصل خلاص، والسيرفر هيتزامن في أول مزامنة.
        }
    }
}

/**
 * مصدر واحد للفلترة: نفس ملف SharedPreferences اللي CheckWorker بيقرا منه.
 * قبل كده كان التطبيق بيحفظ الأقسام على السيرفر بس، وCheckWorker بيقرا مفتاح
 * "topics" محدش بيكتبه أبدًا — فالقائمة كانت دايمًا فاضية، وCheckWorker بيعتبرها
 * "كل الأقسام" وينبّه على أقسام المستخدم ما اختارهاش.
 * قائمة فاضية = كل الأقسام (القاعدة دي مكتوبة صريح في CheckWorker كمان).
 */
fun AppVm.storeNotifTopics(sections: List<String>) {
    val ctx = getApplication<Application>()
    val clean = sections.map { it.trim() }.filter { it.isNotEmpty() }
    viewModelScope.launch(Dispatchers.IO) {
        runCatching {
            ctx.getSharedPreferences("notif", Context.MODE_PRIVATE).edit()
                .putString("topics", clean.joinToString("|"))
                .apply()
        }
    }
}

fun AppVm.loadAccountPrefs() {
    val tok = runCatching { store() }.getOrNull()?.token ?: return
    viewModelScope.launch {
        try {
            val (enabled, sections) = withContext(Dispatchers.IO) { AccountApi.prefs(tok) }
            updateAccount { it.copy(enabled = enabled, sections = sections, prefsLoaded = true) }
            // تفضيلات اتغيّرت من جهاز تاني؟ بنحدّث المحلي على طول.
            storeNotifTopics(sections)
            if (prefs.notif != enabled) setNotif(enabled)
        } catch (e: Throwable) {
            updateAccount { it.copy(prefsLoaded = true) }
        }
    }
}

fun AppVm.saveAccountPrefs(enabled: Boolean, sections: List<String>) {
    val tok = runCatching { store() }.getOrNull()?.token ?: return
    updateAccount { it.copy(busy = true, error = null, note = null) }
    viewModelScope.launch {
        try {
            withContext(Dispatchers.IO) { AccountApi.savePrefs(tok, enabled, sections) }
            updateAccount {
                it.copy(
                    busy = false, enabled = enabled, sections = sections,
                    prefsLoaded = true, note = "اتحفظت على حسابك",
                )
            }
            storeNotifTopics(sections)
            if (prefs.notif != enabled) setNotif(enabled)
        } catch (e: Throwable) {
            updateAccount { it.copy(busy = false, error = friendly(e)) }
        }
    }
}
