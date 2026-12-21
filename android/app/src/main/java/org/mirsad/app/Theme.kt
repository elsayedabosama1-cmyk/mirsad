package org.mirsad.app

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Density

enum class ThemeMode { SYSTEM, LIGHT, DARK }

// ألوان الهوية: كحلي مِرصد + أحمر العاجل
private val Navy = Color(0xFF0E2147)
private val NavyDeep = Color(0xFF0A1428)
private val Blue = Color(0xFF1B4A9C)
private val BlueLight = Color(0xFF7FA6E0)
private val Red = Color(0xFFC8102E)

val LightScheme = lightColorScheme(
    primary = Blue,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFDCE7FA),
    onPrimaryContainer = Navy,
    secondary = Red,
    onSecondary = Color.White,
    background = Color(0xFFEAF1FB),
    onBackground = Color(0xFF14213D),
    surface = Color.White,
    onSurface = Color(0xFF14213D),
    surfaceVariant = Color(0xFFF2F6FC),
    onSurfaceVariant = Color(0xFF5D6A85),
    outline = Color(0xFFD8E1EF),
    outlineVariant = Color(0xFFE4EAF4),
    error = Red,
    onError = Color.White,
)

val DarkScheme = darkColorScheme(
    primary = BlueLight,
    onPrimary = Color(0xFF08152B),
    primaryContainer = Color(0xFF1E3A66),
    onPrimaryContainer = Color(0xFFDCE7FA),
    secondary = Color(0xFFFF8A97),
    onSecondary = Color(0xFF3A0710),
    background = Color(0xFF0A1428),
    onBackground = Color(0xFFEEF1FA),
    surface = Color(0xFF13213D),
    onSurface = Color(0xFFEEF1FA),
    surfaceVariant = Color(0xFF1A2A4A),
    onSurfaceVariant = Color(0xFF9AA5C0),
    outline = Color(0xFF243450),
    outlineVariant = Color(0xFF1E2C48),
    error = Color(0xFFFF8A97),
    onError = Color(0xFF3A0710),
)

@Composable
fun MirsadTheme(mode: ThemeMode, fontScale: Float, content: @Composable () -> Unit) {
    val dark = when (mode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
    }
    val d = LocalDensity.current
    val scale = fontScale.coerceIn(0.85f, 1.35f)
    CompositionLocalProvider(LocalDensity provides Density(d.density, scale)) {
        MaterialTheme(colorScheme = if (dark) DarkScheme else LightScheme, content = content)
    }
}

/** لون الهيدر: كحلي في الوضعين عشان الهوية تفضل ثابتة. */
val HeaderNavy: Color get() = Navy
val HeaderNavyDeep: Color get() = NavyDeep
