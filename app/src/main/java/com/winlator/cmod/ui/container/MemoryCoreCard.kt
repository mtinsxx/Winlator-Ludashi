package com.winlator.cmod.ui.container

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import com.winlator.cmod.container.Container
import com.winlator.cmod.ui.settings.SettingChoice
import com.winlator.cmod.ui.settings.SettingToggle
import com.winlator.cmod.ui.settings.SettingsCard
import com.winlator.cmod.ui.settings.SettingsDivider

@Composable
internal fun MemoryCoreCard(container: Container) {
    var budget by remember(container) { mutableStateOf(container.getMemBudget()) }
    var budgetMb by remember(container) { mutableStateOf(container.getMemBudgetMb().toString()) }
    var pagefile by remember(container) { mutableStateOf(container.getMemPagefile()) }
    var pagefileMb by remember(container) { mutableStateOf(container.getMemPagefileMb().toString()) }

    SettingsCard {
        SettingToggle("Memory budget (8 GB)", budget) {
            budget = it; container.setMemBudget(it); container.saveData()
        }
        SettingsDivider()
        SettingChoice("Budget (MB)", budgetMb, listOf("4096", "5120", "6144", "7168")) {
            budgetMb = it; container.setMemBudgetMb(it.toInt()); container.saveData()
        }
        SettingsDivider()
        SettingToggle("Sparse pagefile", pagefile) {
            pagefile = it; container.setMemPagefile(it); container.saveData()
        }
        SettingsDivider()
        SettingChoice("Pagefile (MB)", pagefileMb, listOf("1024", "2048", "4096", "6144", "8192")) {
            pagefileMb = it; container.setMemPagefileMb(it.toInt()); container.saveData()
        }
    }
}
