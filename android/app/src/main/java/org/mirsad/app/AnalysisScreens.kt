package org.mirsad.app

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun NoteBox(text: String) {
    Column(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp)
    ) {
        Surface(
            color = MaterialTheme.colorScheme.surfaceVariant,
            shape = androidx.compose.foundation.shape.RoundedCornerShape(12.dp)
        ) {
            Text(
                text, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(12.dp)
            )
        }
    }
}

@Composable
fun AnalysisScreen(vm: AppVm, push: (Dest) -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    val now = System.currentTimeMillis()
    val day = Stats.since(items, now - 86_400_000L).size
    val week = Stats.since(items, now - 7 * 86_400_000L).size
    val cats = Stats.byCat(items).take(8)
    val srcs = Stats.bySource(items).take(8)
    val days = Stats.byDay(items, 7)
    val kws = Stats.keywords(items, 8)
    val maxCat = cats.maxOfOrNull { it.second } ?: 0
    val maxSrc = srcs.maxOfOrNull { it.second } ?: 0
    val maxDay = days.maxOfOrNull { it.second } ?: 0
    val maxKw = kws.maxOfOrNull { it.second } ?: 0

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 20.dp)) {
        item { AppHeader(title = "التحليل", subtitle = "أرقام محسوبة من الأخبار المحفوظة") }
        item {
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatTile("${items.size}", "إجمالي الأخبار", Modifier.weight(1f))
                StatTile("$day", "آخر ٢٤ ساعة", Modifier.weight(1f))
                StatTile("$week", "آخر ٧ أيام", Modifier.weight(1f))
            }
        }
        item { NoteBox("كل رقم هنا محسوب من ${items.size} خبر محفوظ على الجهاز. مفيش تقديرات ولا أرقام من مصادر خارجية.") }
        item { SectionTitle("توزيع الأقسام") }
        items(cats) { (c, n) -> BarRow(c, n, maxCat) }
        item { SectionTitle("أعلى المصادر") }
        items(srcs) { (s, n) -> BarRow(s, n, maxSrc) }
        item { SectionTitle("آخر ٧ أيام") }
        items(days) { (d, n) -> BarRow(d, n, maxDay) }
        if (kws.isNotEmpty()) {
            item { SectionTitle("كلمات موسومة") }
            items(kws) { (k, n) -> BarRow(k, n, maxKw) }
        }
        item { SectionTitle("تقارير وتوقع") }
        item {
            Column(Modifier.padding(horizontal = 12.dp)) {
                Button(
                    onClick = { push(Dest.Reports) },
                    shape = androidx.compose.foundation.shape.RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                ) { Text("التقارير") }
                Spacer(Modifier.height(8.dp))
                OutlinedButton(
                    onClick = { push(Dest.Forecast) },
                    shape = androidx.compose.foundation.shape.RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                ) { Text("التوقع") }
            }
        }
    }
}

@Composable
fun ReportsScreen(vm: AppVm, pop: () -> Unit) {
    val ctx = LocalContext.current
    val items = vm.state.news?.items ?: emptyList()
    val cats = Stats.byCat(items)
    val srcs = Stats.bySource(items)
    val now = System.currentTimeMillis()
    val day = Stats.since(items, now - 86_400_000L).size
    val week = Stats.since(items, now - 7 * 86_400_000L).size
    val newest = items.maxOfOrNull { it.at } ?: 0L
    val oldest = items.minOfOrNull { it.at } ?: 0L

    val text = buildString {
        appendLine("تقرير مِرصد — محسوب من الأخبار المحفوظة")
        appendLine("إجمالي الأخبار: ${items.size}")
        appendLine("آخر ٢٤ ساعة: $day · آخر ٧ أيام: $week")
        appendLine("الفترة: من ${Fmt.dayTime(oldest)} إلى ${Fmt.dayTime(newest)}")
        appendLine("الأقسام: " + cats.take(5).joinToString(" · ") { "${it.first} (${it.second})" })
        appendLine("المصادر: " + srcs.take(5).joinToString(" · ") { "${it.first} (${it.second})" })
        append("الأرقام دي محسوبة على الجهاز من البيانات المحفوظة، ومفيش فيها أي تقدير.")
    }

    Column(Modifier.fillMaxSize()) {
        BackBar("التقارير", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 20.dp)) {
            item { SectionTitle("ملخص", "الآن") }
            item {
                Text(
                    text, fontSize = 14.sp, lineHeight = 26.sp,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.padding(horizontal = 14.dp)
                )
            }
            item { SectionTitle("الأقسام") }
            items(cats.take(10)) { (c, n) -> BarRow(c, n, cats.firstOrNull()?.second ?: 1) }
            item { SectionTitle("المصادر") }
            items(srcs.take(10)) { (s, n) -> BarRow(s, n, srcs.firstOrNull()?.second ?: 1) }
            item {
                Button(
                    onClick = { shareText(ctx, text) },
                    modifier = Modifier.fillMaxWidth().padding(14.dp),
                    shape = androidx.compose.foundation.shape.RoundedCornerShape(12.dp)
                ) { Text("مشاركة التقرير") }
            }
        }
    }
}

@Composable
fun ForecastScreen(pop: () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        BackBar("التوقع", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 20.dp)) {
            item {
                Column(Modifier.padding(16.dp)) {
                    Text(
                        "مفيش بيانات كافية للتوقع",
                        fontSize = 18.sp, fontWeight = FontWeight.ExtraBold,
                        color = MaterialTheme.colorScheme.onBackground
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "التوقع محتاج سلسلة زمنية بأرقام محفوظة (زي اتجاه الأسعار أو أعداد الأخبار يوم بيوم على مدى كافي) " +
                            "ومصدر معروف لكل رقم. الموجود عندنا دلوقتي هو الأخبار نفسها وإحصاءاتها، " +
                            "ودي كافية للتحليل الوصفي بس، مش للتوقع.",
                        fontSize = 14.sp, lineHeight = 26.sp, color = MaterialTheme.colorScheme.onBackground
                    )
                    Spacer(Modifier.height(12.dp))
                    Text(
                        "علشان كده الشاشة دي مش بتعرض أي رقم متوقع. لما يبقى فيه مصدر بيانات مناسب، هيتضاف هنا ويتكتب مصدره وطريقته.",
                        fontSize = 13.sp, lineHeight = 24.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            item { NoteBox("القاعدة عندنا: مفيش رقم على الشاشة مش محسوب من بيانات موجودة. أي توقع هيبقى مكتوب عليه إنه تقدير وطريقته معروفة.") }
        }
    }
}
