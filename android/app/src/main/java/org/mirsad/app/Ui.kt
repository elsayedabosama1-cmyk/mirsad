package org.mirsad.app

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage

fun openUrl(ctx: Context, url: String) {
    if (url.isBlank()) return
    try {
        ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (_: Exception) {
    }
}

/** باكدج تطبيق مرصد الذهب، متأكد من الـAPK المنشور في apk-releases (com.mersad.gold). */
const val GOLD_PACKAGE = "com.mersad.gold"

fun openGoldApp(ctx: Context) {
    val pm = ctx.packageManager
    val intent = try {
        pm.getLaunchIntentForPackage(GOLD_PACKAGE)
    } catch (e: Exception) {
        null
    }
    if (intent == null) {
        android.widget.Toast.makeText(ctx, "تطبيق مرصد الذهب مش متثبت على الجهاز", android.widget.Toast.LENGTH_LONG).show()
        return
    }
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    try {
        ctx.startActivity(intent)
    } catch (e: Exception) {
        android.widget.Toast.makeText(ctx, "مش قادر أفتح تطبيق مرصد الذهب", android.widget.Toast.LENGTH_LONG).show()
    }
}

fun shareText(ctx: Context, text: String) {
    try {
        val i = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, text)
        }
        ctx.startActivity(Intent.createChooser(i, "مشاركة").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (_: Exception) {
    }
}

@Composable
fun AppHeader(title: String = "مِرصد", subtitle: String = "نرصد الحدث .. وننقل الحقيقة", trailing: @Composable (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth().background(HeaderNavy).padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        androidx.compose.foundation.Image(
            painter = painterResource(id = R.mipmap.ic_launcher),
            contentDescription = null,
            modifier = Modifier.size(36.dp).clip(CircleShape)
        )
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            Text(title, color = Color.White, fontWeight = FontWeight.ExtraBold, fontSize = 19.sp)
            if (subtitle.isNotEmpty()) Text(subtitle, color = Color(0xFFB9C6DE), fontSize = 11.sp)
        }
        if (trailing != null) trailing()
    }
}

@Composable
fun SectionTitle(text: String, trailing: String? = null, onClick: (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth()
            .then(if (onClick != null) Modifier.clickable { onClick() } else Modifier)
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(text, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = MaterialTheme.colorScheme.primary)
        if (!trailing.isNullOrEmpty()) {
            Spacer(Modifier.weight(1f))
            Text(trailing, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
fun Tag(text: String, bg: Color = MaterialTheme.colorScheme.primary, fg: Color = Color.White) {
    Text(
        text, color = fg, fontSize = 11.sp, fontWeight = FontWeight.Bold,
        modifier = Modifier.background(bg, RoundedCornerShape(6.dp)).padding(horizontal = 8.dp, vertical = 2.dp)
    )
}

@Composable
fun NewsCard(n: NewsItem, hero: Boolean = false, saved: Boolean = false, onClick: () -> Unit) {
    Card(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp).clickable { onClick() },
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)
    ) {
        Column {
            if (n.img.isNotEmpty()) {
                AsyncImage(
                    model = n.img, contentDescription = null, contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxWidth().height(if (hero) 195.dp else 150.dp)
                )
            }
            Column(Modifier.padding(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    if (n.cat.isNotEmpty()) Tag(n.cat)
                    if (saved) {
                        Spacer(Modifier.width(6.dp))
                        Text("محفوظ", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                Spacer(Modifier.height(6.dp))
                Text(
                    n.title, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.onSurface,
                    fontSize = if (hero) 18.sp else 15.sp,
                    lineHeight = if (hero) 27.sp else 23.sp,
                    maxLines = 3, overflow = TextOverflow.Ellipsis
                )
                Spacer(Modifier.height(4.dp))
                Text(
                    "${n.src} · ${Fmt.dayTime(n.at)}",
                    color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp
                )
            }
        }
    }
}

@Composable
fun EmptyBlock(title: String, note: String = "") {
    Column(
        Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 36.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(title, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        if (note.isNotEmpty()) {
            Spacer(Modifier.height(6.dp))
            Text(note, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
        }
    }
}

@Composable
fun ChipRow(label: String, selected: Boolean, onClick: () -> Unit) {
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline),
        modifier = Modifier.clickable { onClick() }
    ) {
        Text(
            label,
            color = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
            fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp)
        )
    }
}

@Composable
fun StatTile(value: String, label: String, modifier: Modifier = Modifier) {
    Column(
        modifier.background(MaterialTheme.colorScheme.surface, RoundedCornerShape(14.dp))
            .padding(12.dp)
    ) {
        Text(value, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, color = MaterialTheme.colorScheme.primary)
        Text(label, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
fun BarRow(label: String, value: Int, max: Int, suffix: String = "") {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            label, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.width(110.dp), maxLines = 1, overflow = TextOverflow.Ellipsis
        )
        Box(
            Modifier.weight(1f).height(10.dp)
                .background(MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(5.dp))
        ) {
            val frac = if (max <= 0) 0f else (value.toFloat() / max).coerceIn(0.02f, 1f)
            Box(
                Modifier.fillMaxHeight().fillMaxWidth(frac)
                    .background(MaterialTheme.colorScheme.primary, RoundedCornerShape(5.dp))
            )
        }
        Spacer(Modifier.width(8.dp))
        Text("$value$suffix", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/**
 * شريط الدهب: أرقام من قراءات محفوظة (data/gold-readings.json) بوقتها.
 * لو القراءة قديمة أكتر من ١٨ ساعة، مبنعرضش الرقم كأنه حالي — بنقول وقت آخر قراءة بس.
 * الدوسة بتفتح شاشة أسعار الذهب جوه التطبيق.
 */
@Composable
fun GoldStrip(gold: GoldData?, onClick: () -> Unit) {
    if (gold == null) return
    val k24 = gold.rows["GOLD24K-EGP"] ?: return
    val k21 = gold.rows["GOLD21K-EGP"]
    val at = Fmt.parseWhen(k24.observedAt)
    val fresh = at != null && (System.currentTimeMillis() - at) < 18L * 3600_000L
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp).clickable { onClick() }
    ) {
        Row(Modifier.padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(
                    "الدهب", fontSize = 11.sp, fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                if (fresh) {
                    Text(
                        "عيار ٢٤ ${Fmt.num(k24.value, 0)}" +
                            (if (k21 != null) " · عيار ٢١ ${Fmt.num(k21.value, 0)}" else "") + " جنيه",
                        fontSize = 14.sp, fontWeight = FontWeight.ExtraBold,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    Text(
                        "قراءة ${Fmt.whenIso(k24.observedAt)} · ${k24.sourceId}",
                        fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                } else {
                    Text(
                        "آخر قراءة ${Fmt.whenIso(k24.observedAt)} — مفيش قراءة حديثة",
                        fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            Text(
                "مرصد الذهب ›", fontSize = 12.sp, fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary
            )
        }
    }
}
