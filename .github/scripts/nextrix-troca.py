#!/usr/bin/env python3
"""Troca inteligente: so sai da RAM o que esta parado de verdade.

Roda DEPOIS do nextrix-medir.py: aceita como origem so a variante medida
exata (83.832 B, sha256 04c7b0e8...) e gera a variante com troca
(89.248 B, sha256 212c53f01345021fdecf19070075666f2cf5bacaa468ff19de6e4364a0cf87f9...), que e a que embarca no APK e a
que o job native-tests compila.

Antes: compressao e liberacao pediam PAGEOUT em ordem de endereco, sem
checar uso -- fatia quente saia e voltava, gerando engasgo (majflt).
Agora: tabela por fatia de 4 MB na thread de liberacao. Fatia mandada
pra fora que voltou a ficar residente em ate 120 s (reuso observado via
mincore) ganha 60 s de protecao; fatia vista pela primeira vez ganha
15 s de carencia; fatia nao residente nao consome orcamento. Se nada
elegivel for achado, o comportamento antigo entra como fallback, pra
liberacao nunca parar. Nao muda FREE_MB, velocidades 32/64/128 nem
pagefile. WINLATOR_MEM_TROCA=0 desliga e volta ao comportamento
anterior exato (A/B no mesmo APK); padrao ligado.

Limite honesto: sem root nao ha leitura confiavel de pagina acessada
(pagemap/kpageflags restritos, mincore so diz residente). Isto e
heuristica por reuso observado, nao leitura real de uso: a primeira
saida de uma fatia quente ainda acontece; o que para e o vai-e-volta
repetido. medir.log ganha troca_avoid_mb (pedidos evitados) e
troca_hot_mb (fatias marcadas quentes), acumulados por processo.
Idempotente; hash inesperado = erro claro sem escrever.
"""
import hashlib, pathlib, sys

TARGET = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
SRC_SHA = "04c7b0e86122e0ea3e812125eef594e05b717c12c121ff9f6725e10fadc2e783"
OUT_SHA = "212c53f01345021fdecf19070075666f2cf5bacaa468ff19de6e4364a0cf87f9"
HELPER = '/* nextrix-troca: so sai da RAM o que esta parado de verdade.\n   Sem root nao ha leitura confiavel de "pagina acessada" (pagemap/\n   kpageflags sao restritos; mincore so diz residente). O sinal real\n   disponivel e o REUSO OBSERVADO: fatia de 4 MB que foi mandada pra\n   fora e voltou a ficar residente em ate 120 s estava quente -- ela\n   ganha 60 s de protecao. Fatia vista pela primeira vez ganha 15 s de\n   carencia. Se nada elegivel for achado, o comportamento antigo entra\n   como fallback, pra liberacao nunca parar. WINLATOR_MEM_TROCA=0\n   desliga e volta ao comportamento anterior exato (A/B no mesmo APK).\n   So a thread de liberacao usa a tabela: sem lock. */\n#define WM_TR_SLICE (4u << 20)\n#define WM_TR_SLOTS 16384\n#define WM_TR_GRACE_TICKS 60u    /* 15 s a 250 ms/tick */\n#define WM_TR_HOT_TICKS 240u     /* 60 s de protecao */\n#define WM_TR_REUSE_TICKS 480u   /* voltou em ate 120 s = estava quente */\nstatic struct { uintptr_t key; uint32_t first, out, hot_until; }\n    wm_tr_tab[WM_TR_SLOTS];\nstatic uint32_t wm_tr_tick;\nstatic int wm_tr_on = -1;\nstatic unsigned long long wm_tr_avoid_mb, wm_tr_hot_mb;\nstatic int wm_troca_on(void) {\n    if (wm_tr_on < 0) {\n        const char *e = getenv("WINLATOR_MEM_TROCA");\n        wm_tr_on = !(e && e[0] == \'0\');\n    }\n    return wm_tr_on;\n}\nstatic void *wm_tr_entry(uintptr_t a) {\n    uintptr_t key = a & ~(uintptr_t)(WM_TR_SLICE - 1);\n    size_t h = (size_t)((key >> 22) * 2654435761u) & (WM_TR_SLOTS - 1);\n    for (int i = 0; i < 16; i++) {\n        size_t s = (h + (size_t)i) & (WM_TR_SLOTS - 1);\n        if (wm_tr_tab[s].key == key) return &wm_tr_tab[s];\n        if (!wm_tr_tab[s].key) {\n            wm_tr_tab[s].key = key;\n            wm_tr_tab[s].first = wm_tr_tick;\n            return &wm_tr_tab[s];\n        }\n    }\n    return NULL;   /* tabela cheia na vizinhanca: sem opiniao, nao pula */\n}\nstatic int wm_tr_skip(uintptr_t a, size_t len, size_t res) {\n    if (!wm_troca_on()) return 0;\n    struct { uintptr_t key; uint32_t first, out, hot_until; } *e =\n        wm_tr_entry(a);\n    if (!e) return 0;\n    if (e->out && wm_tr_tick - e->out <= WM_TR_REUSE_TICKS &&\n        res >= len / 4) {          /* voltou: estava quente */\n        e->hot_until = wm_tr_tick + WM_TR_HOT_TICKS;\n        e->out = 0;\n        wm_tr_hot_mb += len >> 20;\n        wm_tr_avoid_mb += len >> 20;\n        return 1;\n    }\n    if (wm_tr_tick < e->hot_until ||\n        wm_tr_tick - e->first < WM_TR_GRACE_TICKS) {\n        wm_tr_avoid_mb += len >> 20;\n        return 1;\n    }\n    return 0;\n}\nstatic int wm_tr_just_out(uintptr_t a) {\n    struct { uintptr_t key; uint32_t first, out, hot_until; } *e =\n        wm_tr_entry(a);\n    return e && e->out == wm_tr_tick && wm_tr_tick != 0;\n}\nstatic void wm_tr_mark_out(uintptr_t a) {\n    if (!wm_troca_on()) return;\n    struct { uintptr_t key; uint32_t first, out, hot_until; } *e =\n        wm_tr_entry(a);\n    if (e) e->out = wm_tr_tick;\n}\n\n'
SMART = '/* Compressao com troca inteligente: fatias de 4 MB, so residente,\n   pulando quente/carencia; fallback antigo se nada elegivel. */\nstatic size_t wm_compress_step(uintptr_t *cursor, size_t budget) {\n    if (!wm_troca_on()) return wm_compress_step_old(cursor, budget);\n    size_t done = 0;\n    uintptr_t start = *cursor, next = 0;\n    for (int pass = 0; pass < 2 && done < budget; pass++) {\n        if (pass && done >= budget / 4) break;\n        FILE *f = fopen("/proc/self/maps", "r");\n        if (!f) break;\n        char line[512];\n        size_t scanned = 0;\n        uintptr_t cur = pass ? start : *cursor;\n        while (done < budget && scanned < (512u << 20) &&\n               fgets(line, sizeof line, f)) {\n            unsigned long lo, hi, ino;\n            char perm[8], name[256] = "";\n            if (sscanf(line, "%lx-%lx %7s %*s %*s %lu %255s",\n                       &lo, &hi, perm, &ino, name) < 4)\n                continue;\n            if (hi <= cur || strcmp(perm, "rw-p") || ino ||\n                hi - lo < (1ul << 20))\n                continue;\n            if (name[0] && strncmp(name, "[anon", 5)) continue;\n            uintptr_t a = lo > cur ? lo : cur;\n            while (a < hi && done < budget && scanned < (512u << 20)) {\n                size_t len = hi - a < WM_TR_SLICE ? hi - a : WM_TR_SLICE;\n                if (len > budget - done) len = budget - done;\n                scanned += len;\n                size_t res = wm_resident(a, len);\n                if (!pass && res >= len / 8 && wm_tr_skip(a, len, res)) {\n                    a += len;\n                    next = a;\n                    continue;\n                }\n                if (res >= len / 8) {\n                    syscall(SYS_madvise, (void *)a, len, 21);\n                    if (!pass) wm_tr_mark_out(a);\n                    done += len;\n                }\n                a += len;\n                next = a;\n            }\n        }\n        fclose(f);\n        if (!pass && done >= budget) break;\n        if (!pass) *cursor = next ? next : 0;\n    }\n    if (done >= budget) *cursor = next;\n    return done;\n}\n\n'
OLD_REL = '            size_t want = avail < target / 2 ? (128u << 20) : (48u << 20), done = 0;\n            for (int looked = 0; looked < 1024 && done < want; looked++) {\n                if (range >= n) range = 0;\n                uintptr_t lo = wm_pf_range[range].lo, hi = wm_pf_range[range].hi;\n                if (lo + off >= hi) { range++; off = 0; continue; }\n                size_t len = hi - lo - off < step ? hi - lo - off : step;\n                size_t res = wm_resident(lo + off, len);\n                if (res) {\n                    msync((void *)(lo + off), len, MS_SYNC);\n                    syscall(SYS_madvise, (void *)(lo + off), len, 21 /* MADV_PAGEOUT */);\n                    size_t now = wm_resident(lo + off, len);\n                    if (res > now) total += res - now;\n                    done += res;\n                }\n                off += len;\n            }'
NEW_REL = '            size_t want = avail < target / 2 ? (128u << 20) : (48u << 20), done = 0;\n            for (int pass = 0; pass < 2 && done < want; pass++) {\n              if (pass && (!wm_troca_on() || done >= want / 4)) break;\n              for (int looked = 0; looked < 1024 && done < want; looked++) {\n                if (range >= n) range = 0;\n                uintptr_t lo = wm_pf_range[range].lo, hi = wm_pf_range[range].hi;\n                if (lo + off >= hi) { range++; off = 0; continue; }\n                size_t len = hi - lo - off < step ? hi - lo - off : step;\n                size_t res = wm_resident(lo + off, len);\n                if (res && (pass ? !wm_tr_just_out(lo + off) : !wm_tr_skip(lo + off, len, res))) {\n                    msync((void *)(lo + off), len, MS_SYNC);\n                    syscall(SYS_madvise, (void *)(lo + off), len, 21 /* MADV_PAGEOUT */);\n                    if (!pass) wm_tr_mark_out(lo + off);\n                    size_t now = wm_resident(lo + off, len);\n                    if (res > now) total += res - now;\n                    done += res;\n                }\n                off += len;\n              }\n            }'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    if not TARGET.is_file():
        sys.exit(f"erro: {TARGET} nao encontrado (rodar na raiz da arvore)")
    current = TARGET.read_bytes()
    current_sha = sha(current)
    if current_sha == OUT_SHA:
        print("nextrix-troca: already applied (variante com troca)")
        return
    if current_sha != SRC_SHA:
        sys.exit(f"erro: hash inesperado em {TARGET}: {current_sha} "
                 f"(esperado variante medida {SRC_SHA}, rode lib e "
                 f"medir antes); nada escrito")
    text = current.decode("utf-8")
    checks = [
        ("/* Only msync + PAGEOUT", 1),
        ("static size_t wm_compress_step(uintptr_t *cursor, size_t budget) {", 1),
        ("/* nextrix-medir:", 1),
        (OLD_REL, 1),
        ("        long avail = wm_avail_mb();\n", 1),
        ('"t=%lld.%03lld pid=%d free_mb=%ld swapfree_mb=%ld majflt=%ld thread_cpu_ms=%lld\\n"', 1),
    ]
    for anchor, want in checks:
        if text.count(anchor) != want:
            sys.exit(f"erro: ancora nao encontrada {want}x: {anchor[:60]!r}; nada escrito")
    if "wm_tr_skip" in text:
        sys.exit("erro: troca ja presente mas hash nao e o da variante; nada escrito")
    out = text.replace("/* Only msync + PAGEOUT",
                       HELPER + "/* Only msync + PAGEOUT")
    out = out.replace(
        "static size_t wm_compress_step(uintptr_t *cursor, size_t budget) {",
        "static size_t wm_compress_step_old(uintptr_t *cursor, size_t budget) {")
    out = out.replace("/* nextrix-medir:", SMART + "/* nextrix-medir:")
    out = out.replace(OLD_REL, NEW_REL)
    out = out.replace("        long avail = wm_avail_mb();\n",
                      "        long avail = wm_avail_mb();\n"
                      "        wm_tr_tick = (uint32_t)ticks;\n")
    out = out.replace(
        '"t=%lld.%03lld pid=%d free_mb=%ld swapfree_mb=%ld majflt=%ld thread_cpu_ms=%lld\\n"',
        '"t=%lld.%03lld pid=%d free_mb=%ld swapfree_mb=%ld majflt=%ld thread_cpu_ms=%lld troca_avoid_mb=%llu troca_hot_mb=%llu\\n"')
    out = out.replace(
        "        (long long)cpu.tv_sec * 1000 + cpu.tv_nsec / 1000000);",
        "        (long long)cpu.tv_sec * 1000 + cpu.tv_nsec / 1000000,\n"
        "        wm_tr_avoid_mb, wm_tr_hot_mb);")
    data = out.encode("utf-8")
    if sha(data) != OUT_SHA:
        sys.exit(f"erro: variante gerada com hash {sha(data)}, esperado {OUT_SHA}; nada escrito")
    TARGET.write_bytes(data)
    assert sha(TARGET.read_bytes()) == OUT_SHA
    print(f"nextrix-troca: troca inteligente aplicada {len(current)} -> {len(data)} bytes")

if __name__ == "__main__":
    main()
