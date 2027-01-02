#!/usr/bin/env python3
"""Esquema Snapdragon/Turnip no Winlator: injeta os dois tetos juntos.

RADV_XCLIPSE_HEAP_MB e WRAPPER_VMEM_MAX_SIZE postos a mao nao ativaram /
nao fizeram diferenca (env pode se perder: atalho com snapshot ignora
container, formato do campo). Aqui o launcher injeta os dois ao lancar
com Modo 8 GB, no mesmo ponto das WINLATOR_MEM_*, e registra no
launcher.txt (snap_heap_mb=...) pra provar ativacao.

Um numero so nos tres lugares (item 1 do estudo profundo): heap do
Wrapper = heap do Quasar = teto imposto = 75% do MemTotal (5.418 MB
no S24 FE), sem o teto antigo de 5120 que quebrava a igualdade. Valor
divergente ja definido e sobrescrito pelo numero unico e registrado
no log. Interruptor:
WINLATOR_MEM_SNAP=0 desliga; WINLATOR_MEM_HEAP_MB=<n> forca o valor.
Roda depois do nextrix-liberar.py. Idempotente; ancora que nao bate =
erro claro, nada escrito. Voltar atras: tirar o passo do workflow.
"""
import pathlib
import sys

ROOT = pathlib.Path.cwd()
GPL = ROOT / "app/src/main/java/com/winlator/cmod/xenvironment/components/GuestProgramLauncherComponent.java"
MARKER = "nextrix-snap v3"

HELPER = '''    /* nextrix-snap v3: um numero so nos tres lugares - heap Wrapper =
       heap Quasar = teto imposto = 75% do MemTotal (5.418 MB no
       S24 FE), sem teto de 5120. Divergente e sobrescrito e logado.
       WINLATOR_MEM_SNAP=0 desliga; WINLATOR_MEM_HEAP_MB forca o numero. */
    private static void nextrixSnap(EnvVars execEnvVars,
                                    java.io.File stateDir, boolean memPagefile) {
        try {
            if (!memPagefile) return;
            if ("0".equals(execEnvVars.get("WINLATOR_MEM_SNAP"))) return;
            long heapMb = -1;
            String forced = execEnvVars.get("WINLATOR_MEM_HEAP_MB");
            if (forced != null && !forced.isEmpty()) {
                heapMb = Long.parseLong(forced);
            } else {
                try (java.io.BufferedReader r = new java.io.BufferedReader(
                        new java.io.FileReader("/proc/meminfo"))) {
                    String line = r.readLine();
                    if (line != null && line.startsWith("MemTotal:")) {
                        long totalKb = Long.parseLong(line.replaceAll("[^0-9]", ""));
                        heapMb = totalKb * 3 / 4 / 1024;
                    }
                } catch (Exception ignored) {}
            }
            if (heapMb <= 0) return;
            String oldWrapper = execEnvVars.get("WRAPPER_VMEM_MAX_SIZE");
            execEnvVars.put("WRAPPER_VMEM_MAX_SIZE", String.valueOf(heapMb));
            String oldRadv = execEnvVars.get("RADV_XCLIPSE_HEAP_MB");
            execEnvVars.put("RADV_XCLIPSE_HEAP_MB", String.valueOf(heapMb));
            stateDir.mkdirs();
            try (java.io.FileOutputStream out = new java.io.FileOutputStream(
                    new java.io.File(stateDir, "launcher.txt"), true)) {
                out.write(("snap_numero_unico_mb=" + heapMb + "\\n"
                        + "snap_heap_wrapper_mb=" + heapMb + "\\n"
                        + "snap_heap_quasar_mb=" + heapMb + "\\n"
                        + "snap_teto_imposto_mb=" + heapMb + "\\n"
                        + "snap_wrapper_anterior=" + oldWrapper + "\\n"
                        + "snap_radv_anterior=" + oldRadv + "\\n")
                        .getBytes(java.nio.charset.StandardCharsets.UTF_8));
            }
            android.util.Log.d("GuestLauncher", "nextrix-snap numero_unico_mb=" + heapMb);
        } catch (Exception ignored) {}
    }

'''
CALL_OLD = '            nextrixLiberarAntes(context, execEnvVars, pfDir, stateDir, memPagefile);\n'
CALL_NEW = CALL_OLD + '            nextrixSnap(execEnvVars, stateDir, memPagefile);\n'
HELPER_ANCHOR = "    private int execGuestProgram() {\n"


def main():
    if not GPL.is_file():
        print(f"ERRO: nao achei {GPL} (rodar na raiz da arvore)")
        return 1
    gpl = GPL.read_text(encoding="utf-8")
    if MARKER in gpl:
        print("nextrix-snap: already applied")
        return 0
    if "nextrix-snap" in gpl:
        # upgrade da v1: troca o helper antigo pelo v2, chamada ja existe
        start = gpl.index("    /* nextrix-snap")
        end = gpl.index(HELPER_ANCHOR)
        gpl = gpl[:start] + HELPER + gpl[end:]
        GPL.write_text(gpl, encoding="utf-8")
        print("nextrix-snap: atualizado pra v3 (um numero so, tipo EnvVars)")
        return 0
    checks = [
        (gpl, HELPER_ANCHOR, 1, "execGuestProgram"),
        (gpl, CALL_OLD, 1, "chamada do liberar (rodar depois do nextrix-liberar.py)"),
    ]
    for text, anchor, want, name in checks:
        found = text.count(anchor)
        if found != want:
            print(f"ERRO: ancora nao bateu ({name}): esperava {want}, "
                  f"achei {found}; nada escrito")
            return 1
    gpl = gpl.replace(HELPER_ANCHOR, HELPER + HELPER_ANCHOR, 1)
    gpl = gpl.replace(CALL_OLD, CALL_NEW, 1)
    GPL.write_text(gpl, encoding="utf-8")
    print("nextrix-snap: esquema snap injetado no launcher")
    return 0


if __name__ == "__main__":
    sys.exit(main())
