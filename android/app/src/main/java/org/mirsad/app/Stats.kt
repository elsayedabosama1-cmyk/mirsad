package org.mirsad.app

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/** كل رقم هنا محسوب من الأخبار المحفوظة. مفيش تقدير ولا رقم مخترع. */
object Stats {

    fun match(items: List<NewsItem>, term: String): List<NewsItem> {
        val t = term.trim()
        if (t.isEmpty()) return emptyList()
        return items.filter {
            it.title.contains(t, true) || it.body.contains(t, true) || it.cat.contains(t, true) ||
                it.kw.any { k -> k.contains(t, true) }
        }
    }

    fun byCat(items: List<NewsItem>): List<Pair<String, Int>> =
        items.filter { it.cat.isNotEmpty() }.groupingBy { it.cat }.eachCount()
            .toList().sortedByDescending { it.second }

    fun bySource(items: List<NewsItem>): List<Pair<String, Int>> =
        items.filter { it.src.isNotEmpty() }.groupingBy { it.src }.eachCount()
            .toList().sortedByDescending { it.second }

    fun byGov(items: List<NewsItem>): List<Pair<String, Int>> =
        items.filter { it.gov.isNotEmpty() }.groupingBy { it.gov }.eachCount()
            .toList().sortedByDescending { it.second }

    fun keywords(items: List<NewsItem>, limit: Int = 20): List<Pair<String, Int>> {
        val counts = HashMap<String, Int>()
        for (n in items) for (k in n.kw) {
            if (k.length < 3) continue
            counts[k] = (counts[k] ?: 0) + 1
        }
        return counts.toList().sortedByDescending { it.second }.take(limit)
    }

    fun since(items: List<NewsItem>, fromMs: Long): List<NewsItem> = items.filter { it.at >= fromMs }

    fun byDay(items: List<NewsItem>, days: Int): List<Pair<String, Int>> {
        val f = SimpleDateFormat("dd/MM", Locale.US)
        f.timeZone = TimeZone.getTimeZone("Africa/Cairo")
        val out = ArrayList<Pair<String, Int>>()
        val cal = java.util.Calendar.getInstance(TimeZone.getTimeZone("Africa/Cairo"))
        cal.set(java.util.Calendar.HOUR_OF_DAY, 0)
        cal.set(java.util.Calendar.MINUTE, 0)
        cal.set(java.util.Calendar.SECOND, 0)
        cal.set(java.util.Calendar.MILLISECOND, 0)
        for (i in 0 until days) {
            val start = cal.timeInMillis
            val end = start + 24L * 60 * 60 * 1000
            out.add(f.format(Date(start)) to items.count { it.at in start until end })
            cal.add(java.util.Calendar.DAY_OF_YEAR, -1)
        }
        return out.reversed()
    }

    /** الأكثر تغطية: أكتر المصادر اللي نشرت في آخر ٤٨ ساعة. مفيش هنا أي قياس قراءة أو تداول. */
    fun topCoverage(items: List<NewsItem>, hours: Int = 48, limit: Int = 5): List<Pair<String, Int>> {
        val from = System.currentTimeMillis() - hours * 3600_000L
        return bySource(items.filter { it.at >= from }).take(limit)
    }
}
