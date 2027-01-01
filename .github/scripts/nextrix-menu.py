#!/usr/bin/env python3
"""Etapa 2: menu lateral organizado na base Winlator-Ludashi 5.x.

Rodar na raiz da arvore da branch feat/memory-core-8gb-v0.2.9, DEPOIS do
nextrix-theme.py (etapa 1):
    python3 .github/scripts/nextrix-theme.py
    python3 .github/scripts/nextrix-menu.py

O que faz: destrava e exibe o DrawerLayout + NavigationView que a 5.x ja
tem (estava travado fechado e escondido), esconde a barra inferior,
hamburguer na toolbar abre/fecha o menu, voltar fecha o menu antes de
sair, e o menu em lista fica na ordem organizada:
Shortcuts, Containers, File Manager, Input Controls, Contents,
Adrenotools GPU Drivers, Steam, Settings, About.
Contents e Adrenotools ligam nos fragmentos reais que ja existem na base
(ContentsFragment e AdrenotoolsFragment). Todas as funcoes da 5.x ficam;
so muda a navegacao. Landscape moderno nao e mexido nesta etapa.
Idempotente; ancoras conferidas antes de escrever, erro claro se nao
bater, nada aplicado pela metade.
"""
import pathlib
import sys

ROOT = pathlib.Path.cwd()
MAIN = ROOT / "app/src/main/java/com/winlator/cmod/MainActivity.java"
LAYOUT = ROOT / "app/src/main/res/layout/main_activity.xml"
MENU = ROOT / "app/src/main/res/menu/main_menu.xml"
MARKER = "// NEXTRIX etapa 2: menu lateral organizado"

NEW_MENU = """<?xml version="1.0" encoding="utf-8"?>
<menu xmlns:android="http://schemas.android.com/apk/res/android">
    <group android:checkableBehavior="single">
        <item android:icon="@drawable/icon_shortcut" android:id="@+id/main_menu_shortcuts" android:title="@string/shortcuts" />
        <item android:icon="@drawable/icon_menu_container" android:id="@+id/main_menu_containers" android:title="@string/containers" />
        <item android:icon="@drawable/icon_menu_file_manager" android:id="@+id/main_menu_file_manager" android:title="File Manager" />
        <item android:icon="@drawable/icon_gamepad" android:id="@+id/main_menu_input_controls" android:title="@string/input_controls" />
        <item android:icon="@drawable/icon_menu_contents" android:id="@+id/main_menu_contents" android:title="@string/contents" />
        <item android:icon="@drawable/icon_menu_gpu" android:id="@+id/main_menu_adrenotools" android:title="@string/adrenotools_gpu_drivers" />
        <item android:icon="@drawable/icon_shortcut" android:id="@+id/main_menu_steam" android:title="Steam" />
        <item android:icon="@drawable/icon_settings" android:id="@+id/main_menu_settings" android:title="@string/settings" />
        <item android:icon="@drawable/icon_info" android:id="@+id/main_menu_about" android:title="@string/about" />
    </group>
</menu>
"""

# (arquivo, texto antigo exato, texto novo, ocorrencias esperadas)
PATCHES = [
    # destrava o drawer nos tres pontos que forcavam LOCKED_CLOSED
    (MAIN,
     "drawerLayout.setDrawerLockMode(DrawerLayout.LOCK_MODE_LOCKED_CLOSED);",
     "drawerLayout.setDrawerLockMode(DrawerLayout.LOCK_MODE_UNLOCKED); " + MARKER,
     3),
    # fundo do menu obsidiana NEXTRIX (etapa 1)
    (MAIN,
     'navigationView.setBackgroundColor(Color.parseColor("#0B0D12"));',
     'navigationView.setBackgroundColor(Color.parseColor("#000F00"));',
     1),
    (MAIN,
     "setNavigationViewItemTextColor(navigationView, Color.WHITE);",
     'setNavigationViewItemTextColor(navigationView, Color.parseColor("#E8ECEE"));',
     1),
    # hamburguer visivel na toolbar desde a abertura
    (MAIN,
     """        setSupportActionBar((androidx.appcompat.widget.Toolbar) mainToolbar);
        ActionBar actionBar = getSupportActionBar();
        if (actionBar != null) {
            actionBar.setDisplayHomeAsUpEnabled(false);
        }""",
     """        setSupportActionBar((androidx.appcompat.widget.Toolbar) mainToolbar);
        ActionBar actionBar = getSupportActionBar();
        if (actionBar != null) {
            actionBar.setDisplayHomeAsUpEnabled(true);
            actionBar.setHomeAsUpIndicator(R.drawable.ui_ic_menu);
        }""",
     1),
    (MAIN,
     """            if (actionBar != null) actionBar.setDisplayHomeAsUpEnabled(false);
            onNavigationItemSelected(navigationView.getMenu().findItem(menuItemId));""",
     """            if (actionBar != null) {
                actionBar.setDisplayHomeAsUpEnabled(true);
                actionBar.setHomeAsUpIndicator(R.drawable.ui_ic_menu);
            }
            onNavigationItemSelected(navigationView.getMenu().findItem(menuItemId));""",
     1),
    # toggleDrawer de verdade
    (MAIN,
     """    public void toggleDrawer() {
    }""",
     """    public void toggleDrawer() {
        if (drawerLayout == null) return;
        if (drawerLayout.isDrawerOpen(GravityCompat.START)) {
            drawerLayout.closeDrawer(GravityCompat.START);
        } else {
            drawerLayout.openDrawer(GravityCompat.START);
        }
    }""",
     1),
    # hamburguer abre/fecha o menu (detalhe e edicao continuam voltando)
    (MAIN,
     """            if (editInputControls) {
                onBackPressed();
                return true;
            }

            return true;""",
     """            if (editInputControls) {
                onBackPressed();
                return true;
            }

            toggleDrawer();
            return true;""",
     1),
    # voltar fecha o menu antes de qualquer outra coisa
    (MAIN,
     """    public void onBackPressed() {
        FragmentManager fragmentManager = getSupportFragmentManager();""",
     """    public void onBackPressed() {
        if (drawerLayout != null && drawerLayout.isDrawerOpen(GravityCompat.START)) {
            drawerLayout.closeDrawer(GravityCompat.START);
            return;
        }
        FragmentManager fragmentManager = getSupportFragmentManager();""",
     1),
    # barra inferior escondida de vez (quem chama nao a traz de volta)
    (MAIN,
     """    public void setBottomNavigationVisible(boolean visible) {
        if (bottomNavigation == null) return;
        bottomNavigation.setVisibility((visible && !detailMode && !isLandscapeOrientation()) ? View.VISIBLE : View.GONE);
    }""",
     """    public void setBottomNavigationVisible(boolean visible) {
        // Etapa 2: navegacao e o menu lateral; barra inferior fica escondida.
        if (bottomNavigation == null) return;
        bottomNavigation.setVisibility(View.GONE);
    }""",
     1),
    # fora de detalhe, o icone da toolbar volta a ser o hamburguer
    (MAIN,
     """        ActionBar actionBar = getSupportActionBar();
        if (actionBar != null) {
            actionBar.setDisplayHomeAsUpEnabled(detail);
            if (detail) actionBar.setHomeAsUpIndicator(R.drawable.ui_ic_back);
        }""",
     """        ActionBar actionBar = getSupportActionBar();
        if (actionBar != null) {
            actionBar.setDisplayHomeAsUpEnabled(true);
            actionBar.setHomeAsUpIndicator(detail ? R.drawable.ui_ic_back : R.drawable.ui_ic_menu);
        }""",
     1),
    # Contents e Adrenotools: fragmentos reais da base 5.x
    (MAIN,
     """            case R.id.main_menu_file_manager:
                show(FileManagerFragment.class, FileManagerFragment::new);
                break;""",
     """            case R.id.main_menu_file_manager:
                show(FileManagerFragment.class, FileManagerFragment::new);
                break;
            case R.id.main_menu_contents:
                show(ContentsFragment.class, ContentsFragment::new);
                break;
            case R.id.main_menu_adrenotools:
                show(AdrenotoolsFragment.class, AdrenotoolsFragment::new);
                break;""",
     1),
    # item marcado acompanha o destino e o menu fecha ao escolher
    (MAIN,
     """            case R.id.main_menu_about:
                showAboutDialog();
                break;
        }
        return true;
    }""",
     """            case R.id.main_menu_about:
                showAboutDialog();
                break;
        }
        if (navigationView != null) navigationView.setCheckedItem(destinationId);
        if (drawerLayout != null) drawerLayout.closeDrawer(GravityCompat.START);
        return true;
    }""",
     1),
    # layout: barra inferior escondida
    (LAYOUT,
     """        <com.winlator.cmod.ui.WinZBottomNavigationView
            android:id="@+id/BottomNavigation\"""",
     """        <com.winlator.cmod.ui.WinZBottomNavigationView
            android:id="@+id/BottomNavigation"
            android:visibility="gone\"""",
     1),
    # layout: drawer visivel (era visibility=gone)
    (LAYOUT,
     """        android:background="@drawable/ui_glass_background"
        android:orientation="vertical"
        android:visibility="gone">""",
     """        android:background="@drawable/ui_glass_background"
        android:orientation="vertical">""",
     1),
]


def fail(msg):
    print("nextrix-menu: " + msg, file=sys.stderr)
    sys.exit(1)


def main():
    for path in (MAIN, LAYOUT, MENU):
        if not path.is_file():
            fail("arquivo nao encontrado: %s (rode na raiz da branch)" % path)

    texts = {p: p.read_text(encoding="utf-8") for p in (MAIN, LAYOUT, MENU)}

    if MARKER in texts[MAIN] and "main_menu_contents" in texts[MENU]:
        print("Nextrix menu already applied")
        return

    # confere todas as ancoras antes de escrever qualquer arquivo
    for path, old, _new, count in PATCHES:
        found = texts[path].count(old)
        if found != count:
            fail("ancora nao bateu em %s: esperado %d, achei %d\n---\n%s\n---"
                 % (path.name, count, found, old[:300]))

    for path, old, new, _count in PATCHES:
        texts[path] = texts[path].replace(old, new)

    MAIN.write_text(texts[MAIN], encoding="utf-8")
    LAYOUT.write_text(texts[LAYOUT], encoding="utf-8")
    MENU.write_text(NEW_MENU, encoding="utf-8")
    print("Nextrix menu applied")


if __name__ == "__main__":
    main()
