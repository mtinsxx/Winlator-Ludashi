"""Adds the Modo 8 GB card and library to Winlator-Ludashi v2.9.

Card: Modo 8 GB on/off and Pagefile (MB) only. Active release (below
1500 MB free) and zRAM compression are automatic, no buttons. Modo 8 GB
on = sparse pagefile on, memory budget off
(the budget was the part that did not help; the pagefile was).
"""
CORE = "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"

import base64, gzip, pathlib, sys

root = pathlib.Path(sys.argv[1]) / "app/src/main"
java = root / "java/com/winlator/cmod"

def edit(path, anchor, new, after=False, replace=False):
    t = path.read_bytes().decode().replace("\r\n", "\n")
    assert t.count(anchor) == 1, f"anchor not found in {path.name}: {anchor}"
    t = t.replace(anchor, new if replace else (anchor + new if after else new + anchor))
    path.write_bytes(t.encode())

# 1. native library
(root / "cpp/winlator/winlator_mem.c").write_bytes(gzip.decompress(base64.b64decode(CORE)))
with open(root / "cpp/CMakeLists.txt", "a") as f:
    f.write("\n# Memory Core for 8 GB devices, loaded with LD_PRELOAD\n"
            "add_library(winlator_mem SHARED winlator/winlator_mem.c)\n"
            "target_link_libraries(winlator_mem dl)\n")

# 2. load it when the game starts
edit(java / "xenvironment/components/GuestProgramLauncherComponent.java",
     '        if (this.envVars.has("MANGOHUD")) {', """        boolean mem8gb = "1".equals(shortcut != null
                ? shortcut.getExtra("mem8gb", container.getExtra("mem8gb", "1"))
                : container.getExtra("mem8gb", "1"));
        if (mem8gb) {
            File src = new File(context.getApplicationInfo().nativeLibraryDir, "libwinlator_mem.so");
            File dst = new File(imageFs.getLibDir(), "libwinlator_mem.so");
            try {
                java.nio.file.Files.copy(src.toPath(), dst.toPath(),
                        java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            } catch (Exception e) {
                Log.e("GuestProgramLauncherComponent", "Memory Core copy failed: " + e);
            }
            if (dst.isFile()) {
                ld_preload = dst.getPath() + (ld_preload.isEmpty() ? "" : ":" + ld_preload);
                envVars.put("LD_PRELOAD", ld_preload);
                File pfDir = new File(rootDir, "usr/var/cache/winlator-mem");
                pfDir.mkdirs();
                File logDir = new File(android.os.Environment.getExternalStorageDirectory(), "Winlator/memoria");
                logDir.mkdirs();
                envVars.put("WINLATOR_MEM_BUDGET", "0");
                envVars.put("WINLATOR_MEM_PAGEFILE", "1");
                envVars.put("WINLATOR_MEM_PAGEFILE_MB", shortcut != null
                        ? shortcut.getExtra("memPagefileMb", container.getExtra("memPagefileMb", "4096"))
                        : container.getExtra("memPagefileMb", "4096"));
                envVars.put("WINLATOR_MEM_FREE_MB", "1500");
                envVars.put("WINLATOR_MEM_COMPRESS", "1");
                envVars.put("WINLATOR_MEM_PAGEFILE_DIR", pfDir.getPath());
                envVars.put("WINLATOR_MEM_STATUS_DIR", logDir.getPath());
                envVars.put("WINLATOR_MEM_LOG", new File(logDir, "core.log").getPath());
            }
        }

""")

# 3. the card
def row(kind, ident, text=""):
    if kind == "switch":
        return (f'<androidx.appcompat.widget.SwitchCompat android:id="@+id/{ident}" '
                f'android:layout_width="match_parent" android:layout_height="48dp" android:text="{text}" />\n')
    return (f'<TextView android:layout_width="wrap_content" android:layout_height="wrap_content" android:text="{text}" />\n'
            f'<Spinner style="@style/ComboBox" android:id="@+id/{ident}" android:layout_width="match_parent" android:layout_height="48dp" />\n')

card = ('\n<LinearLayout android:id="@+id/LLMemoryCard" android:layout_width="match_parent" '
        'android:layout_height="wrap_content" android:orientation="vertical">\n'
        '<LinearLayout android:layout_width="match_parent" android:layout_height="wrap_content" '
        'android:orientation="horizontal" android:gravity="center_vertical">\n'
        '<TextView android:layout_width="wrap_content" android:layout_height="wrap_content" '
        'android:text="Memória" />\n'
        '<ImageView android:id="@+id/BTMemHelp" style="@style/HelpButton" />\n'
        '</LinearLayout>\n'
        + '<LinearLayout android:layout_width="match_parent" android:layout_height="wrap_content" '
          'android:orientation="horizontal" android:gravity="center_vertical">\n'
          '<androidx.appcompat.widget.SwitchCompat android:id="@+id/SWMem8gb" '
          'android:layout_width="0dp" android:layout_weight="1" android:layout_height="48dp" '
          'android:text="Modo 8 GB" />\n</LinearLayout>\n'
        + '<LinearLayout android:id="@+id/LLMemPagefile" android:layout_width="match_parent" '
          'android:layout_height="wrap_content" android:orientation="vertical">\n'
        + row("spinner", "SMemPagefileMb", "Pagefile (MB)") + "</LinearLayout>\n"
        + "</LinearLayout>\n")
layout = root / "res/layout/container_detail_fragment.xml"
t = layout.read_bytes().decode().replace("\r\n", "\n")
i = t.index('@string/dxwrapper')
i = t.rindex("<LinearLayout", 0, i)
layout.write_bytes((t[:i] + card + t[i:]).encode())

# 4. load and save the values
frag = java / "ContainerDetailFragment.java"
edit(frag, "        createDrivesTab(view);\n", "        setupMemoryCard(view);\n", after=True)
edit(frag, "                    container.saveData();\n                    saveWineRegistryKeys(view);\n",
     "                    saveMemoryCard(view, container);\n", )
edit(frag, "                            this.container = container;\n",
     "                            saveMemoryCard(view, container);\n                            container.saveData();\n", after=True)

methods = """    private void memorySpinner(View view, int id, String key, String fallback, String... values) {
        android.widget.Spinner spinner = view.findViewById(id);
        spinner.setAdapter(new android.widget.ArrayAdapter<>(getContext(),
                android.R.layout.simple_spinner_dropdown_item, values));
        String current = isEditMode() ? container.getExtra(key, fallback) : fallback;
        spinner.setSelection(Math.max(0, java.util.Arrays.asList(values).indexOf(current)));
    }

    private void setupMemoryCard(View view) {
        androidx.appcompat.widget.SwitchCompat modo = view.findViewById(R.id.SWMem8gb);
        modo.setChecked(!isEditMode() || "1".equals(container.getExtra("mem8gb", "1")));
        memorySpinner(view, R.id.SMemPagefileMb, "memPagefileMb", "4096", "1024", "2048", "4096", "6144", "8192");
        View pagefileBox = view.findViewById(R.id.LLMemPagefile);
        pagefileBox.setVisibility(modo.isChecked() ? View.VISIBLE : View.GONE);
        modo.setOnCheckedChangeListener((buttonView, isChecked) ->
                pagefileBox.setVisibility(isChecked ? View.VISIBLE : View.GONE));
        view.findViewById(R.id.BTMemHelp).setOnClickListener((v) ->
                new android.app.AlertDialog.Builder(view.getContext()).setTitle("Modo 8 GB").setMessage("Feito pra celular com 8 GB de RAM.\\n\\nLigado, parte da memória do jogo vai pra um arquivo no armazenamento (o Pagefile), em vez de ocupar só a RAM. Assim, jogo pesado tem menos chance de fechar por falta de memória.\\n\\nPagefile (MB) é o tamanho máximo desse arquivo: 4096 é um bom começo. Se o jogo continuar fechando, aumenta.\\n\\nA liberação da memória parada e a compressão são automáticas, não precisa configurar nada.\\n\\nNo atalho do jogo, o que tu escolher vale só pra esse jogo e manda no container.").setPositiveButton("Entendi", null).show());
    }

    private void saveMemoryCard(View view, Container target) {
        androidx.appcompat.widget.SwitchCompat modo = view.findViewById(R.id.SWMem8gb);
        android.widget.Spinner pagefileMb = view.findViewById(R.id.SMemPagefileMb);
        target.putExtra("mem8gb", modo.isChecked() ? "1" : "0");
        target.putExtra("memPagefile", modo.isChecked() ? "1" : "0");
        target.putExtra("memBudget", "0");
        target.putExtra("memPagefileMb", pagefileMb.getSelectedItem().toString());
    }

"""
t = frag.read_text()
i = t.index("    public boolean isEditMode()")
frag.write_text(t[:i] + methods + t[i:])
print("Memory card added to 2.9")

# 5. same card in the game shortcut, after the graphics driver, overriding the container
layout = root / "res/layout/shortcut_settings_dialog.xml"
t2 = layout.read_bytes().decode().replace("\r\n", "\n")
i = t2.index('@string/dxwrapper')
i = t2.rindex("<LinearLayout", 0, i)
layout.write_bytes((t2[:i] + card + t2[i:]).encode())

dlg = java / "contentdialog/ShortcutSettingsDialog.java"
edit(dlg, "        setOnConfirmCallback(() -> {\n", """        final androidx.appcompat.widget.SwitchCompat swMem8gb =
                (androidx.appcompat.widget.SwitchCompat) findViewById(R.id.SWMem8gb);
        final android.widget.Spinner sMemPagefileMb =
                (android.widget.Spinner) findViewById(R.id.SMemPagefileMb);
        swMem8gb.setChecked("1".equals(shortcut.getExtra("mem8gb",
                shortcut.container.getExtra("mem8gb", "1"))));
        sMemPagefileMb.setAdapter(new android.widget.ArrayAdapter<>(context,
                android.R.layout.simple_spinner_dropdown_item,
                new String[]{"1024", "2048", "4096", "6144", "8192"}));
        sMemPagefileMb.setSelection(Math.max(0, java.util.Arrays.asList(
                "1024", "2048", "4096", "6144", "8192").indexOf(
                shortcut.getExtra("memPagefileMb",
                        shortcut.container.getExtra("memPagefileMb", "4096")))));
        final View llMemPagefile = findViewById(R.id.LLMemPagefile);
        llMemPagefile.setVisibility(swMem8gb.isChecked() ? View.VISIBLE : View.GONE);
        swMem8gb.setOnCheckedChangeListener((buttonView, isChecked) ->
                llMemPagefile.setVisibility(isChecked ? View.VISIBLE : View.GONE));
        findViewById(R.id.BTMemHelp).setOnClickListener((v) ->
                new android.app.AlertDialog.Builder(context).setTitle("Modo 8 GB").setMessage("Feito pra celular com 8 GB de RAM.\\n\\nLigado, parte da memória do jogo vai pra um arquivo no armazenamento (o Pagefile), em vez de ocupar só a RAM. Assim, jogo pesado tem menos chance de fechar por falta de memória.\\n\\nPagefile (MB) é o tamanho máximo desse arquivo: 4096 é um bom começo. Se o jogo continuar fechando, aumenta.\\n\\nA liberação da memória parada e a compressão são automáticas, não precisa configurar nada.\\n\\nNo atalho do jogo, o que tu escolher vale só pra esse jogo e manda no container.").setPositiveButton("Entendi", null).show());

""")
edit(dlg, "                // Save all changes to the shortcut\n                shortcut.saveData();\n",
     '                shortcut.putExtra("mem8gb", swMem8gb.isChecked() ? "1" : "0");\n'
     '                shortcut.putExtra("memPagefileMb", sMemPagefileMb.getSelectedItem().toString());\n')

# 6. the GitLab host for ImageFS/Proton is gone (404): if the workflow already
# extracted them from the official v2.9 APK, do not download or check remotely
gradle = pathlib.Path(sys.argv[1]) / "app/build.gradle"
edit(gradle, """    doLast {
        if (!imageFS.exists()) {""",
     """    doLast {
        if (imageFS.exists() && imageFS.length() > 0) {
            println("ImageFS already present, skipping download.\\n")
            return
        }
        if (!imageFS.exists()) {""", replace=True)
edit(gradle, """    doLast {
        if (!protonARM64EC.exists()) {""",
     """    doLast {
        if (protonARM64EC.exists() && protonARM64EC.length() > 0
                && protonX8664.exists() && protonX8664.length() > 0) {
            println("Proton already present, skipping download.\\n")
            return
        }
        if (!protonARM64EC.exists()) {""", replace=True)

# 7. File Manager: menu item, MainActivity case and a real fragment
edit(root / "res/menu/main_menu.xml",
     '        <item android:icon="@drawable/icon_open" android:id="@+id/main_menu_contents" android:title="@string/contents"/>\n',
     '        <item android:icon="@drawable/icon_open" android:id="@+id/main_menu_file_manager" android:title="File Manager"/>\n',
     after=True)
edit(java / "MainActivity.java",
     """            case R.id.main_menu_contents:
                show(new ContentsFragment(), false);  // Forward animation
                break;
""",
     """            case R.id.main_menu_file_manager:
                show(new FileManagerFragment(), false);
                break;
""", after=True)

(java / "FileManagerFragment.java").write_text("""package com.winlator.cmod;

import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.Bundle;
import android.os.Environment;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.List;
import java.util.Locale;

public class FileManagerFragment extends Fragment {
    private File currentDir;
    private final List<File> entries = new ArrayList<>();
    private BaseAdapter adapter;
    private TextView tvPath;
    private Button btPaste;
    private File clipboardFile;
    private boolean clipboardCut;
    private final SimpleDateFormat dateFormat =
            new SimpleDateFormat("dd/MM/yyyy HH:mm", new Locale("pt", "BR"));

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container,
                             @Nullable Bundle savedInstanceState) {
        Context context = requireContext();
        currentDir = Environment.getExternalStorageDirectory();

        LinearLayout rootView = new LinearLayout(context);
        rootView.setOrientation(LinearLayout.VERTICAL);

        LinearLayout bar = new LinearLayout(context);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        Button btBack = new Button(context);
        btBack.setText("Voltar");
        btBack.setOnClickListener(v -> goParent());
        bar.addView(btBack);
        tvPath = new TextView(context);
        tvPath.setLayoutParams(new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        tvPath.setPadding(12, 12, 12, 12);
        bar.addView(tvPath);
        btPaste = new Button(context);
        btPaste.setText("Colar");
        btPaste.setEnabled(false);
        btPaste.setOnClickListener(v -> pasteHere());
        bar.addView(btPaste);
        Button btNewFolder = new Button(context);
        btNewFolder.setText("Nova pasta");
        btNewFolder.setOnClickListener(v -> newFolder());
        bar.addView(btNewFolder);
        rootView.addView(bar);

        ListView listView = new ListView(context);
        adapter = new BaseAdapter() {
            @Override public int getCount() { return entries.size(); }
            @Override public Object getItem(int position) { return entries.get(position); }
            @Override public long getItemId(int position) { return position; }
            @Override
            public View getView(int position, View convertView, ViewGroup parent) {
                LinearLayout row = convertView instanceof LinearLayout
                        ? (LinearLayout) convertView : new LinearLayout(context);
                row.setOrientation(LinearLayout.VERTICAL);
                row.setPadding(24, 14, 24, 14);
                TextView name;
                TextView detail;
                if (row.getChildCount() == 2) {
                    name = (TextView) row.getChildAt(0);
                    detail = (TextView) row.getChildAt(1);
                } else {
                    row.removeAllViews();
                    name = new TextView(context);
                    name.setTextSize(16);
                    detail = new TextView(context);
                    detail.setTextSize(13);
                    row.addView(name);
                    row.addView(detail);
                }
                File file = entries.get(position);
                name.setText((file.isDirectory() ? "[Pasta] " : "") + file.getName());
                detail.setText((file.isDirectory() ? "Pasta" : formatSize(file.length()))
                        + "  ·  " + dateFormat.format(new Date(file.lastModified())));
                return row;
            }
        };
        listView.setAdapter(adapter);
        listView.setOnItemClickListener((parent, view, position, id) -> {
            File file = entries.get(position);
            if (file.isDirectory()) {
                currentDir = file;
                refresh();
            } else {
                showFileInfo(file);
            }
        });
        listView.setOnItemLongClickListener((parent, view, position, id) -> {
            showActions(entries.get(position));
            return true;
        });
        rootView.addView(listView);

        refresh();
        return rootView;
    }

    private void refresh() {
        entries.clear();
        File[] files = currentDir.listFiles();
        if (files == null) {
            toast("Sem acesso a esta pasta.");
        } else {
            Arrays.sort(files, (a, b) -> {
                if (a.isDirectory() != b.isDirectory()) return a.isDirectory() ? -1 : 1;
                return a.getName().compareToIgnoreCase(b.getName());
            });
            entries.addAll(Arrays.asList(files));
        }
        tvPath.setText(currentDir.getAbsolutePath());
        btPaste.setEnabled(clipboardFile != null);
        adapter.notifyDataSetChanged();
    }

    private void goParent() {
        File parent = currentDir.getParentFile();
        if (parent != null) {
            currentDir = parent;
            refresh();
        } else {
            toast("Já está na pasta raiz.");
        }
    }

    private void showFileInfo(File file) {
        String message = "Caminho: " + file.getAbsolutePath()
                + System.lineSeparator() + "Tamanho: " + formatSize(file.length())
                + System.lineSeparator() + "Modificado: "
                + dateFormat.format(new Date(file.lastModified()));
        new AlertDialog.Builder(requireContext())
                .setTitle(file.getName())
                .setMessage(message)
                .setPositiveButton("Copiar caminho", (dialog, which) -> {
                    ClipboardManager clipboard = (ClipboardManager)
                            requireContext().getSystemService(Context.CLIPBOARD_SERVICE);
                    clipboard.setPrimaryClip(ClipData.newPlainText("caminho",
                            file.getAbsolutePath()));
                    toast("Caminho copiado.");
                })
                .setNegativeButton("Fechar", null)
                .show();
    }

    private void showActions(File file) {
        List<String> options = new ArrayList<>(Arrays.asList(
                "Copiar", "Mover (recortar)", "Renomear", "Apagar"));
        if (clipboardFile != null) options.add("Colar aqui");
        new AlertDialog.Builder(requireContext())
                .setTitle(file.getName())
                .setItems(options.toArray(new String[0]), (dialog, which) -> {
                    switch (options.get(which)) {
                        case "Copiar":
                            clipboardFile = file;
                            clipboardCut = false;
                            refresh();
                            toast("Copiado. Toque em Colar na pasta de destino.");
                            break;
                        case "Mover (recortar)":
                            clipboardFile = file;
                            clipboardCut = true;
                            refresh();
                            toast("Recortado. Toque em Colar na pasta de destino.");
                            break;
                        case "Renomear":
                            rename(file);
                            break;
                        case "Apagar":
                            confirmDelete(file);
                            break;
                        case "Colar aqui":
                            pasteHere();
                            break;
                    }
                })
                .show();
    }

    private void pasteHere() {
        if (clipboardFile == null) return;
        File source = clipboardFile;
        boolean cut = clipboardCut;
        File dest = new File(currentDir, source.getName());
        if (dest.exists()) {
            toast("Já existe um item com esse nome aqui. Nada foi sobrescrito.");
            return;
        }
        runOperation(() -> {
            if (cut && source.renameTo(dest)) return;
            copyRecursive(source, dest);
            if (cut) deleteRecursive(source);
        }, cut ? "Movido." : "Copiado.", () -> {
            if (cut) clipboardFile = null;
        });
    }

    private void rename(File file) {
        EditText input = new EditText(requireContext());
        input.setText(file.getName());
        input.setSelection(input.getText().length());
        new AlertDialog.Builder(requireContext())
                .setTitle("Renomear")
                .setView(input)
                .setPositiveButton("Renomear", (dialog, which) -> {
                    String name = input.getText().toString().trim();
                    if (name.isEmpty() || name.contains("/")) {
                        toast("Nome inválido.");
                        return;
                    }
                    File dest = new File(file.getParentFile(), name);
                    if (dest.exists()) {
                        toast("Já existe um item com esse nome. Nada foi sobrescrito.");
                    } else if (file.renameTo(dest)) {
                        toast("Renomeado.");
                        refresh();
                    } else {
                        toast("Não consegui renomear.");
                    }
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void confirmDelete(File file) {
        new AlertDialog.Builder(requireContext())
                .setTitle("Apagar?")
                .setMessage("Apagar " + file.getName() + " de vez? Não tem lixeira.")
                .setPositiveButton("Apagar", (dialog, which) ->
                        runOperation(() -> deleteRecursive(file), "Apagado.", null))
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void newFolder() {
        EditText input = new EditText(requireContext());
        input.setHint("Nome da pasta");
        new AlertDialog.Builder(requireContext())
                .setTitle("Nova pasta")
                .setView(input)
                .setPositiveButton("Criar", (dialog, which) -> {
                    String name = input.getText().toString().trim();
                    if (name.isEmpty() || name.contains("/")) {
                        toast("Nome inválido.");
                        return;
                    }
                    File folder = new File(currentDir, name);
                    if (folder.exists()) {
                        toast("Já existe um item com esse nome.");
                    } else if (folder.mkdir()) {
                        toast("Pasta criada.");
                        refresh();
                    } else {
                        toast("Não consegui criar a pasta.");
                    }
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private interface Operation { void run() throws IOException; }

    private void runOperation(Operation operation, String successMessage, Runnable after) {
        new Thread(() -> {
            String error = null;
            try {
                operation.run();
            } catch (Exception e) {
                error = e.getMessage();
            }
            final String result = error == null ? successMessage
                    : "Erro: " + (error.isEmpty() ? "falha na operação" : error);
            if (getActivity() != null) {
                getActivity().runOnUiThread(() -> {
                    if (after != null && result.equals(successMessage)) after.run();
                    toast(result);
                    refresh();
                });
            }
        }).start();
    }

    private void copyRecursive(File source, File dest) throws IOException {
        if (source.isDirectory()) {
            if (!dest.mkdir()) throw new IOException("não consegui criar " + dest.getName());
            File[] children = source.listFiles();
            if (children == null) throw new IOException("sem acesso a " + source.getName());
            for (File child : children) copyRecursive(child, new File(dest, child.getName()));
        } else {
            try (InputStream in = new FileInputStream(source);
                 OutputStream out = new FileOutputStream(dest)) {
                byte[] buffer = new byte[65536];
                int read;
                while ((read = in.read(buffer)) != -1) out.write(buffer, 0, read);
            }
        }
    }

    private void deleteRecursive(File file) throws IOException {
        if (file.isDirectory()) {
            File[] children = file.listFiles();
            if (children != null) {
                for (File child : children) deleteRecursive(child);
            }
        }
        if (!file.delete()) throw new IOException("não consegui apagar " + file.getName());
    }

    private String formatSize(long bytes) {
        if (bytes < 1024) return bytes + " B";
        double kb = bytes / 1024.0;
        if (kb < 1024) return String.format(Locale.US, "%.1f KB", kb);
        double mb = kb / 1024.0;
        if (mb < 1024) return String.format(Locale.US, "%.1f MB", mb);
        return String.format(Locale.US, "%.2f GB", mb / 1024.0);
    }

    private void toast(String message) {
        if (getContext() != null) {
            Toast.makeText(getContext(), message, Toast.LENGTH_SHORT).show();
        }
    }
}
""")

# 8. HUD: count frames from any application window, keep it visible,
# and add CPU % + battery temperature to the RAM line
xs = java / "XServerDisplayActivity.java"
edit(xs, "                if (frameRatingWindowId == window.id) frameRating.update();",
     "                if (frameRating != null && window.isApplicationWindow()) frameRating.update();",
     replace=True)
edit(xs, """            runOnUiThread(() -> frameRating.setVisibility(View.GONE));
            runOnUiThread(() -> frameRating.reset());""",
     "            runOnUiThread(() -> frameRating.reset());", replace=True)

fr = java / "widget/FrameRating.java"
edit(fr, "import android.app.ActivityManager;",
     "import android.content.BatteryManager;\nimport android.content.Intent;\n"
     "import android.content.IntentFilter;", after=True)
edit(fr, "import java.util.HashMap;",
     "import java.io.BufferedReader;\nimport java.io.FileReader;", after=True)
edit(fr, "    private HashMap graphicsDriverConfig;",
     "    private long lastCpuTotal = -1;\n    private long lastCpuIdle = -1;", after=True)
edit(fr, """    @Override
    public void run() {""",
     """    private String getCpuUsage() {
        try (BufferedReader reader = new BufferedReader(new FileReader("/proc/stat"))) {
            String line = reader.readLine();
            if (line == null || !line.startsWith("cpu ")) return "";
            String[] parts = line.trim().split("\\\\s+");
            long total = 0;
            for (int i = 1; i < parts.length; i++) total += Long.parseLong(parts[i]);
            long idle = Long.parseLong(parts[4]) + Long.parseLong(parts[5]);
            String result = "";
            if (lastCpuTotal >= 0 && total > lastCpuTotal) {
                long totalDelta = total - lastCpuTotal;
                long idleDelta = idle - lastCpuIdle;
                int percent = (int) Math.round(100.0 * (totalDelta - idleDelta) / totalDelta);
                result = " · CPU " + Math.max(0, Math.min(100, percent)) + "%";
            }
            lastCpuTotal = total;
            lastCpuIdle = idle;
            return result;
        } catch (Exception e) {
            return "";
        }
    }

    private String getBatteryTemperature() {
        try {
            Intent battery = context.registerReceiver(null,
                    new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (battery == null) return "";
            int tenths = battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1);
            if (tenths < 0) return "";
            return String.format(Locale.US, " · %.1f°C", tenths / 10.0);
        } catch (Exception e) {
            return "";
        }
    }

""")
edit(fr, '        tvRAM.setText(getAvailableRAM() + " GB Used / " + totalRAM + " Total");',
     '        tvRAM.setText(getAvailableRAM() + " GB Used / " + totalRAM + " Total"'
     ' + getCpuUsage() + getBatteryTemperature());', replace=True)

# 9. two HUD modes: "atual" (modern compact bar) and "cmod" (classic
# coffincolors 13.1.1 stacked lines, RAM in his format, no CPU/temp)
layout = root / "res/layout/container_detail_fragment.xml"
edit(layout, """            <CheckBox
                android:id="@+id/CBShowFPS"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/show_fps"
                android:layout_marginTop="8dp" />
""",
     """
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="Modo do HUD"
                android:layout_marginTop="8dp" />

            <Spinner
                style="@style/ComboBox"
                android:id="@+id/SHudMode"
                android:layout_width="match_parent"
                android:layout_height="48dp" />
""", after=True)

# rename only the displayed text; id CBShowFPS and logic stay untouched
edit(layout, '                android:text="@string/show_fps"',
     '                android:text="Mostrar HUD"', replace=True)

frag = java / "ContainerDetailFragment.java"
edit(frag, "        View pagefileBox = view.findViewById(R.id.LLMemPagefile);\n",
     """        android.widget.Spinner sHudMode = view.findViewById(R.id.SHudMode);
        sHudMode.setAdapter(new android.widget.ArrayAdapter<>(view.getContext(),
                android.R.layout.simple_spinner_dropdown_item,
                new String[]{"Atual", "CMOD 13.1.1"}));
        sHudMode.setSelection(isEditMode()
                && "cmod".equals(container.getExtra("hudMode", "atual")) ? 1 : 0);
""")
edit(frag, '        target.putExtra("memPagefileMb", pagefileMb.getSelectedItem().toString());\n',
     '        android.widget.Spinner hudMode = view.findViewById(R.id.SHudMode);\n'
     '        target.putExtra("hudMode", hudMode.getSelectedItemPosition() == 1 ? "cmod" : "atual");\n',
     after=True)

xs = java / "XServerDisplayActivity.java"
edit(xs, "            frameRating = new FrameRating(this, graphicsDriverConfig);",
     '            frameRating = new FrameRating(this, graphicsDriverConfig,'
     ' container.getExtra("hudMode", "atual"));', replace=True)

fr = java / "widget/FrameRating.java"
edit(fr, "import android.widget.TextView;",
     "import android.graphics.Color;\nimport android.graphics.drawable.GradientDrawable;\n"
     "import android.view.Gravity;\nimport android.widget.LinearLayout;", after=True)
edit(fr, "    private HashMap graphicsDriverConfig;",
     "    private final boolean hudCmod;", after=True)
edit(fr, """    public FrameRating(Context context, HashMap graphicsDriverConfig) {
        this(context, graphicsDriverConfig ,null);
    }

    public FrameRating(Context context, HashMap graphicsDriverConfig, AttributeSet attrs) {
        this(context, graphicsDriverConfig, attrs, 0);
    }

    public FrameRating(Context context, HashMap graphicsDriverConfig, AttributeSet attrs, int defStyleAttr) {
        super(context, attrs, defStyleAttr);
        this.context = context;
        View view = LayoutInflater.from(context).inflate(R.layout.frame_rating, this, false);
        tvFPS = view.findViewById(R.id.TVFPS);
        tvRenderer = view.findViewById(R.id.TVRenderer);
        tvRenderer.setText("OpenGL");
        tvGPU = view.findViewById(R.id.TVGPU);
        tvGPU.setText(GPUInformation.getRenderer(graphicsDriverConfig.get("version").toString(), context));
        tvRAM = view.findViewById(R.id.TVRAM);
        totalRAM = getTotalRAM();
        this.graphicsDriverConfig = graphicsDriverConfig;
        addView(view);
    }""",
     """    public FrameRating(Context context, HashMap graphicsDriverConfig) {
        this(context, graphicsDriverConfig, "atual");
    }

    public FrameRating(Context context, HashMap graphicsDriverConfig, String hudMode) {
        this(context, graphicsDriverConfig, hudMode, null, 0);
    }

    public FrameRating(Context context, HashMap graphicsDriverConfig, String hudMode,
                       AttributeSet attrs, int defStyleAttr) {
        super(context, attrs, defStyleAttr);
        this.context = context;
        this.hudCmod = "cmod".equals(hudMode);
        this.graphicsDriverConfig = graphicsDriverConfig;
        totalRAM = getTotalRAM();
        if (hudCmod) {
            View view = LayoutInflater.from(context).inflate(R.layout.frame_rating, this, false);
            tvFPS = view.findViewById(R.id.TVFPS);
            tvRenderer = view.findViewById(R.id.TVRenderer);
            tvRenderer.setText("OpenGL");
            tvGPU = view.findViewById(R.id.TVGPU);
            tvGPU.setText(GPUInformation.getRenderer(
                    graphicsDriverConfig.get("version").toString(), context));
            tvRAM = view.findViewById(R.id.TVRAM);
            addView(view);
        } else {
            float density = getResources().getDisplayMetrics().density;
            LinearLayout bar = new LinearLayout(context);
            bar.setOrientation(LinearLayout.VERTICAL);
            GradientDrawable background = new GradientDrawable();
            background.setColor(0xB3000000);
            background.setCornerRadius(8 * density);
            bar.setBackground(background);
            int pad = (int) (8 * density);
            bar.setPadding(pad, pad / 2, pad, pad / 2);
            FrameLayout.LayoutParams params = new FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.WRAP_CONTENT,
                    FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.START);
            params.setMargins((int) (10 * density), (int) (10 * density), 0, 0);
            bar.setLayoutParams(params);
            tvFPS = new TextView(context);
            tvFPS.setTextColor(Color.WHITE);
            tvFPS.setTextSize(20);
            tvFPS.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            tvFPS.setText("0 FPS");
            bar.addView(tvFPS);
            tvRenderer = new TextView(context);
            tvRenderer.setTextColor(0xFFB0BEC5);
            tvRenderer.setTextSize(11);
            tvRenderer.setText("OpenGL");
            bar.addView(tvRenderer);
            tvGPU = new TextView(context);
            tvGPU.setTextColor(0xFFB0BEC5);
            tvGPU.setTextSize(11);
            tvGPU.setText(GPUInformation.getRenderer(
                    graphicsDriverConfig.get("version").toString(), context));
            bar.addView(tvGPU);
            tvRAM = new TextView(context);
            tvRAM.setTextColor(Color.WHITE);
            tvRAM.setTextSize(12);
            bar.addView(tvRAM);
            addView(bar);
        }
    }""", replace=True)
edit(fr, """        tvFPS.setText(String.format(Locale.ENGLISH, "%.1f", lastFPS));
        tvRAM.setText(getAvailableRAM() + " GB Used / " + totalRAM + " Total" + getCpuUsage() + getBatteryTemperature());""",
     """        if (hudCmod) {
            tvFPS.setText(String.format(Locale.ENGLISH, "%.1f", lastFPS));
            tvRAM.setText(getAvailableRAM() + " GB Used / " + totalRAM + " Total");
        } else {
            tvFPS.setText(String.format(Locale.ENGLISH, "%.1f FPS", lastFPS));
            tvRAM.setText("RAM " + getAvailableRAM() + " / " + totalRAM
                    + getCpuUsage() + getBatteryTemperature());
        }""", replace=True)
