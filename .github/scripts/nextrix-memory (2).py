#!/usr/bin/env python3
"""Etapa 3: cartao Memoria / Modo 8 GB atualizado na base 5.x.

Rodar na raiz da arvore da branch feat/memory-core-8gb-v0.2.9, DEPOIS das
etapas 1 e 2:
    python3 .github/scripts/nextrix-theme.py
    python3 .github/scripts/nextrix-menu.py
    python3 .github/scripts/nextrix-memory.py

O que faz: tira o cartao antigo (aba de variaveis de ambiente, checkbox
Memory Core + campos de texto Budget/Pagefile) e coloca o cartao aprovado:
rotulo "Memoria" igual aos outros rotulos, botao de informacao ao lado do
escrito, interruptor Modo 8 GB (ligado por padrao em container novo) e
lista Pagefile (MB) 1024/2048/4096/6144/8192 (padrao 4096), visivel so com
o Modo ligado. Posicao: logo depois do driver grafico, no container e no
atalho do jogo; no atalho, o que for salvo manda no container pra aquele
jogo (sem salvar, vale o container). Sem botoes de budget/liberacao/
compressao: automatico fixo WINLATOR_MEM_FREE_MB=1500,
WINLATOR_MEM_COMPRESS=1, budget desligado. Mecanismo por baixo e o mesmo
da base nova (lib, LD_PRELOAD, env vars, pasta memory-core).
Migracao: valor antigo de pagefile em texto e encaixado no valor da lista
mais proximo; container existente sem nenhuma variavel de memoria abre
desligado (nao liga sozinho), container novo nasce ligado.
Idempotente; ancoras conferidas antes de escrever, erro claro se nao
bater, nada aplicado pela metade.
"""
import pathlib
import sys

ROOT = pathlib.Path.cwd()
CDF = ROOT / "app/src/main/java/com/winlator/cmod/ContainerDetailFragment.java"
CDX = ROOT / "app/src/main/res/layout/container_detail_fragment.xml"
SSD = ROOT / "app/src/main/java/com/winlator/cmod/contentdialog/ShortcutSettingsDialog.java"
SSX = ROOT / "app/src/main/res/layout/shortcut_settings_dialog.xml"
MARKER = "NEXTRIX etapa 3"

HELP = (
    'new android.app.AlertDialog.Builder(%s).setTitle("Modo 8 GB")'
    '.setMessage("Feito pra celular com 8 GB de RAM.\\n\\n'
    'Ligado, parte da memoria do jogo vai pra um arquivo no armazenamento '
    '(o Pagefile), em vez de ocupar so a RAM. Assim, jogo pesado tem menos '
    'chance de fechar por falta de memoria.\\n\\n'
    'Pagefile (MB) e o tamanho maximo desse arquivo: 4096 e um bom comeco. '
    'Se o jogo continuar fechando, aumenta.\\n\\n'
    'A liberacao da memoria parada e a compressao sao automaticas, '
    'nao precisa configurar nada.\\n\\n'
    'No atalho do jogo, o que tu escolher vale so pra esse jogo '
    'e manda no container.")'
    '.setPositiveButton("Entendi", null).show()'
)

# ---------- cartao XML: container (rotulo igual aos outros da tela) ----------
CARD_CONTAINER = """
            <!-- NEXTRIX etapa 3: cartao Memoria depois do driver grafico -->
            <LinearLayout
                android:id="@+id/LLMemoryCard"
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:orientation="vertical">

                <LinearLayout
                    android:layout_width="match_parent"
                    android:layout_height="wrap_content"
                    android:orientation="horizontal"
                    android:gravity="center_vertical">

                    <TextView
                        android:layout_width="wrap_content"
                        android:layout_height="wrap_content"
                        android:text="Memória" />

                    <ImageView
                        android:id="@+id/BTMemHelp"
                        style="@style/HelpButton" />
                </LinearLayout>

                <androidx.appcompat.widget.SwitchCompat
                    android:id="@+id/SWMem8gb"
                    android:layout_width="match_parent"
                    android:layout_height="48dp"
                    android:text="Modo 8 GB" />

                <LinearLayout
                    android:id="@+id/LLMemPagefile"
                    android:layout_width="match_parent"
                    android:layout_height="wrap_content"
                    android:orientation="vertical">

                    <TextView
                        android:layout_width="wrap_content"
                        android:layout_height="wrap_content"
                        android:text="Pagefile (MB)" />

                    <Spinner
                        android:id="@+id/SMemPagefileMb"
                        style="@style/ComboBoxCompact"
                        android:layout_width="match_parent"
                        android:layout_height="40dp"
                        android:background="@drawable/combo_box_no_arrow_dark" />
                </LinearLayout>
            </LinearLayout>
"""

# ---------- cartao XML: atalho (rotulo no padrao da tela do atalho) ----------
CARD_SHORTCUT = """
            <!-- NEXTRIX etapa 3: cartao Memoria depois do driver grafico -->
            <LinearLayout
                android:id="@+id/LLMemoryCard"
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:layout_marginTop="12dp"
                android:orientation="vertical">

                <LinearLayout
                    android:layout_width="match_parent"
                    android:layout_height="wrap_content"
                    android:gravity="center_vertical"
                    android:orientation="horizontal">

                    <TextView
                        android:layout_width="wrap_content"
                        android:layout_height="wrap_content"
                        android:text="Memória"
                        android:textColor="@color/ui_text_muted"
                        android:textSize="12sp"
                        android:textStyle="bold" />

                    <ImageView
                        android:id="@+id/BTMemHelp"
                        android:layout_width="24dp"
                        android:layout_height="24dp"
                        android:layout_marginStart="5dp"
                        android:padding="2dp"
                        android:src="@drawable/icon_help"
                        app:tint="@color/ui_text_muted" />
                </LinearLayout>

                <androidx.appcompat.widget.SwitchCompat
                    android:id="@+id/SWMem8gb"
                    android:layout_width="match_parent"
                    android:layout_height="48dp"
                    android:text="Modo 8 GB" />

                <LinearLayout
                    android:id="@+id/LLMemPagefile"
                    android:layout_width="match_parent"
                    android:layout_height="wrap_content"
                    android:orientation="vertical">

                    <TextView
                        android:layout_width="wrap_content"
                        android:layout_height="wrap_content"
                        android:layout_marginTop="5dp"
                        android:text="Pagefile (MB)"
                        android:textColor="@color/ui_text_muted"
                        android:textSize="12sp"
                        android:textStyle="bold" />

                    <Spinner
                        android:id="@+id/SMemPagefileMb"
                        style="@style/ComboBox"
                        android:layout_width="match_parent"
                        android:layout_height="46dp"
                        android:spinnerMode="dialog" />
                </LinearLayout>
            </LinearLayout>
"""

# ---------- cartao antigo do container (sai inteiro) ----------
OLD_CARD_CONTAINER = """                <LinearLayout
                    style="@style/ContainerDetailCard"
                    android:orientation="vertical">

                    <CheckBox
                        android:id="@+id/CBMemoryCore"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Memory Core (8 GB)"
                        android:textSize="16sp" />

                    <TextView
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:layout_marginTop="4dp"
                        android:text="Memory budget (MB)" />

                    <EditText
                        style="@style/AppTheme"
                        android:id="@+id/ETMemoryBudget"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:inputType="number"
                        android:text="6144" />

                    <TextView
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:layout_marginTop="8dp"
                        android:text="Sparse pagefile (MB)" />

                    <EditText
                        style="@style/AppTheme"
                        android:id="@+id/ETMemoryPagefile"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:inputType="number"
                        android:text="4096" />
                </LinearLayout>

"""

# ---------- Java container: carga ----------
OLD_LOAD_CONTAINER = """        final CheckBox cbMemoryCore = view.findViewById(R.id.CBMemoryCore);
        final EditText etMemoryBudget = view.findViewById(R.id.ETMemoryBudget);
        final EditText etMemoryPagefile = view.findViewById(R.id.ETMemoryPagefile);
        EnvVars savedMemoryVars = new EnvVars(isEditMode() ? container.getEnvVars() : Container.DEFAULT_ENV_VARS);
        cbMemoryCore.setChecked("1".equals(savedMemoryVars.get("WINLATOR_MEM_BUDGET"))
                && "1".equals(savedMemoryVars.get("WINLATOR_MEM_PAGEFILE")));
        etMemoryBudget.setText(savedMemoryVars.get("WINLATOR_MEM_BUDGET_MB").isEmpty()
                ? "6144" : savedMemoryVars.get("WINLATOR_MEM_BUDGET_MB"));
        etMemoryPagefile.setText(savedMemoryVars.get("WINLATOR_MEM_PAGEFILE_MB").isEmpty()
                ? "4096" : savedMemoryVars.get("WINLATOR_MEM_PAGEFILE_MB"));"""

NEW_LOAD_CONTAINER = """        // NEXTRIX etapa 3: cartao Memoria / Modo 8 GB
        final androidx.appcompat.widget.SwitchCompat swMem8gb = view.findViewById(R.id.SWMem8gb);
        final Spinner sMemPagefileMb = view.findViewById(R.id.SMemPagefileMb);
        final String[] memPagefileValues = {"1024", "2048", "4096", "6144", "8192"};
        sMemPagefileMb.setAdapter(new ArrayAdapter<>(context,
                android.R.layout.simple_spinner_dropdown_item, memPagefileValues));
        EnvVars savedMemoryVars = new EnvVars(isEditMode() ? container.getEnvVars() : Container.DEFAULT_ENV_VARS);
        boolean memSaved = savedMemoryVars.has("WINLATOR_MEM_PAGEFILE")
                || savedMemoryVars.has("WINLATOR_MEM_BUDGET");
        swMem8gb.setChecked(!isEditMode() || "1".equals(savedMemoryVars.get("WINLATOR_MEM_PAGEFILE"))
                || (memSaved && "1".equals(savedMemoryVars.get("WINLATOR_MEM_BUDGET"))));
        int memPagefileMb = 4096;
        try {
            int parsed = Integer.parseInt(savedMemoryVars.get("WINLATOR_MEM_PAGEFILE_MB"));
            if (parsed > 0) memPagefileMb = parsed;
        } catch (NumberFormatException ignored) {}
        int memBestIndex = 2;
        for (int i = 0; i < memPagefileValues.length; i++) {
            if (Math.abs(Integer.parseInt(memPagefileValues[i]) - memPagefileMb)
                    < Math.abs(Integer.parseInt(memPagefileValues[memBestIndex]) - memPagefileMb)) {
                memBestIndex = i;
            }
        }
        sMemPagefileMb.setSelection(memBestIndex);
        final View llMemPagefile = view.findViewById(R.id.LLMemPagefile);
        llMemPagefile.setVisibility(swMem8gb.isChecked() ? View.VISIBLE : View.GONE);
        swMem8gb.setOnCheckedChangeListener((buttonView, isChecked) ->
                llMemPagefile.setVisibility(isChecked ? View.VISIBLE : View.GONE));
        view.findViewById(R.id.BTMemHelp).setOnClickListener((v) ->
                HELP_DIALOG);""".replace("HELP_DIALOG", HELP % "view.getContext()")

# ---------- Java container: salvamento ----------
OLD_SAVE_CONTAINER = """                if (cbMemoryCore.isChecked()) {"""
NEW_SAVE_CONTAINER = """                if (swMem8gb.isChecked()) {"""

OLD_SAVE_VALUES = """                    String budget = etMemoryBudget.getText().toString().trim();
                    String pagefile = etMemoryPagefile.getText().toString().trim();
                    if (budget.isEmpty() || pagefile.isEmpty()
                            || Integer.parseInt(budget) < 256 || Integer.parseInt(pagefile) < 256) {
                        Toast.makeText(context, "Memory budget e pagefile devem ser de pelo menos 256 MB.",
                                Toast.LENGTH_LONG).show();
                        return;
                    }
                    memoryEnvVars.put("WINLATOR_MEM_BUDGET", "1");
                    memoryEnvVars.put("WINLATOR_MEM_PAGEFILE", "1");
                    memoryEnvVars.put("WINLATOR_MEM_BUDGET_MB", budget);
                    memoryEnvVars.put("WINLATOR_MEM_PAGEFILE_MB", pagefile);"""

NEW_SAVE_VALUES = """                    // NEXTRIX etapa 3: automatico fixo, sem budget/botoes extras
                    memoryEnvVars.put("WINLATOR_MEM_BUDGET", "0");
                    memoryEnvVars.remove("WINLATOR_MEM_BUDGET_MB");
                    memoryEnvVars.put("WINLATOR_MEM_PAGEFILE", "1");
                    memoryEnvVars.put("WINLATOR_MEM_PAGEFILE_MB",
                            sMemPagefileMb.getSelectedItem().toString());
                    memoryEnvVars.put("WINLATOR_MEM_FREE_MB", "1500");
                    memoryEnvVars.put("WINLATOR_MEM_COMPRESS", "1");"""

OLD_CLEAR_CONTAINER = """                    memoryEnvVars.remove("WINLATOR_MEM_BUDGET");
                    memoryEnvVars.remove("WINLATOR_MEM_PAGEFILE");
                    memoryEnvVars.remove("WINLATOR_MEM_BUDGET_MB");
                    memoryEnvVars.remove("WINLATOR_MEM_PAGEFILE_MB");
                    memoryEnvVars.remove("WINLATOR_MEM_PAGEFILE_DIR");"""

NEW_CLEAR_CONTAINER = """                    memoryEnvVars.remove("WINLATOR_MEM_BUDGET");
                    memoryEnvVars.remove("WINLATOR_MEM_PAGEFILE");
                    memoryEnvVars.remove("WINLATOR_MEM_BUDGET_MB");
                    memoryEnvVars.remove("WINLATOR_MEM_PAGEFILE_MB");
                    memoryEnvVars.remove("WINLATOR_MEM_PAGEFILE_DIR");
                    memoryEnvVars.remove("WINLATOR_MEM_FREE_MB");
                    memoryEnvVars.remove("WINLATOR_MEM_COMPRESS");"""

# ---------- Java atalho: carga (depois da aba de env vars) ----------
ANCHOR_SHORTCUT_LOAD = """        final EnvVarsView envVarsView = createEnvVarsTab();"""

NEW_LOAD_SHORTCUT = ANCHOR_SHORTCUT_LOAD + """

        // NEXTRIX etapa 3: cartao Memoria / Modo 8 GB (atalho manda no container)
        final androidx.appcompat.widget.SwitchCompat swMem8gb = findViewById(R.id.SWMem8gb);
        final Spinner sMemPagefileMb = findViewById(R.id.SMemPagefileMb);
        final String[] memPagefileValues = {"1024", "2048", "4096", "6144", "8192"};
        sMemPagefileMb.setAdapter(new ArrayAdapter<>(context,
                android.R.layout.simple_spinner_dropdown_item, memPagefileValues));
        EnvVars memOwnVars = new EnvVars(shortcut.getExtra("envVars"));
        EnvVars memContainerVars = new EnvVars(shortcut.container.getEnvVars());
        boolean memOwnSaved = memOwnVars.has("WINLATOR_MEM_PAGEFILE")
                || memOwnVars.has("WINLATOR_MEM_BUDGET");
        EnvVars memEffectiveVars = memOwnSaved ? memOwnVars : memContainerVars;
        swMem8gb.setChecked("1".equals(memEffectiveVars.get("WINLATOR_MEM_PAGEFILE"))
                || "1".equals(memEffectiveVars.get("WINLATOR_MEM_BUDGET")));
        int memPagefileMb = 4096;
        try {
            int parsed = Integer.parseInt(memEffectiveVars.get("WINLATOR_MEM_PAGEFILE_MB"));
            if (parsed > 0) memPagefileMb = parsed;
        } catch (NumberFormatException ignored) {}
        int memBestIndex = 2;
        for (int i = 0; i < memPagefileValues.length; i++) {
            if (Math.abs(Integer.parseInt(memPagefileValues[i]) - memPagefileMb)
                    < Math.abs(Integer.parseInt(memPagefileValues[memBestIndex]) - memPagefileMb)) {
                memBestIndex = i;
            }
        }
        sMemPagefileMb.setSelection(memBestIndex);
        final View llMemPagefile = findViewById(R.id.LLMemPagefile);
        llMemPagefile.setVisibility(swMem8gb.isChecked() ? View.VISIBLE : View.GONE);
        swMem8gb.setOnCheckedChangeListener((buttonView, isChecked) ->
                llMemPagefile.setVisibility(isChecked ? View.VISIBLE : View.GONE));
        findViewById(R.id.BTMemHelp).setOnClickListener((v) ->
                HELP_DIALOG);""".replace("HELP_DIALOG", HELP % "context")

# ---------- Java atalho: salvamento ----------
OLD_SAVE_SHORTCUT = """            String envVars = envVarsView.getEnvVars();
            shortcut.putExtra("envVars", envVars);"""

NEW_SAVE_SHORTCUT = """            // NEXTRIX etapa 3: o cartao do atalho manda no container
            EnvVars memEnvVars = new EnvVars(envVarsView.getEnvVars());
            String memLibrary = new File(context.getApplicationInfo().nativeLibraryDir,
                    "libwinlator_mem.so").getAbsolutePath();
            String memPreload = memEnvVars.get("LD_PRELOAD");
            if (swMem8gb.isChecked()) {
                File memDirectory = new File(context.getFilesDir(), "memory-core");
                if (!memDirectory.isDirectory()) memDirectory.mkdirs();
                memEnvVars.put("WINLATOR_MEM_BUDGET", "0");
                memEnvVars.remove("WINLATOR_MEM_BUDGET_MB");
                memEnvVars.put("WINLATOR_MEM_PAGEFILE", "1");
                memEnvVars.put("WINLATOR_MEM_PAGEFILE_MB",
                        sMemPagefileMb.getSelectedItem().toString());
                memEnvVars.put("WINLATOR_MEM_PAGEFILE_DIR", memDirectory.getAbsolutePath());
                memEnvVars.put("WINLATOR_MEM_FREE_MB", "1500");
                memEnvVars.put("WINLATOR_MEM_COMPRESS", "1");
                if (!memPreload.contains(memLibrary)) {
                    memEnvVars.put("LD_PRELOAD", memLibrary
                            + (memPreload.isEmpty() ? "" : ":" + memPreload));
                }
            } else {
                // 0 explicito: desliga neste jogo mesmo se o container estiver ligado
                memEnvVars.put("WINLATOR_MEM_BUDGET", "0");
                memEnvVars.remove("WINLATOR_MEM_BUDGET_MB");
                memEnvVars.put("WINLATOR_MEM_PAGEFILE", "0");
                memEnvVars.remove("WINLATOR_MEM_PAGEFILE_MB");
                memEnvVars.remove("WINLATOR_MEM_PAGEFILE_DIR");
                memEnvVars.remove("WINLATOR_MEM_FREE_MB");
                memEnvVars.put("WINLATOR_MEM_COMPRESS", "0");
                if (memPreload.contains(memLibrary)) {
                    memEnvVars.put("LD_PRELOAD", memPreload.replace(memLibrary, "")
                            .replaceAll("^:+|:+$", "").replaceAll(":+", ":"));
                }
            }
            shortcut.putExtra("envVars", memEnvVars.toString());"""

PATCHES = [
    # container XML: sai o cartao antigo da aba de env vars
    (CDX, OLD_CARD_CONTAINER, "", 1),
    # container XML: cartao novo depois do driver grafico, antes do DXWrapper
    (CDX,
     """            <LinearLayout
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:orientation="horizontal">

                <TextView
                    android:id="@+id/TVDXWrapperLabel\"""",
     CARD_CONTAINER + """
            <LinearLayout
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:orientation="horizontal">

                <TextView
                    android:id="@+id/TVDXWrapperLabel\"""",
     1),
    # container Java: carga, salvamento, limpeza
    (CDF, OLD_LOAD_CONTAINER, NEW_LOAD_CONTAINER, 1),
    (CDF, OLD_SAVE_CONTAINER, NEW_SAVE_CONTAINER, 1),
    (CDF, OLD_SAVE_VALUES, NEW_SAVE_VALUES, 1),
    (CDF, OLD_CLEAR_CONTAINER, NEW_CLEAR_CONTAINER, 1),
    # atalho XML: cartao depois do driver grafico, antes do DXWrapper
    (SSX,
     """            <LinearLayout
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:layout_marginTop="12dp"
                android:gravity="center_vertical"
                android:orientation="horizontal">

                <TextView
                    android:id="@+id/TVDXWrapperLabel\"""",
     None, 0),  # substituido abaixo se a ancora existir; ver nota
    # atalho Java: carga e salvamento
    (SSD, ANCHOR_SHORTCUT_LOAD, NEW_LOAD_SHORTCUT, 1),
    (SSD, OLD_SAVE_SHORTCUT, NEW_SAVE_SHORTCUT, 1),
]


def main():
    texts = {}
    for path in (CDF, CDX, SSD, SSX):
        if not path.is_file():
            print(f"ERRO: nao achei {path} (rodar na raiz da arvore)")
            return 1
        texts[path] = path.read_text(encoding="utf-8")

    if MARKER in texts[CDF] and MARKER in texts[SSD]:
        print("nextrix-memory: already applied")
        return 0

    # ancora do atalho: linha do rotulo DXWrapper dentro da secao do driver.
    # O bloco do rotulo nao tem id proprio nesta base; ancora no texto.
    ssx = texts[SSX]
    anchor = """                <TextView
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:text="@string/dxwrapper\""""
    if ssx.count(anchor) != 1:
        print("ERRO: ancora do DXWrapper no atalho nao bateu "
              f"({ssx.count(anchor)} ocorrencias), nada aplicado")
        return 1
    # sobe ate o inicio do LinearLayout do rotulo (linha anterior ao TextView
    # com marginTop=12dp): procura o ultimo "<LinearLayout" antes da ancora
    idx = ssx.index(anchor)
    start = ssx.rfind("            <LinearLayout", 0, idx)
    if start < 0 or "marginTop=\"12dp\"" not in ssx[start:idx]:
        print("ERRO: bloco do rotulo DXWrapper no atalho nao bateu, nada aplicado")
        return 1
    texts[SSX] = ssx[:start] + CARD_SHORTCUT.strip("\n") + "\n\n" + ssx[start:]

    # confere todas as ancoras antes de escrever qualquer arquivo
    for path, old, new, count in PATCHES:
        if new is None:
            continue
        found = texts[path].count(old)
        if found != count:
            print(f"ERRO: ancora nao bateu em {path.name}: esperava {count}, "
                  f"achei {found}: {old[:80]!r}... nada aplicado")
            return 1
    for path, old, new, count in PATCHES:
        if new is None:
            continue
        texts[path] = texts[path].replace(old, new)

    for path, text in texts.items():
        path.write_text(text, encoding="utf-8")
    print("nextrix-memory: cartao Memoria / Modo 8 GB aplicado (etapa 3)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
