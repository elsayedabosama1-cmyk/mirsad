package org.mirsad.app

/**
 * قواعد العرض المشتركة في الرئيسية — دوال خالصة عشان تتغطى باختبارات وحدة.
 *
 * نفس قواعد الموقع: شريط العاجل بنافذة ٢٤ ساعة ثم ٤٨ ساعة ثم يختفي، و«مميز» بيفضّل
 * الأخبار الحديثة اللي عندها صورة، وبلوكات الأقسام بترتيب `home.order` مش بالترتيب الزمني.
 */

/** أقسام الأخبار العالمية/الوكالات — مش «أخبار الموقع نفسه» في شريط العاجل. */
internal val GLOBAL_CATS = setOf("أخبار عالمية", "أخبار عربية", "شؤون دولية", "شؤون إسرائيلية")

/**
 * الخبر الأصلي: مرصد نشرته بنفسها (إدخال يدوي أو علامة أو محافظة)،
 * مش خبر مأخوذ تلقائيًا من مصدر RSS.
 */
internal fun isOriginal(n: NewsItem): Boolean =
    n.brand.isNotEmpty() || n.gov.isNotEmpty() || (n.origin.isNotEmpty() && n.origin != "rss")

/**
 * شريط «عاجل»: من أخبار الموقع نفسه (بدون الأقسام العالمية)، بأولوية للعاجل
 * وبعدين للأخبار الأصلية، وبعدين الأحدث. نافذة ٢٤ ساعة، ولو مفيش ٤٨ ساعة، ولو مفيش يختفي.
 */
internal fun pickUrgent(items: List<NewsItem>, now: Long = System.currentTimeMillis()): NewsItem? {
    val day = now - 24L * 3_600_000L
    val twoDays = now - 48L * 3_600_000L
    val home = items.filter { it.cat !in GLOBAL_CATS }
    fun rank(list: List<NewsItem>): NewsItem? = list.sortedWith(
        compareByDescending<NewsItem> { it.cat == "عاجل" || it.title.contains("عاجل") }
            .thenByDescending { isOriginal(it) }
            .thenByDescending { it.at }
    ).firstOrNull()
    return rank(home.filter { it.at > day }) ?: rank(home.filter { it.at > twoDays })
}

/**
 * «مميز»: حديث (٢٤ ساعة) وصورته موجودة، وبعدين أي خبر مش مجهول التاريخ.
 * وبيقدّم أخبار الموقع نفسه على الأخبار العالمية/العربية، عشان الرئيسية ماتصدّرش بالوكالات.
 */
internal fun pickFeatured(items: List<NewsItem>, now: Long = System.currentTimeMillis()): NewsItem? {
    val day = now - 24L * 3_600_000L
    val fresh = items.filter { it.at > day }
    val pool = if (fresh.size >= 5) fresh else items
    val preferred = pool.filter { it.cat !in GLOBAL_CATS }
    fun pick(list: List<NewsItem>): NewsItem? =
        list.firstOrNull { it.img.isNotEmpty() && !it.atGuessed }
            ?: list.firstOrNull { !it.atGuessed }
            ?: list.firstOrNull()
    return pick(preferred) ?: pick(pool)
}

/** بلوكات أقسام الرئيسية بترتيب `home.order` (اللي بييجي في news.cats)، والأقسام الفاضية بتتخطى. */
internal fun homeBlocks(
    items: List<NewsItem>,
    cats: List<String>,
    perBlock: Int = 4,
): List<Pair<String, List<NewsItem>>> = cats.mapNotNull { c ->
    val block = items.filter { it.cat == c }.take(perBlock)
    if (block.isEmpty()) null else c to block
}
