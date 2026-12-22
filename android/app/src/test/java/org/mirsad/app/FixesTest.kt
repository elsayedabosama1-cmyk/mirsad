package org.mirsad.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * اختبارات إصلاحات الرئيسية: شريط العاجل، «مميز»، وترتيب بلوكات الأقسام.
 * دوال خالصة في Logic.kt، فمحتاجةش جهاز ولا شبكة.
 */
class FixesTest {

    private val now = 1_800_000_000_000L
    private val hour = 3_600_000L
    private val day = 24 * hour

    private fun item(
        id: String,
        cat: String,
        at: Long,
        title: String = "خبر",
        src: String = "مصدر",
        img: String = "",
        origin: String = "rss",
        atGuessed: Boolean = false,
        brand: String = "",
        gov: String = "",
    ) = NewsItem(
        id = id, title = title, body = "", cat = cat, src = src, srcUrl = "",
        img = img, at = at, kw = emptyList(), gov = gov, brand = brand,
        origin = origin, atGuessed = atGuessed, imported = at,
    )

    // ---------- ١. شريط العاجل ----------

    @Test
    fun `عاجل عمره ٢٦ يوم مش بيظهر`() {
        val old = item("a", "عاجل", now - 26 * day, title = "خبر عاجل قديم")
        assertNull(pickUrgent(listOf(old), now))
    }

    @Test
    fun `عاجل عمره ساعة بيظهر`() {
        val fresh = item("b", "عاجل", now - hour, title = "عاجل الآن")
        assertEquals("b", pickUrgent(listOf(fresh), now)?.id)
    }

    @Test
    fun `من غير عاجل بيفضل خبر الموقع على خبر عالمي أحدث`() {
        val global = item("g", "أخبار عالمية", now - hour, title = "خبر عالمي")
        val local = item("l", "أخبار مصر", now - 10 * hour, title = "خبر محلي")
        assertEquals("l", pickUrgent(listOf(global, local), now)?.id)
    }

    @Test
    fun `بيفضل الخبر الأصلي اللي مرصد نشرته`() {
        val rss = item("r", "أخبار مصر", now - hour, title = "من مصدر", origin = "rss")
        val original = item("m", "أخبار مصر", now - 3 * hour, title = "من مرصد", origin = "manual")
        assertEquals("m", pickUrgent(listOf(rss, original), now)?.id)
    }

    @Test
    fun `لو كله عالمي أو أقدم من ٤٨ ساعة الشريط بيختفي`() {
        val global = item("g", "أخبار عربية", now - hour, title = "عربية")
        assertNull(pickUrgent(listOf(global), now))
        val stale = item("s", "أخبار مصر", now - 49 * hour, title = "قديم")
        assertNull(pickUrgent(listOf(stale), now))
    }

    @Test
    fun `بين ٢٤ و٤٨ ساعة بيفضل شغال`() {
        val mid = item("m", "أخبار مصر", now - 30 * hour, title = "بين ٢٤ و٤٨")
        assertEquals("m", pickUrgent(listOf(mid), now)?.id)
    }

    // ---------- ٢. «مميز» ----------

    @Test
    fun `الخبر المجهول التاريخ مايظهرش في مميز لو فيه بديل`() {
        val guessed = item("x", "أخبار مصر", now - hour, img = "https://i/1.jpg", atGuessed = true)
        val known = item("y", "أخبار مصر", now - 2 * hour, img = "https://i/2.jpg")
        assertEquals("y", pickFeatured(listOf(guessed, known), now)?.id)
    }

    // ---------- ٧. ترتيب الأقسام ----------

    @Test
    fun `مميز بيفضل خبر الموقع على خبر عالمي أحدث منه`() {
        val global = item("g", "أخبار عالمية", now - hour, img = "https://i/g.jpg")
        val local = item("l", "أخبار مصر", now - 6 * hour)
        assertEquals("l", pickFeatured(listOf(global, local), now)?.id)
    }

    @Test
    fun `أخبار مصر قبل الأخبار العالمية مهما كان التاريخ`() {
        val items = listOf(
            item("g1", "أخبار عالمية", now - hour),
            item("g2", "أخبار عالمية", now - 2 * hour),
            item("g3", "أخبار عالمية", now - 3 * hour),
            item("e1", "أخبار مصر", now - 5 * hour),
        )
        val cats = listOf("أخبار مصر", "أخبار عالمية")
        val blocks = homeBlocks(items, cats)
        assertEquals("أخبار مصر", blocks.first().first)
        assertEquals(listOf("e1"), blocks.first().second.map { it.id })
    }

    @Test
    fun `الأقسام الفاضية بتتخطى`() {
        val items = listOf(item("a", "رياضة", now - hour))
        val blocks = homeBlocks(items, listOf("عاجل", "أخبار مصر", "رياضة"))
        assertEquals(1, blocks.size)
        assertEquals("رياضة", blocks.first().first)
        assertTrue(blocks.first().second.size == 1)
    }

    @Test
    fun `البلوك بحد أقصى ٤ كروت`() {
        val items = (1..7).map { item("n$it", "أخبار مصر", now - it * hour) }
        val block = homeBlocks(items, listOf("أخبار مصر")).first().second
        assertEquals(4, block.size)
    }
}
