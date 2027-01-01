#!/usr/bin/env python3
"""Dois niveis de saida: memoria em camadas, como uma RAM so.

Roda DEPOIS do nextrix-troca.py: aceita como origem so a variante com
troca exata (89.248 B, sha256 212c53f0...) e gera a variante em camadas
(93.423 B, sha256 6f398020...), que embarca no APK e que o job
native-tests compila.

Desenho: camada 1 RAM real pro em uso (quente protegido pela troca);
camada 2 zRAM comprimido pro morno (fatia anonima morna so sai via
compressao PAGEOUT, fatia do pagefile morna nao e liberada pro arquivo);
camada 3 pagefile em arquivo so pro bem frio (sem reuso observado por
240 s, usando a tabela da troca com campo seen = primeiro avistamento
ou ultima volta residente). Fallback: swap do sistema cheio
(swapfree <= 32 MB) com pressao (avail < target/2), ou a passada de
seguranca da liberacao, deixa o morno ir pro arquivo pra nao piorar o
minimo de memoria livre nem fechar o jogo. WINLATOR_MEM_CAMADAS=0
desliga e volta ao comportamento da troca exato (A/B no mesmo APK);
padrao ligado. Nao muda FREE_MB, velocidades, cartao, tema, menu, HUD.

medir.log ganha camadas_morno_mb (morno retido do arquivo ou
comprimido), camadas_frio_mb (frio liberado pro arquivo) e
camadas_fallback_mb (morno que foi pro arquivo pelo fallback),
acumulados por processo. Criterio pra ficar: majflt cair vs sessao da
troca, free_min nao piorar de 589 MB, sem fechamento novo, thread_cpu
nao subir. Voltar atras: tirar o passo do workflow ou variavel 0.
Idempotente; hash inesperado = erro claro sem escrever.
"""
import hashlib, pathlib, sys

TARGET = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
SRC_SHA = "212c53f01345021fdecf19070075666f2cf5bacaa468ff19de6e4364a0cf87f9"
OUT_SHA = "6f398020ca132a387711f69c78b6f8695664bc1656e068121a9ac52f1b799ac6"

HELPER = '/* nextrix-camadas: memoria em camadas, como uma RAM so.\n   Camada 1 RAM real pro em uso (quente protegido pela troca).\n   Camada 2 zRAM comprimido pro morno: fatia anonima morna so sai via\n   compressao PAGEOUT, e fatia do pagefile morna nao e liberada pro\n   arquivo -- fica residente ou comprimida, volta rapido.\n   Camada 3 pagefile em arquivo so pro bem frio: sem reuso observado\n   por 240 s (seen = primeiro avistamento ou ultima volta residente).\n   Fallback: swap do sistema cheio (swapfree <= 32 MB) com pressao\n   (avail < target/2), ou a passada de seguranca da liberacao, deixa o\n   morno ir pro arquivo pra nao piorar o minimo de memoria livre nem\n   fechar o jogo. WINLATOR_MEM_CAMADAS=0 desliga (A/B no mesmo APK);\n   padrao ligado. Nao muda FREE_MB, velocidades nem o cartao.\n   Contadores acumulados por processo no medir.log: camadas_morno_mb\n   (morno retido do arquivo ou comprimido), camadas_frio_mb (frio\n   liberado pro arquivo), camadas_fallback_mb (morno que foi pro\n   arquivo pelo fallback). So a thread de liberacao usa: sem lock. */\n#define WM_CAM_COLD_TICKS 960u   /* 240 s a 250 ms/tick sem reuso = bem frio */\nstatic int wm_cam_on_cache = -1;\nstatic unsigned long long wm_cam_morno_mb, wm_cam_frio_mb, wm_cam_fallback_mb;\nstatic int wm_cam_on(void) {\n    if (wm_cam_on_cache < 0) {\n        const char *e = getenv("WINLATOR_MEM_CAMADAS");\n        wm_cam_on_cache = !(e && e[0] == \'0\');\n    }\n    return wm_cam_on_cache;\n}\nstatic long wm_cam_swapfree_mb(void) {\n    char b[2048];\n    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/meminfo", O_RDONLY | O_CLOEXEC);\n    if (f < 0) return -1;\n    long n = syscall(SYS_read, f, b, sizeof b - 1);\n    syscall(SYS_close, f);\n    if (n <= 0) return -1;\n    b[n] = 0;\n    char *q = strstr(b, "SwapFree:");\n    return q ? atol(q + 9) / 1024 : -1;\n}\n/* 0 = quente/morno, reter do arquivo; 1 = bem frio, arquivo;\n   2 = morno liberado pro arquivo pelo fallback de pressao. */\nstatic int wm_cam_class(uintptr_t a, size_t len, size_t res,\n                        long swapfree, long avail, long target) {\n    struct { uintptr_t key; uint32_t first, out, hot_until, seen; } *e =\n        wm_tr_entry(a);\n    if (!e) return 1;   /* sem opiniao: comportamento antigo */\n    if (!e->seen) e->seen = e->first;\n    if (e->out && res >= len / 4) {   /* voltou residente = reuso */\n        if (wm_tr_tick - e->out <= WM_TR_REUSE_TICKS)\n            e->hot_until = wm_tr_tick + WM_TR_HOT_TICKS;\n        e->seen = wm_tr_tick;\n        e->out = 0;\n        return 0;\n    }\n    if (wm_tr_tick < e->hot_until) return 0;\n    if (wm_tr_tick - e->seen < WM_CAM_COLD_TICKS) {\n        if (swapfree >= 0 && swapfree <= 32 && avail >= 0 &&\n            avail < target / 2)\n            return 2;\n        return 0;\n    }\n    return 1;\n}\nstatic int wm_cam_is_warm(uintptr_t a) {\n    if (!wm_cam_on()) return 0;\n    struct { uintptr_t key; uint32_t first, out, hot_until, seen; } *e =\n        wm_tr_entry(a);\n    if (!e) return 0;\n    if (!e->seen) e->seen = e->first;\n    return wm_tr_tick - e->seen < WM_CAM_COLD_TICKS;\n}\nstatic void wm_cam_mark_out(uintptr_t a) {\n    if (!wm_cam_on()) return;\n    struct { uintptr_t key; uint32_t first, out, hot_until, seen; } *e =\n        wm_tr_entry(a);\n    if (e) e->out = wm_tr_tick;\n}\n\n'
OLD_REL = '            size_t want = avail < target / 2 ? (128u << 20) : (48u << 20), done = 0;\n            for (int pass = 0; pass < 2 && done < want; pass++) {\n              if (pass && (!wm_troca_on() || done >= want / 4)) break;\n              for (int looked = 0; looked < 1024 && done < want; looked++) {\n                if (range >= n) range = 0;\n                uintptr_t lo = wm_pf_range[range].lo, hi = wm_pf_range[range].hi;\n                if (lo + off >= hi) { range++; off = 0; continue; }\n                size_t len = hi - lo - off < step ? hi - lo - off : step;\n                size_t res = wm_resident(lo + off, len);\n                if (res && (pass ? !wm_tr_just_out(lo + off) : !wm_tr_skip(lo + off, len, res))) {\n                    msync((void *)(lo + off), len, MS_SYNC);\n                    syscall(SYS_madvise, (void *)(lo + off), len, 21 /* MADV_PAGEOUT */);\n                    if (!pass) wm_tr_mark_out(lo + off);\n                    size_t now = wm_resident(lo + off, len);\n                    if (res > now) total += res - now;\n                    done += res;\n                }\n                off += len;\n              }\n            }\n        }\n'
NEW_REL = '            size_t want = avail < target / 2 ? (128u << 20) : (48u << 20), done = 0;\n            long cam_swapfree = wm_cam_on() ? wm_cam_swapfree_mb() : -1;\n            for (int pass = 0; pass < 2 && done < want; pass++) {\n              if (pass && (!wm_troca_on() || done >= want / 4)) break;\n              for (int looked = 0; looked < 1024 && done < want; looked++) {\n                if (range >= n) range = 0;\n                uintptr_t lo = wm_pf_range[range].lo, hi = wm_pf_range[range].hi;\n                if (lo + off >= hi) { range++; off = 0; continue; }\n                size_t len = hi - lo - off < step ? hi - lo - off : step;\n                size_t res = wm_resident(lo + off, len);\n                if (res && (pass ? !wm_tr_just_out(lo + off) : !wm_tr_skip(lo + off, len, res))) {\n                    int cam = wm_cam_on() ? wm_cam_class(lo + off, len, res, cam_swapfree, avail, target) : 1;\n                    if (!pass && cam == 0) {\n                        wm_cam_morno_mb += len >> 20;\n                    } else {\n                        msync((void *)(lo + off), len, MS_SYNC);\n                        syscall(SYS_madvise, (void *)(lo + off), len, 21 /* MADV_PAGEOUT */);\n                        if (!pass) { wm_tr_mark_out(lo + off); wm_cam_mark_out(lo + off); }\n                        if (wm_cam_on()) {\n                            if (cam == 1) wm_cam_frio_mb += len >> 20;\n                            else wm_cam_fallback_mb += len >> 20;\n                        }\n                        size_t now = wm_resident(lo + off, len);\n                        if (res > now) total += res - now;\n                        done += res;\n                    }\n                }\n                off += len;\n              }\n            }\n        }\n'
COMPRESS_ANCHOR = "                if (res >= len / 8) {\n                    syscall(SYS_madvise, (void *)a, len, 21);\n                    if (!pass) wm_tr_mark_out(a);"
COMPRESS_NEW = "                if (res >= len / 8) {\n                    if (!pass && wm_cam_is_warm(a)) wm_cam_morno_mb += len >> 20;\n                    syscall(SYS_madvise, (void *)a, len, 21);\n                    if (!pass) wm_tr_mark_out(a);"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    if not TARGET.is_file():
        sys.exit(f"erro: {TARGET} nao encontrado (rodar na raiz da arvore)")
    current = TARGET.read_bytes()
    current_sha = sha(current)
    if current_sha == OUT_SHA:
        print("nextrix-camadas: already applied (variante em camadas)")
        return
    if current_sha != SRC_SHA:
        sys.exit(f"erro: hash inesperado em {TARGET}: {current_sha} "
                 f"(esperado variante com troca {SRC_SHA}, rode lib, "
                 f"medir e troca antes); nada escrito")
    text = current.decode("utf-8")
    checks = [
        ("uint32_t first, out, hot_until;", 4),
        ("wm_tr_tab[s].first = wm_tr_tick;", 1),
        ("        e->hot_until = wm_tr_tick + WM_TR_HOT_TICKS;\n        e->out = 0;", 1),
        ("/* Only msync + PAGEOUT", 1),
        (COMPRESS_ANCHOR, 1),
        (OLD_REL, 1),
        ("char path[640], line[256];", 1),
        ('troca_avoid_mb=%llu troca_hot_mb=%llu\\n"', 1),
        ("        wm_tr_avoid_mb, wm_tr_hot_mb);", 1),
    ]
    for anchor, want in checks:
        if text.count(anchor) != want:
            sys.exit(f"erro: ancora nao encontrada {want}x: {anchor[:60]!r}; nada escrito")
    if "wm_cam_class" in text:
        sys.exit("erro: camadas ja presente mas hash nao e o da variante; nada escrito")
    out = text.replace("uint32_t first, out, hot_until;",
                       "uint32_t first, out, hot_until, seen;")
    out = out.replace("wm_tr_tab[s].first = wm_tr_tick;",
                      "wm_tr_tab[s].first = wm_tr_tick;\n            wm_tr_tab[s].seen = wm_tr_tick;")
    out = out.replace("        e->hot_until = wm_tr_tick + WM_TR_HOT_TICKS;\n        e->out = 0;",
                      "        e->hot_until = wm_tr_tick + WM_TR_HOT_TICKS;\n        e->seen = wm_tr_tick;\n        e->out = 0;")
    out = out.replace("/* Only msync + PAGEOUT", HELPER + "/* Only msync + PAGEOUT")
    out = out.replace(COMPRESS_ANCHOR, COMPRESS_NEW)
    out = out.replace(OLD_REL, NEW_REL)
    out = out.replace("char path[640], line[256];", "char path[640], line[384];")
    out = out.replace('troca_avoid_mb=%llu troca_hot_mb=%llu\\n"',
                      'troca_avoid_mb=%llu troca_hot_mb=%llu camadas_morno_mb=%llu camadas_frio_mb=%llu camadas_fallback_mb=%llu\\n"')
    out = out.replace("        wm_tr_avoid_mb, wm_tr_hot_mb);",
                      "        wm_tr_avoid_mb, wm_tr_hot_mb,\n        wm_cam_morno_mb, wm_cam_frio_mb, wm_cam_fallback_mb);")
    data = out.encode("utf-8")
    if sha(data) != OUT_SHA:
        sys.exit(f"erro: variante gerada com hash {sha(data)}, esperado {OUT_SHA}; nada escrito")
    TARGET.write_bytes(data)
    assert sha(TARGET.read_bytes()) == OUT_SHA
    print(f"nextrix-camadas: camadas aplicadas {len(current)} -> {len(data)} bytes")

if __name__ == "__main__":
    main()
