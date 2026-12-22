package org.mirsad.app

import android.app.Activity
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage

@Composable
private fun AccountAvatar(user: AccountUser?, size: Int = 56) {
    val mod = Modifier.size(size.dp).clip(CircleShape)
    val pic = user?.picture ?: ""
    if (pic.isNotEmpty()) {
        AsyncImage(model = pic, contentDescription = null, modifier = mod)
    } else {
        val initial = (user?.name?.trim()?.take(1)
            ?: user?.email?.trim()?.take(1)
            ?: "؟")
        Box(
            mod.background(Color(0xFFC9A968)),
            contentAlignment = Alignment.Center,
        ) {
            Text(initial, fontSize = (size / 2.4).sp, fontWeight = FontWeight.ExtraBold, color = HeaderNavy)
        }
    }
}

@Composable
fun AccountScreen(vm: AppVm, push: (Dest) -> Unit, pop: () -> Unit) {
    val a = vm.account
    val ctx = LocalContext.current
    var askDelete by remember { mutableStateOf(false) }

    if (askDelete) {
        AlertDialog(
            onDismissRequest = { askDelete = false },
            title = { Text("حذف الحساب") },
            text = {
                Text(
                    "هيتحذف حسابك نهائيًا: بيانات الحساب، والمحفوظات، وتنبيهاتك، " +
                        "وكل الجلسات على كل الأجهزة. مفيش رجوع بعد التأكيد."
                )
            },
            confirmButton = {
                TextButton(onClick = { askDelete = false; vm.deleteAccount() }) {
                    Text("تأكيد الحذف", color = Color(0xFFB91C1C), fontWeight = FontWeight.Bold)
                }
            },
            dismissButton = {
                TextButton(onClick = { askDelete = false }) { Text("إلغاء") }
            },
        )
    }

    Column(Modifier.fillMaxSize()) {
        BackBar("الحساب", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
            if (!a.signedIn) {
                item {
                    Column(Modifier.padding(horizontal = 16.dp, vertical = 14.dp)) {
                        Text(
                            "سجّل الدخول بجوجل عشان محفوظاتك وتنبيهاتك تفضل معاك على الموبايل والموقع.",
                            fontSize = 14.sp, lineHeight = 24.sp,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        Spacer(Modifier.height(10.dp))
                        Text(
                            "الدخول اختياري. من غير حساب التطبيق شغال عادي، بس المحفوظات بتفضل على الجهاز لوحده.",
                            fontSize = 12.sp, lineHeight = 22.sp,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
                item {
                    Button(
                        onClick = { (ctx as? Activity)?.let { vm.signInWithGoogle(it) } },
                        enabled = !a.busy,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp),
                    ) {
                        Text(if (a.busy) "بيتم الدخول…" else "الدخول بجوجل", fontSize = 15.sp)
                    }
                }
                if (a.error != null) {
                    item {
                        Text(
                            a.error,
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.error,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                        )
                    }
                }
            } else {
                item {
                    Row(
                        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(
                                a.user?.name?.ifBlank { "بدون اسم" } ?: "بدون اسم",
                                fontSize = 16.sp, fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.onBackground,
                            )
                            Text(
                                a.user?.email ?: "",
                                fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        Spacer(Modifier.width(10.dp))
                        AccountAvatar(a.user)
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                }

                item { SectionTitle("البيانات") }
                item {
                    SettingRow(
                        "المحفوظات",
                        "${a.favorites} خبر على حسابك — متزامنة مع الموقع",
                        onClick = { vm.syncFavorites() },
                        trailing = {
                            TextButton(onClick = { vm.syncFavorites() }, enabled = !a.busy) {
                                Text("مزامنة", fontSize = 12.sp)
                            }
                        },
                    )
                }
                item {
                    SettingRow(
                        "التنبيهات",
                        if (a.enabled) "مفعّلة على حسابك" else "متوقفة على حسابك",
                        onClick = { push(Dest.AccountAlerts) },
                    )
                }

                item { SectionTitle("الحساب") }
                item {
                    SettingRow(
                        "حذف الحساب",
                        "نهائي، وبيشيل المحفوظات والتنبيهات",
                        onClick = { askDelete = true },
                    )
                }
                item { SettingRow("الخروج", "بيخرج من الجهاز ده بس", onClick = { vm.signOut() }) }

                if (a.note != null || a.error != null) {
                    item {
                        Text(
                            a.error ?: a.note ?: "",
                            fontSize = 12.sp,
                            color = if (a.error != null) MaterialTheme.colorScheme.error
                            else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun AccountAlertsScreen(vm: AppVm, pop: () -> Unit) {
    val a = vm.account
    val cats = vm.state.news?.cats ?: emptyList()
    var enabled by remember(a.enabled) { mutableStateOf(a.enabled) }
    var picked by remember(a.sections) { mutableStateOf(a.sections.toSet()) }

    Column(Modifier.fillMaxSize()) {
        BackBar("التنبيهات", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                SettingRow(
                    "تشغيل التنبيهات",
                    "إيقافها بيوقف كل الإشعارات على حسابك",
                    trailing = { Switch(checked = enabled, onCheckedChange = { enabled = it }) },
                )
            }
            item {
                Text(
                    "اختار الأقسام اللي عاوز تنبيه بيها. لو ما اخترتش حاجة، هتوصلك تنبيهات بكل الأخبار.",
                    fontSize = 12.sp, lineHeight = 22.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                )
            }
            if (cats.isEmpty()) {
                item {
                    Text(
                        "قائمة الأقسام بتوصل مع الأخبار. افتح الرئيسية مرة وبعدها ارجع هنا.",
                        fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
            }
            items(cats) { c ->
                val on = picked.contains(c)
                Row(
                    Modifier.fillMaxWidth()
                        .clickable { picked = if (on) picked - c else picked + c }
                        .padding(horizontal = 16.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        c, fontSize = 14.sp, modifier = Modifier.weight(1f),
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                    Checkbox(checked = on, onCheckedChange = { picked = if (on) picked - c else picked + c })
                }
                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            }
            item {
                Button(
                    onClick = { vm.saveAccountPrefs(enabled, picked.toList()) },
                    enabled = !a.busy,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth().padding(14.dp),
                ) { Text(if (a.busy) "بيتحفظ…" else "حفظ على حسابي") }
            }
            item {
                Text(
                    "التنبيهات محفوظة على حسابك، فأي جهاز تدخل منه بجوجل هيلاقي نفس الاختيارات.",
                    fontSize = 11.sp, lineHeight = 20.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(horizontal = 16.dp),
                )
            }
            if (a.note != null || a.error != null) {
                item {
                    Text(
                        a.error ?: a.note ?: "",
                        fontSize = 12.sp,
                        color = if (a.error != null) MaterialTheme.colorScheme.error
                        else MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                    )
                }
            }
        }
    }
}
