package org.mirsad.app

import android.app.Activity
import android.app.Application
import android.content.Context
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialException
import androidx.lifecycle.viewModelScope
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.UUID

/**
 * حساب مِرصد: نفس الـAPI ونفس قاعدة البيانات اللي الموقع بيستخدمها.
 * الدخول بمصافحة جوجل الأصلية (Credential Manager)، والجلسة بتتخزن مشفّرة على الجهاز.
 */

const val API_BASE = "https://mirsad-readings.elsayedabosama1.workers.dev"

/** الـWeb Client ID — نفس اللي الوركر بيتحقق منه في aud. */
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

class ApiError(val code: String, message: String) : Exception(message)

/** الجلسة مشفّرة على الجهاز: مفيش توكن خام على القرص. */
class AccountStore(ctx: Context) {
    private val sp = EncryptedSharedPreferences.create(
        ctx,
        "mirsad_account",
        MasterKey.Builder(ctx).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    )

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
}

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
        if (code !in 200..299) {
            val err = obj.optJSONObject("error")
            throw ApiError(
                err?.optString("code") ?: "http_$code",
                err?.optString("message") ?: "تعذّر الاتصال بمِرصد.",
            )
        }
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

private fun googleIdToken(activity: Activity, nonce: String): String {
    val cm = CredentialManager.create(activity)
    val option = GetGoogleIdOption.Builder()
        .setFilterByAuthorizedAccounts(false)
        .setServerClientId(WEB_CLIENT_ID)
        .setNonce(nonce)
        .setAutoSelectEnabled(false)
        .build()
    val request = GetCredentialRequest.Builder().addCredentialOption(option).build()
    val result = runBlocking { cm.getCredential(context = activity, request = request) }
    val cred = result.credential
    if (cred is CustomCredential && cred.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL) {
        return GoogleIdTokenCredential.createFrom(cred.data).idToken
    }
    throw IllegalStateException("نوع بيانات الدخول غير مدعوم.")
}

private fun friendly(e: Throwable): String = when {
    e is GetCredentialCancellationException -> "اتلغى الدخول."
    e is ApiError -> when (e.code) {
        "unauthorized", "session_expired", "session_revoked" -> "الجلسة انتهت. سجّل الدخول تاني."
        "invalid_token", "token_expired" -> "توكن جوجل مش صالح. جرّب تاني."
        "nonce_mismatch", "nonce_required" -> "التحقق من جوجل فشل. جرّب تاني."
        "email_not_verified" -> "إيميل حساب جوجل مش متأكد."
        "rate_limited" -> "محاولات كتير. استنى شوية وجرّب تاني."
        "auth_not_configured", "jwks_unavailable" -> "خدمة الدخول مش متاحة دلوقتي."
        "delete_incomplete" -> "الحذف ما اكتملش. جرّب تاني أو كلّم الدعم."
        else -> e.message ?: "حصل خطأ."
    }
    e is GetCredentialException -> "تعذّر الدخول بجوجل على الجهاز ده."
    else -> e.message ?: "حصل خطأ."
}

// ---------- ربط الحساب بـAppVm ----------

private fun AppVm.store() = AccountStore(getApplication<Application>())

fun AppVm.startAccount() {
    viewModelScope.launch {
        val st = store()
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
            if (code == "unauthorized" || code == "session_expired" || code == "session_revoked") {
                // مسار الاسترجاع: التوكن بايظ، بيتشال ويطلب دخول جديد.
                st.clear()
                updateAccount { AccountState(checked = true, error = "الجلسة انتهت. سجّل الدخول تاني.") }
            } else {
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
            val nonce = UUID.randomUUID().toString()
            val idToken = withContext(Dispatchers.IO) { googleIdToken(activity, nonce) }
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
    val st = store()
    val tok = st.token
    st.clear()
    updateAccount { AccountState(checked = true) }
    if (tok != null) {
        viewModelScope.launch {
            withContext(Dispatchers.IO) { runCatching { AccountApi.logout(tok) } }
        }
    }
}

fun AppVm.deleteAccount() {
    val tok = store().token ?: return
    updateAccount { it.copy(busy = true, error = null) }
    viewModelScope.launch {
        try {
            withContext(Dispatchers.IO) { AccountApi.deleteAccount(tok) }
            store().clear()
            replaceSaved(emptyList())
            updateAccount { AccountState(checked = true, note = "اتحذف حسابك") }
        } catch (e: Throwable) {
            updateAccount { it.copy(busy = false, error = friendly(e)) }
        }
    }
}

/** نفس سلوك الموقع: اللي على الجهاز بس بيترفع، واللي على الحساب بس بيتنزّل. */
fun AppVm.syncFavorites() {
    val tok = store().token ?: return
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
            val pool = state.news?.items ?: emptyList()
            val pulled = server.filter { it !in localIds }
                .mapNotNull { id -> pool.firstOrNull { it.id == id } }
            if (pulled.isNotEmpty()) replaceSaved(pulled + local)
            val total = (localIds + serverIds).size
            updateAccount {
                it.copy(busy = false, favorites = total, note = "المحفوظات متزامنة")
            }
        } catch (e: Throwable) {
            updateAccount { it.copy(busy = false, error = friendly(e)) }
        }
    }
}

fun AppVm.pushFavorite(id: String, add: Boolean) {
    val tok = store().token ?: return
    if (!account.signedIn) return
    viewModelScope.launch {
        try {
            withContext(Dispatchers.IO) {
                if (add) AccountApi.addFavorite(tok, id) else AccountApi.removeFavorite(tok, id)
            }
            val n = if (add) account.favorites + 1 else (account.favorites - 1).coerceAtLeast(0)
            updateAccount { it.copy(favorites = n) }
        } catch (e: Throwable) {
            if ((e as? ApiError)?.code == "unauthorized") {
                store().clear()
                updateAccount { AccountState(checked = true, error = "الجلسة انتهت. سجّل الدخول تاني.") }
            }
        }
    }
}

fun AppVm.loadAccountPrefs() {
    val tok = store().token ?: return
    viewModelScope.launch {
        try {
            val (enabled, sections) = withContext(Dispatchers.IO) { AccountApi.prefs(tok) }
            updateAccount { it.copy(enabled = enabled, sections = sections, prefsLoaded = true) }
            if (prefs.notif != enabled) setNotif(enabled)
        } catch (e: Throwable) {
            updateAccount { it.copy(prefsLoaded = true) }
        }
    }
}

fun AppVm.saveAccountPrefs(enabled: Boolean, sections: List<String>) {
    val tok = store().token ?: return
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
            if (prefs.notif != enabled) setNotif(enabled)
        } catch (e: Throwable) {
            updateAccount { it.copy(busy = false, error = friendly(e)) }
        }
    }
}
