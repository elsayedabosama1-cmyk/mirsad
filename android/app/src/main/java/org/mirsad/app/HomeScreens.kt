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

@Composable
fun OfflineBar(fetchedAt: Long, onRetry: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.secondaryContainer)
            .padding(horizontal = 14.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            "آخر تحديث ${Fmt.stamp(fetchedAt)} · مفيش اتصال",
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
            "عاجل", color = MaterialTheme.colorScheme.onSecondary,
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
    val news = s.news?.items ?: emptyList()
    val urgent = pickUrgent(news)
    val featured = pickFeatured(news)
    val kws = Stats.keywords(news, 12)
    val coverage = Stats.topCoverage(news)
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
        item { GoldStrip(s.gold) { push(Dest.Gold) } }
        if (s.stale) item { OfflineBar(s.fetchedAt) { vm.load(true) } }
        item { UrgentStrip(urgent) { push(Dest.Article(it)) } }

        if (s.loading && news.isEmpty()) {
            item {
                Box(Modifier.fillMaxWidth().padding(40.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(strokeWidth = 3.dp, modifier = Modifier.size(28.dp))
                }
            }
        }
        if (!s.loading && news.isEmpty()) {
            item { EmptyBlock("مفيش أخبار محفوظة", "اتأكد من الاتصال بالنت وجرّب تحديث.") }
        }

        if (featured != null) {
            item { SectionTitle("مميز") }
            item { NewsCard(featured, hero = true) { push(Dest.Article(featured)) } }
        }
        homeBlocks(news, s.news?.cats ?: emptyList()).forEach { (cat, block) ->
            item { SectionTitle(cat, "كل الأخبار") { push(Dest.News) } }
            items(block) { n ->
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
                StatTile(news.size.toString(), "خبر محفوظ", Modifier.weight(1f))
                StatTile(Stats.since(news, System.currentTimeMillis() - 86_400_000L).size.toString(), "آخر ٢٤ ساعة", Modifier.weight(1f))
                StatTile(Stats.bySource(news).size.toString(), "مصدر", Modifier.weight(1f))
            }
        }
        item { SectionTitle("اختصارات") }
        item { ShortcutRow(push) }
    }
}
