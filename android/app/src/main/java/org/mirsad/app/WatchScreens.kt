package org.mirsad.app

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun WatchScreen(vm: AppVm, push: (Dest) -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    var term by rememberSaveable { mutableStateOf("") }
    val kws = Stats.keywords(items, 15)
    val srcs = Stats.bySource(items).take(10)
    val cats = Stats.byCat(items).take(10)
    val govs = Stats.byGov(items)

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 20.dp)) {
        item { AppHeader(title = "الرصد", subtitle = "تابع كلمة أو موضوع من الأخبار المحفوظة") }
        item {
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(
                    value = term, onValueChange = { term = it },
                    placeholder = { Text("كلمة أو موضوع تتابعه", fontSize = 13.sp) },
                    singleLine = true, shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.weight(1f)
                )
                Spacer(Modifier.width(8.dp))
                Button(
                    onClick = { if (term.isNotBlank()) { vm.addWatch(term); term = "" } },
                    shape = RoundedCornerShape(12.dp)
                ) { Text("متابعة", fontSize = 13.sp) }
            }
        }
        item { SectionTitle("مواضيعك", "${vm.prefs.watch.size}") }
        item {
            if (vm.prefs.watch.isEmpty()) {
                EmptyBlock("مفيش مواضيع متابعة", "ضيف كلمة من فوق، أو ابدأ من كلمة موسومة تحت.")
            } else {
                LazyRow(
                    contentPadding = PaddingValues(horizontal = 12.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(vm.prefs.watch) { w ->
                        val c = Stats.match(items, w).size
                        Surface(
                            color = MaterialTheme.colorScheme.surface,
                            shape = RoundedCornerShape(20.dp),
                            border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                            modifier = Modifier.clickable { push(Dest.WatchResults(w)) }
                        ) {
                            Row(Modifier.padding(horizontal = 12.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                                Text("$w · $c", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface)
                                Spacer(Modifier.width(6.dp))
                                Text(
                                    "×", fontSize = 14.sp, color = MaterialTheme.colorScheme.secondary,
                                    modifier = Modifier.clickable { vm.removeWatch(w) }
                                )
                            }
                        }
                    }
                }
            }
        }
        if (kws.isNotEmpty()) {
            item { SectionTitle("كلمات موسومة في البيانات") }
            item {
                LazyRow(
                    contentPadding = PaddingValues(horizontal = 12.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(kws) { (k, c) ->
                        ChipRow("$k · $c", false) { push(Dest.WatchResults(k)) }
                    }
                }
            }
        }
        item { SectionTitle("المصادر") }
        items(srcs) { (s, c) ->
            Row(
                Modifier.fillMaxWidth().clickable { push(Dest.WatchResults(s)) }
                    .padding(horizontal = 14.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(s, fontSize = 14.sp, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.weight(1f))
                Text("$c خبر", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        item { SectionTitle("الأقسام") }
        items(cats) { (c, n) ->
            Row(
                Modifier.fillMaxWidth().clickable { push(Dest.WatchResults(c)) }
                    .padding(horizontal = 14.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(c, fontSize = 14.sp, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.weight(1f))
                Text("$n خبر", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        if (govs.isNotEmpty()) {
            item { SectionTitle("المحافظات") }
            items(govs) { (g, n) ->
                Row(
                    Modifier.fillMaxWidth().clickable { push(Dest.WatchResults(g)) }
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(g, fontSize = 14.sp, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.weight(1f))
                    Text("$n خبر", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

@Composable
fun WatchResultsScreen(vm: AppVm, term: String, push: (Dest) -> Unit, pop: () -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    val res = remember(term, items) { Stats.match(items, term) }
    Column(Modifier.fillMaxSize()) {
        BackBar("رصد: $term", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
            item {
                Text(
                    "${res.size} خبر مطابق من ${items.size} خبر محفوظ. النتايج من الأخبار المحفوظة على الجهاز، مش من بحث حي.",
                    fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp)
                )
            }
            if (res.isEmpty()) item { EmptyBlock("مفيش نتايج لـ «$term»", "جرّب كلمة أقصر أو مختلفة.") }
            items(res) { n -> NewsCard(n, saved = vm.isSaved(n.id)) { push(Dest.Article(n)) } }
        }
    }
}
