package org.mirsad.app

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun SettingRow(title: String, subtitle: String? = null, onClick: (() -> Unit)? = null, trailing: @Composable (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth()
            .then(if (onClick != null) Modifier.clickable { onClick() } else Modifier)
            .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, fontSize = 14.sp, color = MaterialTheme.colorScheme.onBackground)
            if (!subtitle.isNullOrEmpty()) {
                Text(subtitle, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        if (trailing != null) trailing()
    }
    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
}

@Composable
fun SettingsScreen(vm: AppVm, push: (Dest) -> Unit) {
    val p = vm.prefs
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 20.dp)) {
        item { AppHeader(title = "الإعدادات", subtitle = "المظهر والتنبيهات والبيانات") }

        item { SectionTitle("الحساب") }
        item {
            val signed = vm.account.signedIn
            SettingRow(
                if (signed) (vm.account.user?.name?.ifBlank { "حسابي" } ?: "حسابي") else "الدخول بجوجل",
                if (signed) (vm.account.user?.email ?: "متزامن مع الموقع")
                else "عشان المحفوظات والتنبيهات تفضل معاك على كل الأجهزة",
                onClick = { push(Dest.Account) },
            )
        }

        item { SectionTitle("المظهر") }
        item {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                ChipRow("فاتح", p.theme == ThemeMode.LIGHT) { vm.setTheme(ThemeMode.LIGHT) }
                ChipRow("داكن", p.theme == ThemeMode.DARK) { vm.setTheme(ThemeMode.DARK) }
                ChipRow("حسب النظام", p.theme == ThemeMode.SYSTEM) { vm.setTheme(ThemeMode.SYSTEM) }
            }
        }
        item {
            Column(Modifier.padding(horizontal = 14.dp, vertical = 8.dp)) {
                Text("حجم الخط", fontSize = 14.sp, color = MaterialTheme.colorScheme.onBackground)
                Slider(
                    value = p.fontScale,
                    onValueChange = { vm.setFont(it) },
                    valueRange = 0.85f..1.35f,
                    modifier = Modifier.fillMaxWidth()
                )
                Text(
                    "معاينة: ${(p.fontScale * 100).toInt()}%",
                    fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }

        item { SectionTitle("التنبيهات") }
        item {
            SettingRow(
                "إشعارات الأخبار", "فحص كل ١٥ دقيقة — ${if (p.notif) "مفعّل" else "متوقف"}",
                trailing = { Switch(checked = p.notif, onCheckedChange = { vm.setNotif(it) }) }
            )
        }
        item { SettingRow("التنبيهات الجديدة", "آخر ما وصل", onClick = { push(Dest.Alerts) }) }

        item { SectionTitle("البيانات") }
        item {
            SettingRow(
                "تحديث الأخبار", "آخر تحديث: ${Fmt.stamp(vm.state.fetchedAt)}",
                onClick = { vm.load(true) }
            )
        }
        item { SettingRow("تفضيلات المصادر", "المصادر المتاحة في البيانات", onClick = { push(Dest.Sources) }) }
        item { SettingRow("المحفوظات", "${p.saved.size} خبر محفوظ", onClick = { push(Dest.Saved) }) }

        item { SectionTitle("عن التطبيق") }
        item { SettingRow("عن مِرصد", "مين إحنا وبنشتغل إزاي", onClick = { push(Dest.About) }) }
        item { SettingRow("الخصوصية والأمان", "إيه بيتحفظ على الجهاز", onClick = { push(Dest.Privacy) }) }
        item { SettingRow("إصدار التطبيق", "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})") }
        item {
            SettingRow(
                "فحص تحديث", vm.updateMsg ?: "بيفحص نسخة GitHub المنشورة",
                onClick = { vm.checkUpdate() }
            )
        }
        if (vm.update != null && vm.update!!.versionCode > BuildConfig.VERSION_CODE) {
            item {
                val ctx = LocalContext.current
                Button(
                    onClick = { openUrl(ctx, vm.update!!.url) },
                    modifier = Modifier.fillMaxWidth().padding(14.dp),
                    shape = RoundedCornerShape(12.dp)
                ) { Text("نزّل النسخة الجديدة") }
            }
        }
    }
}

@Composable
fun AboutScreen(vm: AppVm, pop: () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        BackBar("عن مِرصد", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp)) {
            item {
                Text("مِرصد", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.height(6.dp))
                Text(
                    "منصة إعلامية عربية: أخبار محلية وعربية وعالمية، بتغطية متواصلة وتصنيف واضح.",
                    fontSize = 14.sp, lineHeight = 26.sp, color = MaterialTheme.colorScheme.onBackground
                )
                Spacer(Modifier.height(14.dp))
                Text(
                    "التطبيق ده بيعرض نفس الأخبار اللي على موقع مِرصد، من نفس الملفات اللي الموقع بيقرا منها. " +
                        "مفيش أخبار بتتكتب جوه التطبيق، ومفيش مصدر بيتختلق.",
                    fontSize = 13.sp, lineHeight = 24.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(Modifier.height(14.dp))
                Text("الإصدار ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.height(14.dp))
                val ctx = LocalContext.current
                Button(
                    onClick = { openUrl(ctx, SITE) },
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                ) { Text("افتح موقع مِرصد") }
                Spacer(Modifier.height(8.dp))
                OutlinedButton(
                    onClick = { openUrl(ctx, SITE + "legal/") },
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                ) { Text("السياسات والشفافية") }
            }
        }
    }
}

@Composable
fun PrivacyScreen(pop: () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        BackBar("الخصوصية والأمان", pop)
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp)) {
            item {
                listOf(
                    "التطبيق بيقرا الأخبار من موقع مِرصد بس، ومفيش أي بيانات شخصية بتتبعت لأي جهة تالتة.",
                    "الأخبار المحفوظة ومواضيع المتابعة والإعدادات بتتخزن على الجهاز نفسه.",
                    "تسجيل الدخول بجوجل اختياري. لو دخلت، الاسم والإيميل والصورة والمحفوظات والتنبيهات بتتخزن على حسابك عند مِرصد عشان تتزامن مع الموقع.",
                    "الجلسة بتتخزن مشفّرة على الجهاز، ومفيش توكن جوجل ولا كلمة سر بتتخزن.",
                    "مفيش تتبع إعلانات ومفيش بيع بيانات.",
                    "إشعارات الأخبار بتشتغل بفحص دوري لملف الأخبار المنشور، وبتقدر توقفها من الإعدادات.",
                    "كل الاتصالات بتبقى HTTPS، والتطبيق بيرفض أي اتصال غير مشفّر.",
                    "لو حذفت التطبيق، كل البيانات المحفوظة على الجهاز بتتمسح معاه."
                ).forEach {
                    Text("• $it", fontSize = 14.sp, lineHeight = 26.sp, color = MaterialTheme.colorScheme.onBackground)
                    Spacer(Modifier.height(10.dp))
                }
            }
        }
    }
}
