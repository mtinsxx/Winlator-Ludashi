#!/usr/bin/env python3
"""Liberar antes de lancar (aperfeicoado): prepara a RAM antes da carga.

Ideia roubada do OneOS (parar a One UI inteira, root) na versao sem root:
ao lancar jogo com o Modo 8 GB ligado, antes de subir o Wine, pedir ao
Android a liberacao do que esta parado e preparar o pagefile. Roda
DEPOIS do nextrix-memory.py no job de build (ancoras tambem batem na
arvore original, pro job native-tests).

Aperfeicoamentos alem do basico:
- Passadas curtas repetidas (ate 4, teto ~900 ms no lancamento): cada
  passada mede MemAvailable antes/depois; para quando o ganho da passada
  cai abaixo de 32 MB (estabilizou) ou quando ja ha folga (>= 2500 MB
  livres: nem comeca a matar, so mede e registra).
- Medicao por passada no launcher.txt (Winlator/memoria):
  liberar_antes_mb, liberar_passadaN_mb, liberar_depois_mb,
  liberar_ganho_mb, liberar_ms, pf_room_mb.
- Pagefile preparado: diretorio pronto, sonda de arquivo esparso
  (cria 16 MB esparso e apaga) pra carga nao pagar a descoberta do
  sistema de arquivos, espaco real medido (pf_room_mb = livre - 1 GB de
  reserva, mesma conta do motor) e limpeza de restos pf-* /
  winlator-pagefile.* com mais de 1 h no diretorio proprio.
- Caches proprios NAO sao apagados de proposito: cache de shader/thumb
  e disco, nao RAM; apagar forcaria recompilacao e pioraria o engasgo.
  O que sai da RAM do proprio processo e so GC.

O que libera de verdade, sem root e sem matar app em uso:
ActivityManager.killBackgroundProcesses (permissao normal
KILL_BACKGROUND_PROCESSES, acrescentada ao manifest) nos pacotes
visiveis nao-sistema, exceto o proprio Winlator. Limite honesto: so
mata processo em cache (app parado, sem dado em uso; o sistema pode
recriar depois), nao fecha app em uso, servico Samsung nem a One UI.
Sem QUERY_ALL_PACKAGES (permissao especial, nao usamos) a lista de
pacotes visiveis e parcial no Android 11+: o ganho pode ser pequeno e
o log mostra o numero real, sem promessa.

Interruptor: WINLATOR_MEM_LIBERAR=0 nas variaveis de ambiente do
container/atalho desliga (padrao ligado com o Modo 8 GB; Modo
desligado nem entra aqui). Nao mexe em motor C, cartao, tema, menu,
HUD, FREE_MB nem velocidades. Idempotente; ancora que nao bate = erro
claro, nada escrito. Voltar atras: tirar o passo do workflow.
"""
import pathlib
import sys

ROOT = pathlib.Path.cwd()
GPL = ROOT / "app/src/main/java/com/winlator/cmod/xenvironment/components/GuestProgramLauncherComponent.java"
MANIFEST = ROOT / "app/src/main/AndroidManifest.xml"
MARKER = "nextrix-liberar"

HELPER = '''    /* nextrix-liberar: liberar antes de lancar (sem root, sem matar app
       em uso). Passadas curtas ate estabilizar ou teto de ~900 ms;
       mede MemAvailable antes/depois de cada passada no launcher.txt.
       killBackgroundProcesses so mata processo em cache de pacote
       visivel nao-sistema; nao fecha app em uso nem servico Samsung.
       Cache de shader/thumb NAO e apagado: e disco, nao RAM, e apagar
       forcaria recompilacao. WINLATOR_MEM_LIBERAR=0 desliga. */
    private static long nextrixFreeMb() {
        try (java.io.BufferedReader r = new java.io.BufferedReader(
                new java.io.FileReader("/proc/meminfo"))) {
            String line;
            while ((line = r.readLine()) != null) {
                if (line.startsWith("MemAvailable:"))
                    return Long.parseLong(line.replaceAll("[^0-9]", "")) / 1024;
            }
        } catch (Exception ignored) {}
        return -1;
    }

    private static void nextrixLiberarAntes(Context context, EnvVars execEnvVars,
            File pfDir, File stateDir, boolean memPagefile) {
        if (!memPagefile) return;
        StringBuilder log = new StringBuilder();
        try {
            if ("0".equals(execEnvVars.get("WINLATOR_MEM_LIBERAR"))) {
                log.append("liberar=off\\n");
                nextrixLiberarLog(stateDir, log);
                return;
            }
            long t0 = System.currentTimeMillis();
            long antes = nextrixFreeMb();
            log.append("liberar_antes_mb=").append(antes).append("\\n");
            long atual = antes;
            if (antes >= 0 && antes < 2500) {
                android.app.ActivityManager am = (android.app.ActivityManager)
                        context.getSystemService(Context.ACTIVITY_SERVICE);
                java.util.List<android.content.pm.ApplicationInfo> apps = null;
                try {
                    apps = context.getPackageManager().getInstalledApplications(0);
                } catch (Exception ignored) {}
                String own = context.getPackageName();
                for (int pass = 1; pass <= 4; pass++) {
                    if (System.currentTimeMillis() - t0 > 900) break;
                    if (am != null && apps != null) {
                        for (android.content.pm.ApplicationInfo app : apps) {
                            if (own.equals(app.packageName)) continue;
                            if ((app.flags & (android.content.pm.ApplicationInfo.FLAG_SYSTEM
                                    | android.content.pm.ApplicationInfo.FLAG_UPDATED_SYSTEM_APP)) != 0)
                                continue;
                            try { am.killBackgroundProcesses(app.packageName); }
                            catch (Exception ignored) {}
                        }
                    }
                    System.gc();
                    try { Thread.sleep(150); } catch (InterruptedException ignored) {}
                    long depois = nextrixFreeMb();
                    log.append("liberar_passada").append(pass).append("_mb=")
                       .append(depois).append("\\n");
                    long ganho = (atual >= 0 && depois >= 0) ? depois - atual : 0;
                    atual = depois;
                    if (ganho < 32) break;
                }
            }
            long depois = nextrixFreeMb();
            log.append("liberar_depois_mb=").append(depois).append("\\n");
            if (antes >= 0 && depois >= 0)
                log.append("liberar_ganho_mb=").append(depois - antes).append("\\n");
            /* Pagefile preparado: diretorio, sonda esparsa, espaco real,
               restos velhos. O arquivo real e por processo e o motor o
               trunca ao abrir, entao nao da pra pre-criar o definitivo. */
            try {
                pfDir.mkdirs();
                long cutoff = System.currentTimeMillis() - 3600000L;
                File[] stale = pfDir.listFiles();
                if (stale != null) {
                    for (File f : stale) {
                        String n = f.getName();
                        if ((n.startsWith("pf-") || n.startsWith("winlator-pagefile."))
                                && f.lastModified() < cutoff)
                            f.delete();
                    }
                }
                File probe = new File(pfDir, ".liberar-probe");
                try (java.io.RandomAccessFile raf =
                        new java.io.RandomAccessFile(probe, "rw")) {
                    raf.setLength(16L << 20);
                }
                probe.delete();
                android.os.StatFs sf = new android.os.StatFs(pfDir.getAbsolutePath());
                long roomMb = sf.getAvailableBytes() / (1024 * 1024) - 1024;
                log.append("pf_room_mb=").append(Math.max(roomMb, 0)).append("\\n");
            } catch (Exception e) {
                log.append("pf_prep_erro=").append(e.getMessage()).append("\\n");
            }
            log.append("liberar_ms=").append(System.currentTimeMillis() - t0).append("\\n");
        } catch (Exception e) {
            log.append("liberar_erro=").append(e.getMessage()).append("\\n");
        }
        nextrixLiberarLog(stateDir, log);
    }

    private static void nextrixLiberarLog(File stateDir, StringBuilder log) {
        try {
            stateDir.mkdirs();
            try (java.io.FileOutputStream out = new java.io.FileOutputStream(
                    new File(stateDir, "launcher.txt"), true)) {
                out.write(log.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) {}
        Log.d("GuestLauncher", "nextrix-liberar: " + log.toString().replace("\\n", " "));
    }

'''

CALL_OLD = '            Log.d("GuestLauncher", "Memory Core v0.2.9: budget=" + memBudget + " pagefile=" + memPagefile);\n'
CALL_NEW = ('            nextrixLiberarAntes(context, execEnvVars, pfDir, stateDir, memPagefile);\n'
            + CALL_OLD)
HELPER_ANCHOR = "    private int execGuestProgram() {\n"
PERM_OLD = '    <uses-permission android:name="android.permission.INTERNET" />\n'
PERM_NEW = (PERM_OLD
            + '    <!-- nextrix-liberar: permissao normal, so mata processo em cache -->\n'
            + '    <uses-permission android:name="android.permission.KILL_BACKGROUND_PROCESSES" />\n')


def main():
    for path in (GPL, MANIFEST):
        if not path.is_file():
            print(f"ERRO: nao achei {path} (rodar na raiz da arvore)")
            return 1
    gpl = GPL.read_text(encoding="utf-8")
    manifest = MANIFEST.read_text(encoding="utf-8")

    if MARKER in gpl and "KILL_BACKGROUND_PROCESSES" in manifest:
        print("nextrix-liberar: already applied")
        return 0
    if MARKER in gpl or "KILL_BACKGROUND_PROCESSES" in manifest:
        print("ERRO: liberar aplicado pela metade; nada escrito")
        return 1

    checks = [
        (gpl, HELPER_ANCHOR, 1, "execGuestProgram"),
        (gpl, CALL_OLD, 1, "log Memory Core no launcher"),
        (gpl, 'File pfDir = new File(imageFs.getRootDir(), "usr/var/cache/winlator-mem");', 1, "pfDir"),
        (manifest, PERM_OLD, 1, "permissao INTERNET no manifest"),
    ]
    for text, anchor, want, name in checks:
        found = text.count(anchor)
        if found != want:
            print(f"ERRO: ancora nao bateu ({name}): esperava {want}, "
                  f"achei {found}; nada escrito")
            return 1

    gpl = gpl.replace(HELPER_ANCHOR, HELPER + HELPER_ANCHOR, 1)
    gpl = gpl.replace(CALL_OLD, CALL_NEW, 1)
    manifest = manifest.replace(PERM_OLD, PERM_NEW, 1)

    GPL.write_text(gpl, encoding="utf-8")
    MANIFEST.write_text(manifest, encoding="utf-8")
    print("nextrix-liberar: liberar antes de lancar aplicado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
