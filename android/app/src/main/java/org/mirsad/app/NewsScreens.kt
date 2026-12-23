package org.mirsad.app

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BackBar(title: String, onBack: () -> Unit, actions: @Composable (RowScope.() -> Unit)? = null) {
    TopAppBar(
        title = { Text(title, fontSize = 16.sp, fontWeight = FontWeight.Bold) },
        navigationIcon = {
            IconButton(onClick = onBack) { Icon(Icons.Filled.ArrowBack, contentDescription = "رجوع") }
        },
        actions = { actions?.invoke(this) },
        colors = TopAppBarDefaults.topAppBarColors(
            containerColor = HeaderNavy,
            titleContentColor = Color.White,
            navigationIconContentColor = Color.White,
            actionIconContentColor = Color.White
        )
    )
}

@Composable
fun NewsScreen(vm: AppVm, initialCat: String?, push: (Dest) -> Unit) {
    val s = vm.state
    var cat by rememberSaveable { mutableStateOf(initialCat ?: "الكل") }
    val all = s.news?.items ?: emptyList()
    val cats = listOf("الكل") + (s.news?.cats ?: emptyList())
    val list = if (cat == "الكل") all else all.filter { it.cat == cat }

    Column(Modifier.fillMaxSize()) {
        AppHeader(title = "الأخبار", subtitle = "${all.size} خبر محفوظ", trailing = {
            IconButton(onClick = { push(Dest.Search) }) {
                Icon(Icons.Filled.Search, contentDescription = "بحث", tint = Color.White)
            }
        })
        if (s.stale) OfflineBar(s.fetchedAt, issueLabel(s.issues)) { vm.load(true) }
        LazyRow(
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(cats) { c -> ChipRow(c, c == cat) { cat = c } }
        }
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
            if (list.isEmpty()) {
                item { EmptyBlock("مفيش أخبار في القسم ده", "جرّب قسم تاني أو حدّث.") }
            }
            items(list) { n -> NewsCard(n, saved = vm.isSaved(n.id)) { push(Dest.Article(n)) } }
        }
    }
}

@Composable
fun SearchScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    var q by rememberSaveable { mutableStateOf("") }
    val all = vm.state.news?.items ?: emptyList()
    val res = remember(q, all) { if (q.trim().length < 2) emptyList() else Stats.match(all, q) }
    Column(Modifier.fillMaxSize()) {
        BackBar("البحث", pop)
        OutlinedTextField(
            value = q, onValueChange = { q = it },
            placeholder = { Text("اكتب كلمة من عنوان أو نص الخبر", fontSize = 14.sp) },
            singleLine = true, shape = RoundedCornerShape(12.dp),
            modifier = Modifier.fillMaxWidth().padding(12.dp)
        )
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
            when {
                q.trim().length < 2 -> item {
                    EmptyBlock("اكتب حرفين على الأقل", "البحث بيدوّر في ${all.size} خبر محفوظ، في العنوان والنص والقسم والكلمات الموسومة.")
                }
                res.isEmpty() -> item { EmptyBlock("مفيش نتايج لـ «$q»", "جرّب كلمة أقصر أو مختلفة.") }
                else -> {
                    item { SectionTitle("النتايج", "${res.size} خبر") }
                    items(res) { n -> NewsCard(n, saved = vm.isSaved(n.id)) { push(Dest.Article(n)) } }
                }
            }
        }
    }
}

@Composable
fun AlertsScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val items = vm.state.news?.items ?: emptyList()
    val lastSeen = vm.prefs.lastSeenAt
    val fresh = if (lastSeen <= 0) items.take(10) else items.filter { it.at > lastSeen }
    Column(Modifier.fillMaxSize()) {
        BackBar("التنبيهات", pop)
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text("إشعارات الأخبار", fontSize = 14.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            Switch(checked = vm.prefs.notif, onCheckedChange = { vm.setNotif(it) })
        }
        Text(
            "لما يبقى مفعّل، التطبيق بيفحص الأخبار الجديدة كل ١٥ دقيقة ويبعت إشعار.",
            fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 14.dp)
        )
        Spacer(Modifier.height(6.dp))
        if (fresh.isNotEmpty()) {
            TextButton(onClick = { vm.markSeen() }, modifier = Modifier.padding(horizontal = 8.dp)) {
                Text("علّم الكل كمقروء (${fresh.size})", fontSize = 13.sp)
            }
        }
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 16.dp)) {
            if (fresh.isEmpty()) {
                item { EmptyBlock("مفيش جديد من آخر زيارة", "أي خبر يوصل هيتسجل هنا.") }
            }
            items(fresh) { n -> NewsCard(n, saved = vm.isSaved(n.id)) { push(Dest.Article(n)) } }
        }
    }
}
