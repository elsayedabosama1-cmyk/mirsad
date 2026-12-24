package org.mirsad.app

import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.NoCredentialException
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import java.net.SocketTimeoutException

/**
 * اختبارات الجزء اللي مش محتاج جهاز ولا شبكة: شكل الـnonce، وتحويل أخطاء السيرفر
 * وجودل جوجل لرسائل عربية مفهومة. المصافحة نفسها بتتأكد على جهاز حقيقي.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [33])
class AccountTest {

    private val allowed = Regex("^[A-Za-z0-9_-]{16,128}$")

    @Test
    fun nonceIsUrlSafeAndLongEnough() {
        repeat(50) {
            val n = newNonce()
            assertTrue("nonce: $n", allowed.matches(n))
            assertEquals(43, n.length)
        }
    }

    @Test
    fun nonceIsFreshEveryAttempt() {
        val seen = HashSet<String>()
        repeat(200) { seen.add(newNonce()) }
        assertEquals(200, seen.size)
    }

    @Test
    fun serverErrorIsParsedWithCodeMessageAndRetryAfter() {
        val e = AccountApi.errorFrom(
            429,
            JSONObject(
                """{"error":{"code":"rate_limited","message":"محاولات كتير","retry_after":590}}"""
            ),
        )
        assertEquals("rate_limited", e.code)
        assertEquals("محاولات كتير", e.userMessage)
        assertEquals(590, e.retryAfter)
    }

    @Test
    fun serverErrorWithoutBodyFallsBackToStatusCode() {
        val e = AccountApi.errorFrom(502, JSONObject())
        assertEquals("http_502", e.code)
        assertNull(e.retryAfter)
        assertTrue(e.userMessage.isNotEmpty())
    }

    @Test
    fun deadSessionCodesAreDetected() {
        assertTrue(isSessionDead("unauthorized"))
        assertTrue(isSessionDead("session_expired"))
        assertTrue(isSessionDead("session_revoked"))
        assertFalse(isSessionDead("invalid_token"))
        assertFalse(isSessionDead(null))
    }

    @Test
    fun sessionExpiryAsksForSignInAgain() {
        val msg = friendly(ApiError("session_expired", "الجلسة انتهت."))
        assertTrue(msg, msg.contains("سجّل الدخول تاني"))
    }

    @Test
    fun rateLimitMessageCarriesTheWaitTime() {
        val msg = friendly(ApiError("rate_limited", "محاولات كتير", retryAfter = 590))
        assertTrue(msg, msg.contains("590"))
    }

    @Test
    fun rateLimitWithoutRetryAfterStillHasAMessage() {
        val msg = friendly(ApiError("rate_limited", "محاولات كتير"))
        assertTrue(msg, msg.contains("استنى"))
    }

    @Test
    fun authNotConfiguredIsNotReportedAsTheUsersFault() {
        val msg = friendly(ApiError("auth_not_configured", "مش متاح"))
        assertTrue(msg, msg.contains("مش متاحة دلوقتي"))
    }

    @Test
    fun cancellationIsNotAnError() {
        assertEquals("اتلغى الدخول.", friendly(GetCredentialCancellationException()))
    }

    @Test
    fun missingGoogleAccountHasItsOwnInstruction() {
        val msg = friendly(NoCredentialException())
        assertTrue(msg, msg.contains("مفيش حساب جوجل"))
    }

    @Test
    fun offlineIsDistinguishedFromServerErrors() {
        val msg = friendly(SocketTimeoutException("timeout"))
        assertTrue(msg, msg.contains("مفيش اتصال بالنت"))
    }

    @Test
    fun unknownApiErrorShowsTheServerMessage() {
        val msg = friendly(ApiError("internal", "حصل خطأ مؤقت في السيرفر."))
        assertEquals("حصل خطأ مؤقت في السيرفر.", msg)
    }
}
