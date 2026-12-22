package org.mirsad.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * الاختبارات دي بتشتغل على ملفات البيانات الحقيقية بتاعة الموقع في مجلد data،
 * مش على بيانات مكتوبة في الكود، عشان تتأكد إن التطبيق بيقرا نفس اللي الموقع بيقراه.
 */
class ParsingTest {

    private fun data(name: String): String {
        val dir = System.getProperty("mirsad.data.dir") ?: "../../data"
        val f = File(dir, name)
        assertTrue("ملف البيانات مش موجود: ${f.absolutePath}", f.exists())
        return f.readText()
    }

    @Test
    fun newsParsesRealFile() {
        val d = Parse.news(data("news.json"))
        assertTrue("مفيش أخبار", d.items.size > 100)
        assertTrue("مفيش أقسام", d.cats.isNotEmpty())
        val first = d.items.first()
        assertTrue("عنوان فاضي", first.title.isNotEmpty())
        assertTrue("وقت غلط", first.at > 1_500_000_000_000L)
        for (i in 1 until d.items.size) {
            assertTrue("الترتيب مش تنازلي", d.items[i - 1].at >= d.items[i].at)
        }
    }

    @Test
    fun rssImportTimestampIsNotTreatedAsPublicationTime() {
        val raw = """{"version":1,"news":[{"id":"old","t":"خبر قديم","b":"ملخص الخبر\\n\\nالمصدر: مصدر الخبر","cat":"أخبار مصر","src":"مصدر الخبر","srcUrl":"https://example.com/a","at":1700000000000,"imported":1700000000000,"origin":"rss","st":"published"},{"id":"fresh","t":"خبر حديث","b":"تفاصيل","cat":"أخبار مصر","src":"مصدر آخر","at":1700000001000,"imported":1700000002000,"origin":"rss","st":"published"}]}"""
        val parsed = Parse.news(raw, now = 1800000000000L)
        assertEquals(0L, parsed.items.first { it.id == "old" }.at)
        assertEquals("ملخص الخبر", parsed.items.first { it.id == "old" }.body)
        assertEquals(1700000001000L, parsed.items.first { it.id == "fresh" }.at)
    }

    @Test
    fun goldReadingsParseRealFile() {
        val g = Parse.gold(data("gold-readings.json"))
        assertTrue("مفيش قراءات", g.rows.isNotEmpty())
        val k24 = g.rows["GOLD24K-EGP"]
        assertNotNull("مفيش عيار ٢٤", k24)
        assertTrue("قيمة عيار ٢٤ غلط", (k24!!.value ?: 0.0) > 1000.0)
        assertTrue("وقت القراءة فاضي", k24.observedAt.isNotEmpty())
        assertTrue("المصدر فاضي", k24.sourceId.isNotEmpty())
        assertEquals("عيار ٢٤ المفروض مقروء", "quoted", k24.reliability)
        val k21 = g.rows["GOLD21K-EGP"]
        assertNotNull("مفيش عيار ٢١", k21)
        assertTrue("موثوقية عيار ٢١ غير معروفة", k21!!.reliability in setOf("quoted", "derived"))
        assertTrue("العملات ناقصة", g.rows.containsKey("USD-EGP"))
    }

    @Test
    fun egxParsesRealFile() {
        val e = Parse.egx(data("egx.json"))
        assertEquals(3, e.indices.size)
        assertTrue(e.updatedAt.isNotEmpty())
        assertTrue((e.indices.first().value ?: 0.0) > 0.0)
    }

    @Test
    fun savedItemsRoundTrip() {
        val n = Parse.news(data("news.json")).items.first()
        val restored = savedFromJson("[" + n.toJson() + "]")
        assertEquals(1, restored.size)
        assertEquals(n.id, restored[0].id)
        assertEquals(n.title, restored[0].title)
        assertEquals(n.at, restored[0].at)
    }

    @Test
    fun statsAreComputedFromItemsOnly() {
        val items = Parse.news(data("news.json")).items
        val cats = Stats.byCat(items)
        assertEquals(items.size, cats.sumOf { it.second })
        assertTrue(cats.first().second >= cats.last().second)
        val srcs = Stats.bySource(items)
        assertTrue(srcs.isNotEmpty())
        val match = Stats.match(items, items.first().title.take(12))
        assertTrue(match.isNotEmpty())
    }
}
