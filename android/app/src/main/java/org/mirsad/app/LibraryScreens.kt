package org.mirsad.app

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage

@Composable
fun TileCard(label: String, count: String, onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(14.dp),
        border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth().clickable { onClick() }
    ) {
        Column(Modifier.padding(12.dp)) {
            Text(label, fontSize = 14.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.onSurface)
            Text(count, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
fun SectionsScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    val cats = Stats.byCat(items)
    Column(Modifier.fillMaxSize()) {
        BackBar("الأقسام", pop)
        LazyVerticalGrid(
            columns = GridCells.Fixed(2),
            contentPadding = PaddingValues(12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(cats) { (c, n) -> TileCard(c, "$n خبر") { push(Dest.WatchResults(c)) } }
        }
    }
}

@Composable
fun SourcesScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    val srcs = Stats.bySource(items)
    Column(Modifier.fillMaxSize()) {
        BackBar("المصادر", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
            item {
                Text(
                    "المصادر اللي وصل منها الأخبار المحفوظة عندك (${srcs.size} مصدر).",
                    fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp)
                )
            }
            items(srcs) { (s, n) ->
                Row(
                    Modifier.fillMaxWidth().clickable { push(Dest.WatchResults(s)) }
                        .padding(horizontal = 14.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(s, fontSize = 14.sp, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.weight(1f))
                    Text("$n", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            }
        }
    }
}

@Composable
fun SavedScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val saved = vm.prefs.saved
    Column(Modifier.fillMaxSize()) {
        BackBar("المحفوظات", pop)
        if (saved.isEmpty()) {
            EmptyBlock("مفيش أخبار محفوظة", "من أي خبر اضغط «حفظ» وهتلاقيه هنا.")
        } else {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
                items(saved) { n -> NewsCard(n, saved = true) { push(Dest.Article(n)) } }
            }
        }
    }
}

@Composable
fun ArticleScreen(vm: AppVm, n: NewsItem, pop: () -> Unit, push: (Dest) -> Unit) {
    val ctx = LocalContext.current
    val saved = vm.isSaved(n.id)
    val related = (vm.state.news?.items ?: emptyList())
        .filter { it.id != n.id && it.cat == n.cat }
        .take(4)
    Column(Modifier.fillMaxSize()) {
        BackBar("الخبر", pop, actions = {
            IconButton(onClick = { vm.toggleSave(n) }) {
                Icon(
                    Icons.Filled.Star, contentDescription = if (saved) "شيل من المحفوظات" else "حفظ",
                    tint = if (saved) MaterialTheme.colorScheme.secondary else androidx.compose.ui.graphics.Color.White
                )
            }
            IconButton(onClick = { shareText(ctx, "${n.title}\n${n.srcUrl}") }) {
                Icon(Icons.Filled.Share, contentDescription = "مشاركة")
            }
        })
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                if (n.img.isNotEmpty()) {
                    AsyncImage(
                        model = n.img, contentDescription = null, contentScale = ContentScale.Crop,
                        modifier = Modifier.fillMaxWidth().height(215.dp)
                    )
                }
            }
            item {
                Column(Modifier.padding(14.dp)) {
                    if (n.cat.isNotEmpty()) {
                        Tag(n.cat)
                        Spacer(Modifier.height(8.dp))
                    }
                    Text(
                        n.title, fontSize = 21.sp, lineHeight = 33.sp,
                        fontWeight = FontWeight.ExtraBold, color = MaterialTheme.colorScheme.onBackground
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "${n.src} · ${Fmt.dayTime(n.at)}",
                        fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Spacer(Modifier.height(10.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { vm.toggleSave(n) }) {
                            Text(if (saved) "شيل من المحفوظات" else "حفظ", fontSize = 13.sp)
                        }
                        if (n.srcUrl.isNotEmpty()) {
                            OutlinedButton(onClick = { openUrl(ctx, n.srcUrl) }) {
                                Text("افتح المصدر", fontSize = 13.sp)
                            }
                        }
                        if (n.cat.contains("ذهب") || n.cat.contains("الدهب")) {
                            OutlinedButton(onClick = { push(Dest.Gold) }) {
                                Text("أسعار الذهب", fontSize = 13.sp)
                            }
                        }
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant, modifier = Modifier.padding(vertical = 12.dp))
                    Text(
                        n.body, fontSize = 16.sp, lineHeight = 30.sp,
                        color = MaterialTheme.colorScheme.onBackground
                    )
                    // نص الخبر المستورد بينتهي أصلاً بـ «المصدر: …»، فمنعرضوش مرتين.
                    if (n.src.isNotEmpty() && !n.body.contains("المصدر:")) {
                        Spacer(Modifier.height(14.dp))
                        Text(
                            "المصدر: ${n.src}", fontSize = 13.sp, fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.primary
                        )
                    }
                }
            }
            if (related.isNotEmpty()) {
                item { SectionTitle("أخبار ذات صلة", "من قسم ${n.cat}") }
                items(related) { r -> NewsCard(r, saved = vm.isSaved(r.id)) { push(Dest.Article(r)) } }
            }
        }
    }
}

/** شاشة أسعار الذهب جوه التطبيق — بتقرا نفس ملف الموقع (data/gold.json). */
@Composable
fun GoldScreen(vm: AppVm, pop: () -> Unit) {
    val g = vm.state.gold
    val ctx = LocalContext.current
    val rows = listOf(
        "GOLD24K-EGP" to "عيار ٢٤",
        "GOLD22K-EGP" to "عيار ٢٢",
        "GOLD21K-EGP" to "عيار ٢١",
        "GOLD18K-EGP" to "عيار ١٨",
        "GOLD14K-EGP" to "عيار ١٤",
        "GOLDPOUND-EGP" to "الجنيه الذهب",
    )
    val at = g?.let { Fmt.parseWhen(it.generatedAt) }
    val fresh = at != null && (System.currentTimeMillis() - at) < 18L * 3_600_000L

    Column(Modifier.fillMaxSize()) {
        BackBar("أسعار الذهب", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
            if (g == null) {
                item { EmptyBlock("مفيش قراءة للدهب", "اتأكد من الاتصال بالنت وجرّب تحديث.") }
            } else {
                item {
                    Column(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp)) {
                        Text(
                            if (at != null) "آخر قراءة ${Fmt.dayTime(at)}" else "وقت القراءة مش معروف",
                            fontSize = 13.sp, fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        if (!fresh) {
                            Spacer(Modifier.height(4.dp))
                            Text(
                                "القراءة قديمة — الأرقام دي مش لحظية.",
                                fontSize = 12.sp, color = MaterialTheme.colorScheme.error,
                            )
                        }
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                }
                items(rows) { (id, label) ->
                    val r = g.rows[id]
                    if (r != null) {
                        Row(
                            Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    label, fontSize = 14.sp,
                                    color = MaterialTheme.colorScheme.onBackground,
                                )
                                val src = r.sourceId.ifEmpty { "readings" }
                                Text(
                                    "${r.unit} · ${src}",
                                    fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            Text(
                                Fmt.num(r.value, 0) + " جنيه",
                                fontSize = 16.sp, fontWeight = FontWeight.ExtraBold,
                                color = MaterialTheme.colorScheme.primary,
                            )
                        }
                        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    }
                }
            }
            item {
                OutlinedButton(
                    onClick = { openGoldApp(ctx) },
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth().padding(14.dp),
                ) { Text("افتح تطبيق مرصد الذهب", fontSize = 13.sp) }
            }
        }
    }
}
