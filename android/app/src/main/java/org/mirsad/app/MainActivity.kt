package org.mirsad.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.sp

sealed class Dest {
    object Home : Dest()
    object News : Dest()
    object Watch : Dest()
    object Analysis : Dest()
    object Settings : Dest()
    data class Article(val item: NewsItem) : Dest()
    object Saved : Dest()
    object Alerts : Dest()
    object Sections : Dest()
    object Sources : Dest()
    object Search : Dest()
    object About : Dest()
    object Privacy : Dest()
    data class WatchResults(val term: String) : Dest()
    object Reports : Dest()
    object Forecast : Dest()
    object Account : Dest()
    object Gold : Dest()
    object AccountAlerts : Dest()
}

class MainActivity : ComponentActivity() {
    private val vm: AppVm by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
        setContent { MirsadApp(vm) }
    }
}

private data class Tab(val label: String, val icon: ImageVector, val dest: Dest)

private val TABS = listOf(
    Tab("الرئيسية", Icons.Filled.Home, Dest.Home),
    Tab("الأخبار", Icons.Filled.List, Dest.News),
    Tab("الرصد", Icons.Filled.Notifications, Dest.Watch),
    Tab("التحليل", Icons.Filled.Info, Dest.Analysis),
    Tab("الإعدادات", Icons.Filled.Settings, Dest.Settings),
)

@Composable
fun MirsadApp(vm: AppVm) {
    MirsadTheme(vm.prefs.theme, vm.prefs.fontScale) {
        var stack by remember { mutableStateOf(listOf<Dest>(Dest.Home)) }
        val dest = stack.last()
        val push: (Dest) -> Unit = { d -> stack = stack + d }
        val pop: () -> Unit = { if (stack.size > 1) stack = stack.dropLast(1) }
        BackHandler(enabled = stack.size > 1) { pop() }

        val currentTab = TABS.indexOfFirst { it.dest::class == dest::class }
        val hideBar = dest is Dest.Article

        Scaffold(
            containerColor = MaterialTheme.colorScheme.background,
            bottomBar = {
                if (!hideBar) {
                    NavigationBar(containerColor = HeaderNavy, contentColor = Color.White) {
                        TABS.forEachIndexed { i, t ->
                            NavigationBarItem(
                                selected = i == currentTab,
                                onClick = { stack = listOf(t.dest) },
                                icon = { Icon(t.icon, contentDescription = t.label) },
                                label = { Text(t.label, fontSize = 11.sp) },
                                colors = NavigationBarItemDefaults.colors(
                                    selectedIconColor = Color.White,
                                    selectedTextColor = Color.White,
                                    unselectedIconColor = Color(0xFF9FB0CC),
                                    unselectedTextColor = Color(0xFF9FB0CC),
                                    indicatorColor = Color(0xFF1B4A9C)
                                )
                            )
                        }
                    }
                }
            }
        ) { pad ->
            Box(Modifier.fillMaxSize().padding(pad)) {
                when (dest) {
                    is Dest.Home -> HomeScreen(vm, push)
                    is Dest.News -> NewsScreen(vm, null, push)
                    is Dest.Watch -> WatchScreen(vm, push)
                    is Dest.Analysis -> AnalysisScreen(vm, push)
                    is Dest.Settings -> SettingsScreen(vm, push)
                    is Dest.Article -> ArticleScreen(vm, dest.item, pop, push)
                    is Dest.Saved -> SavedScreen(vm, push, pop)
                    is Dest.Alerts -> AlertsScreen(vm, push, pop)
                    is Dest.Sections -> SectionsScreen(vm, push, pop)
                    is Dest.Sources -> SourcesScreen(vm, push, pop)
                    is Dest.Search -> SearchScreen(vm, push, pop)
                    is Dest.About -> AboutScreen(vm, pop)
                    is Dest.Privacy -> PrivacyScreen(pop)
                    is Dest.WatchResults -> WatchResultsScreen(vm, dest.term, push, pop)
                    is Dest.Reports -> ReportsScreen(vm, pop)
                    is Dest.Forecast -> ForecastScreen(pop)
                    is Dest.Account -> AccountScreen(vm, push, pop)
                    is Dest.Gold -> GoldScreen(vm, pop)
                    is Dest.AccountAlerts -> AccountAlertsScreen(vm, pop)
                }
            }
        }
    }
}
