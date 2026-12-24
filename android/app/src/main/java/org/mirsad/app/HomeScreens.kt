package org.mirsad.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// رسالة واحدة لكل سبب فشل بدل «مفيش اتصال» في كل الحالات.
fun issueLabel(issues: List<FetchIssue>): String = when {
    issues.isEmpty() -> "مفيش اتصال"
    issues.contains(FetchIssue.NO_NETWORK) -> "مفيش نت"
    issues.contains(FetchIssue.TIMEOUT) -> "السيرفر مش بيرد"
    issues.contains(FetchIssue.DATA) -> "البيانات مش مقروءة"
    else -> "السيرفر مش بيرد"
}

@Composable
fun OfflineBar(fetchedAt: Long, label: String, onRetry: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.secondaryContainer)
            .padding(horizontal = 14.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            if (fetchedAt > 0L) "آخر تحديث ${Fmt.stamp(fetchedAt)} · $label — بتشوف نسخة محفوظة" else label,
            color = MaterialTheme.colorScheme.onSecondaryContainer, fontSize = 12.sp,
            modifier = Modifier.weight(1f)
        )
        TextButton(onClick = onRetry) { Text("تحديث", fontSize = 12.sp) }
    }
}

@Composable
fun SearchBar(onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(12.dp),
        border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp).clickable { onClick() }
    ) {
        Row(Modifier.padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Filled.Search, contentDescription = null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.width(8.dp))
            Text("ابحث في مِرصد", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
        }
    }
}

@Composable
fun UrgentStrip(item: NewsItem?, onClick: (NewsItem) -> Unit) {
    if (item == null) return
    Row(
        Modifier.fillMaxWidth()
            .background(MaterialTheme.colorScheme.secondary)
            .clickable { onClick(item) }
            .padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            "آخر الأخبار", color = MaterialTheme.colorScheme.onSecondary,
            fontWeight = FontWeight.ExtraBold, fontSize = 13.sp
        )
        Spacer(Modifier.width(10.dp))
        Text(
            item.title, color = MaterialTheme.colorScheme.onSecondary, fontSize = 13.sp, maxLines = 1,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f)
        )
    }
}

@Composable
fun ShortcutRow(push: (Dest) -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        listOf(
            "المحفوظات" to Dest.Saved,
            "الأقسام" to Dest.Sections,
            "المصادر" to Dest.Sources,
            "التنبيهات" to Dest.Alerts
        ).forEach { (label, dest) ->
            Surface(
                color = MaterialTheme.colorScheme.surface,
                shape = RoundedCornerShape(12.dp),
                border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                modifier = Modifier.weight(1f).clickable { push(dest) }
            ) {
                Text(
                    label, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface,
                    modifier = Modifier.padding(vertical = 12.dp), textAlign = androidx.compose.ui.text.style.TextAlign.Center
                )
            }
        }
    }
}

@Composable
fun HomeScreen(vm: AppVm, push: (Dest) -> Unit) {
    val s = vm.state
    val items = s.news?.items ?: emptyList()
    val nowMs = System.currentTimeMillis()
    val globalCats = setOf("أخبار عالمية", "شؤون دولية", "شؤون إسرائيلية")
    val dated = items.filter { it.at > 0L }.sortedByDescending { it.at }
    val recent = dated.filter { it.at >= nowMs - 24L * 60L * 60L * 1000L }.ifEmpty { dated }
    val urgent = recent.firstOrNull { it.origin != "rss" || it.by != "auto" }
        ?: recent.firstOrNull { it.cat !in globalCats }
        ?: recent.firstOrNull()
    val egyptianCategories = setOf("أخبار مصر", "محافظة الغربية", "المحلة الكبرى", "المحليات", "سياسة وبرلمان", "اقتصاد وأعمال", "حوادث وقضايا", "صحة", "تعليم", "رياضة")
    val egyptianItems = items.filter { it.cat in egyptianCategories }.sortedByDescending { it.at }
    val homeItems = egyptianItems + items.filterNot { it.cat in egyptianCategories }
    val featured = egyptianItems.firstOrNull { it.img.isNotEmpty() }
        ?: egyptianItems.firstOrNull()
        ?: homeItems.firstOrNull { it.img.isNotEmpty() }
        ?: homeItems.firstOrNull()
    val kws = Stats.keywords(items, 12)
    val coverage = Stats.topCoverage(items)
    val maxCov = coverage.maxOfOrNull { it.second } ?: 0

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 20.dp)) {
        item {
            AppHeader(trailing = {
                IconButton(onClick = { push(Dest.Alerts) }) {
                    Icon(Icons.Filled.Notifications, contentDescription = "التنبيهات", tint = Color.White)
                }
            })
        }
        item { SearchBar { push(Dest.Search) } }
        item {
            GoldStrip(s.gold) { push(Dest.Gold) }
        }
        if (s.stale) item { OfflineBar(s.fetchedAt, issueLabel(s.issues)) { vm.load(true) } }
        item { UrgentStrip(urgent) { push(Dest.Article(it)) } }

        if (s.loading && items.isEmpty()) {
            item {
                Box(Modifier.fillMaxWidth().padding(40.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(strokeWidth = 3.dp, modifier = Modifier.size(28.dp))
                }
            }
        }
        if (!s.loading && items.isEmpty()) {
            item {
                val why = issueLabel(s.issues)
                EmptyBlock(
                    if (s.issues.isEmpty()) "مفيش أخبار محفوظة" else "مفيش أخبار متاحة — $why",
                    if (s.issues.isEmpty()) "اتأكد من الاتصال بالنت وجرّب تحديث."
                    else "جرّب تحديث تاني بعد شوية. لو المشكلة مستمرة، ده مش من التطبيق."
                )
            }
        }

        if (featured != null) {
            item { SectionTitle("مميز") }
            item { NewsCard(featured, hero = true) { push(Dest.Article(featured)) } }
        }
        if (items.size > 1) {
            item { SectionTitle("آخر الأخبار", "كل الأخبار") { push(Dest.News) } }
            items(homeItems.filter { it.id != featured?.id }.take(6)) { n ->
                NewsCard(n, saved = vm.isSaved(n.id)) { push(Dest.Article(n)) }
            }
        }
        if (kws.isNotEmpty()) {
            item { SectionTitle("أبرز الرصد", "كلمات موسومة") { push(Dest.Watch) } }
            item {
                LazyRow(
                    contentPadding = PaddingValues(horizontal = 12.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(kws) { (k, c) ->
                        Surface(
                            color = MaterialTheme.colorScheme.surface,
                            shape = RoundedCornerShape(20.dp),
                            border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                            modifier = Modifier.clickable { push(Dest.WatchResults(k)) }
                        ) {
                            Text(
                                "$k · $c", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                            )
                        }
                    }
                }
            }
        }
        if (coverage.isNotEmpty()) {
            item { SectionTitle("الأكثر تغطية", "آخر ٤٨ ساعة") }
            items(coverage) { (src, c) -> BarRow(src, c, maxCov) }
        }
        item { SectionTitle("التحليلات", "أرقام محسوبة") { push(Dest.Analysis) } }
        item {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                StatTile(items.size.toString(), "خبر محفوظ", Modifier.weight(1f))
                StatTile(Stats.since(items, System.currentTimeMillis() - 86_400_000L).size.toString(), "آخر ٢٤ ساعة", Modifier.weight(1f))
                StatTile(Stats.bySource(items).size.toString(), "مصدر", Modifier.weight(1f))
            }
        }
        item { SectionTitle("اختصارات") }
        item { ShortcutRow(push) }
    }
}

@Composable
fun GoldScreen(vm: AppVm, pop: () -> Unit) {
    val gold = vm.state.gold
    Column(Modifier.fillMaxSize()) {
        BackBar("مرصد الذهب", pop)
        if (gold == null || gold.rows.isEmpty()) {
            EmptyBlock("بيانات الذهب غير متاحة", "حدّث البيانات أو حاول مرة أخرى عند توفر الاتصال.")
        } else {
            val order = listOf("GOLD24K-EGP", "GOLD22K-EGP", "GOLD21K-EGP", "GOLD18K-EGP", "GOLD14K-EGP", "GOLDPOUND-EGP", "USD-EGP")
            val labels = mapOf("GOLD24K-EGP" to "ذهب عيار 24", "GOLD22K-EGP" to "ذهب عيار 22", "GOLD21K-EGP" to "ذهب عيار 21", "GOLD18K-EGP" to "ذهب عيار 18", "GOLD14K-EGP" to "ذهب عيار 14", "GOLDPOUND-EGP" to "الجنيه الذهب", "USD-EGP" to "الدولار")
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 20.dp)) {
                item {
                    Column(Modifier.padding(14.dp)) {
                        Text("آخر قراءة: ${Fmt.whenIso(gold.generatedAt).ifBlank { "غير محدد" }}", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        // إسناد إلزامي (CC BY 4.0): تأكيد أسعار الذهب جاي من جراماتي.
                        Text("تأكيد الأسعار: جراماتي (gramaty.app)", fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        if (vm.state.stale) {
                            Text("البيانات محفوظة من آخر تحديث ناجح — مش قراءة لحظية", fontSize = 11.sp, color = MaterialTheme.colorScheme.error)
                        }
                    }
                }
                items(gold.rows.values.sortedBy { order.indexOf(it.id).let { i -> if (i < 0) Int.MAX_VALUE else i } }) { reading ->
                    Card(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 5.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
                        Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(labels[reading.id] ?: reading.id, fontWeight = FontWeight.Bold)
                                Text("${Fmt.whenIso(reading.observedAt)} · ${reading.sourceId}", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                if (reading.note.isNotBlank()) Text(reading.note, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                            Text(reading.value?.let { Fmt.num(it, 2) } ?: "—", fontSize = 18.sp, fontWeight = FontWeight.ExtraBold, color = MaterialTheme.colorScheme.primary)
                        }
                    }
                }
            }
        }
    }
}