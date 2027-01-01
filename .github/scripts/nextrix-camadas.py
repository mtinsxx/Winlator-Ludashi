#!/usr/bin/env python3
"""Camadas v2 adaptaveis com cerebro de fundo local (IA leve no motor).

Roda DEPOIS do nextrix-troca.py: aceita so a variante com troca exata
(89.248 B, sha256 212c53f0...) e gera a variante em camadas v2
(100.344 B, sha256 c6b9688d...).

Cerebro local sem nuvem/API: observa avail/swapfree/reuso/fallback/
majflt, nivel 0-3 com histerese, frio adaptavel 60-240 s (comeca
120 s), orcamento de fallback por janela de 10 s (0/64/256/1024 MB
por nivel, divisor aprendido ate 8x). Fallback dominando aperta e
encurta o frio; majflt alto alonga o frio; queda brusca/nivel 3
afrouxa pra nao fechar. Passada de seguranca nao fura o cerebro.
Aprendizado entre sessoes em cerebro-<exe>.txt pequeno e apagavel
no diretorio de status. Tabela da troca: teto fixo 16384, despeja
orfa sem reuso >360 s. Custo declarado <0,1% de um nucleo.
WINLATOR_MEM_CAMADAS=0 desliga; FREE_MB/velocidades/cartao intactos.
medir.log: camadas_morno/frio/fallback_mb + camadas_nivel,
camadas_frio_s, camadas_fb_win_mb, camadas_evict. Criterio: nao
fechar, free_min >=589 MB, majflt cair vs 639k, fallback nao
dominar, frio >0. Idempotente; hash inesperado = erro sem escrever.
"""
import hashlib, pathlib, sys

TARGET = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
SRC_SHA = "212c53f01345021fdecf19070075666f2cf5bacaa468ff19de6e4364a0cf87f9"
OUT_SHA = "c6b9688d346598c49fdd7ee00a9edf496475f9d3ba2807f6d44efc98b6a08eb2"

HELPER = r"""/* nextrix-camadas v2: cerebro de fundo local, memoria em camadas.
   IA leve no motor, sem nuvem/API: observa pressao (avail/swapfree),
   reuso, fallback e majflt 1x/s; ajusta nivel com histerese, janela
   de frio e orcamento de fallback por janela de 10 s. Custo: contas
   simples por tick de 250 ms + 2 leituras /proc por segundo + salvar
   aprendizado 1x/min; teto declarado <0,1% de um nucleo.
   Niveis: entra 1 avail<850, 2 avail<600, 3 avail<450; sai 3->2
   avail>600, 2->1 avail>750, 1->0 avail>1000 (histerese, nao oscila).
   Frio adaptavel 60-240 s (comeca 120 s): fallback dominando a
   janela encurta o frio e aperta o orcamento (divisor ate 8x);
   majflt alto alonga o frio (proteger); queda brusca de avail ou
   nivel 3 afrouxa o orcamento pra nao fechar. Orcamento fallback
   por 10 s: nivel 0=0, 1=64, 2=256, 3=1024 MB, dividido pelo
   divisor aprendido. Passada de seguranca NAO fura o cerebro:
   quente/morno retido continua retido sem orcamento.
   Aprendizado entre sessoes: arquivo pequeno cerebro-<exe>.txt no
   diretorio de status (frio+divisor validados e limitados, escrita
   atomica por pid, apagavel = volta ao padrao). Tabela da troca tem
   teto fixo 16384 entradas e agora despeja entrada orfa antiga
   (sem reuso >360 s) em vez de encher e perder opiniao.
   WINLATOR_MEM_CAMADAS=0 desliga; padrao ligado. FREE_MB, velocidades
   e cartao intactos. Log: camadas_nivel, camadas_frio_s,
   camadas_fb_win_mb, camadas_evict. */
static int wm_cam_on_cache = -1;
static unsigned long long wm_cam_morno_mb, wm_cam_frio_mb, wm_cam_fallback_mb;
#define wm_cam_evict wm_cam_evict_fwd
static int wm_cam_nivel, wm_cam_div = 1, wm_cam_loaded;
static uint32_t wm_cam_cold_ticks = 480, wm_cam_win_tick, wm_cam_save_tick;
static unsigned long long wm_cam_fb_win, wm_cam_morno_win, wm_cam_frio_win;
static long wm_cam_prev_avail = -1, wm_cam_prev_majflt = -1;
static int wm_cam_on(void) {
    if (wm_cam_on_cache < 0) {
        const char *e = getenv("WINLATOR_MEM_CAMADAS");
        wm_cam_on_cache = !(e && e[0] == '0');
    }
    return wm_cam_on_cache;
}
static long wm_cam_swapfree_mb(void) {
    char b[2048];
    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/meminfo", O_RDONLY | O_CLOEXEC);
    if (f < 0) return -1;
    long n = syscall(SYS_read, f, b, sizeof b - 1);
    syscall(SYS_close, f);
    if (n <= 0) return -1;
    b[n] = 0;
    char *q = strstr(b, "SwapFree:");
    return q ? atol(q + 9) / 1024 : -1;
}
static long wm_cam_majflt(void) {
    char b[1024];
    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/self/stat", O_RDONLY | O_CLOEXEC);
    if (f < 0) return -1;
    long n = syscall(SYS_read, f, b, sizeof b - 1);
    syscall(SYS_close, f);
    if (n <= 0) return -1;
    b[n] = 0;
    char *q = strrchr(b, ')');
    if (!q) return -1;
    long v[10];
    if (sscanf(q + 2, "%*c %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld",
               &v[0],&v[1],&v[2],&v[3],&v[4],&v[5],&v[6],&v[7],&v[8],&v[9]) < 10)
        return -1;
    return v[9];   /* campo 12: majflt */
}
/* Puro/testavel: nivel com histerese. */
static int wm_cam_nivel_next(int nivel, long avail) {
    if (avail < 0) return nivel;
    if (avail < 450) return 3;
    if (nivel == 3 && avail <= 600) return 3;
    if (avail < 600) return 2;
    if (nivel >= 2 && avail <= 750) return 2;
    if (avail < 850) return 1;
    if (nivel >= 1 && avail <= 1000) return 1;
    return 0;
}
static unsigned long long wm_cam_budget(void) {
    static const unsigned long long base[4] = {0, 64, 256, 1024};
    return base[wm_cam_nivel & 3] / (unsigned)wm_cam_div;
}
static void wm_cam_path(char *out, size_t cap, int tmp) {
    const char *dir = getenv("WINLATOR_MEM_STATUS_DIR");
    if (!dir || !dir[0]) { out[0] = 0; return; }
    char name[64] = "jogo", b[512];
    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    long n = f >= 0 ? syscall(SYS_read, f, b, sizeof b - 1) : -1;
    if (f >= 0) syscall(SYS_close, f);
    if (n > 0) {
        b[n] = 0;
        for (long i = 0; i < n;) {
            const char *tok = b + i;
            long len = (long)strlen(tok);
            if (len && strcasestr(tok, ".exe")) {
                const char *base = tok;
                for (const char *q = tok; *q; q++)
                    if (*q == '/' || *q == '\\') base = q + 1;
                size_t j = 0;
                for (size_t k = 0; base[k] && j < sizeof name - 1; k++) {
                    char c = base[k];
                    name[j++] = (c>='A'&&c<='Z')||(c>='a'&&c<='z')||
                        (c>='0'&&c<='9')||c=='.'||c=='_'||c=='-' ? c : '_';
                }
                name[j] = 0;
                break;
            }
            i += len + 1;
        }
    }
    if (tmp) snprintf(out, cap, "%s/.cerebro-%s.%d.tmp", dir, name, (int)getpid());
    else snprintf(out, cap, "%s/cerebro-%s.txt", dir, name);
}
static void wm_cam_load(void) {
    wm_cam_loaded = 1;
    char path[640];
    wm_cam_path(path, sizeof path, 0);
    if (!path[0]) return;
    int f = (int)syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
    if (f < 0) return;
    char b[256];
    long n = syscall(SYS_read, f, b, sizeof b - 1);
    syscall(SYS_close, f);
    if (n <= 0) return;
    b[n] = 0;
    long cold = 0, div = 0;
    if (sscanf(b, "frio_s=%ld divisor=%ld", &cold, &div) == 2) {
        if (cold >= 60 && cold <= 240) wm_cam_cold_ticks = (uint32_t)cold * 4;
        if (div == 1 || div == 2 || div == 4 || div == 8) wm_cam_div = (int)div;
    }
}
static void wm_cam_save(void) {
    char path[640], tmp[640], line[128];
    wm_cam_path(path, sizeof path, 0);
    wm_cam_path(tmp, sizeof tmp, 1);
    if (!path[0] || !tmp[0]) return;
    int f = (int)syscall(SYS_openat, AT_FDCWD, tmp,
                         O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (f < 0) return;
    int len = snprintf(line, sizeof line, "frio_s=%u divisor=%d\n",
                       wm_cam_cold_ticks / 4, wm_cam_div);
    syscall(SYS_write, f, line, (size_t)len);
    syscall(SYS_close, f);
    rename(tmp, path);
}
/* Cerebro: chamado 1x por tick da thread de liberacao. */
static void wm_cam_brain(long avail) {
    if (!wm_cam_on()) return;
    if (!wm_cam_loaded) wm_cam_load();
    wm_cam_nivel = wm_cam_nivel_next(wm_cam_nivel, avail);
    if (wm_tr_tick - wm_cam_win_tick < 40) return;   /* janela 10 s */
    long maj = wm_cam_majflt();
    long dmaj = maj >= 0 && wm_cam_prev_majflt >= 0 ? maj - wm_cam_prev_majflt : 0;
    if (maj >= 0) wm_cam_prev_majflt = maj;
    int queda = wm_cam_prev_avail >= 0 && avail >= 0 &&
                wm_cam_prev_avail - avail > 300;
    if (wm_cam_fb_win >= 32 &&
        wm_cam_fb_win > wm_cam_morno_win + wm_cam_frio_win) {
        if (wm_cam_div < 8) wm_cam_div *= 2;         /* fallback dominou: aperta */
        if (wm_cam_cold_ticks > 240) wm_cam_cold_ticks -= 120;
    } else if (dmaj > 20000) {
        if (wm_cam_cold_ticks < 960) wm_cam_cold_ticks += 120;  /* engasgo: protege */
    } else if (wm_cam_nivel == 0 && wm_cam_cold_ticks < 480) {
        wm_cam_cold_ticks += 60;                     /* calma: volta ao padrao */
    }
    if ((queda || wm_cam_nivel == 3) && wm_cam_div > 1)
        wm_cam_div /= 2;                             /* risco de fechar: afrouxa */
    wm_cam_prev_avail = avail;
    wm_cam_fb_win = wm_cam_morno_win = wm_cam_frio_win = 0;
    wm_cam_win_tick = wm_tr_tick;
    if (wm_tr_tick - wm_cam_save_tick >= 240) {
        wm_cam_save_tick = wm_tr_tick;
        wm_cam_save();
    }
}
/* 0=morno/quente reter; 1=frio arquivo; 2=morno fallback com orcamento. */
static int wm_cam_class(uintptr_t a, size_t len, size_t res,
                        long swapfree, long avail, long target) {
    (void)avail; (void)target;
    struct { uintptr_t key; uint32_t first, out, hot_until, seen; } *e =
        wm_tr_entry(a);
    if (!e) return 1;
    if (!e->seen) e->seen = e->first;
    if (e->out && res >= len / 4) {
        if (wm_tr_tick - e->out <= WM_TR_REUSE_TICKS)
            e->hot_until = wm_tr_tick + WM_TR_HOT_TICKS;
        e->seen = wm_tr_tick;
        e->out = 0;
        return 0;
    }
    if (wm_tr_tick < e->hot_until) return 0;
    if (wm_tr_tick - e->seen >= wm_cam_cold_ticks) return 1;
    unsigned long long mb = len >> 20;
    if (wm_cam_nivel >= 1 && swapfree >= 0 && swapfree <= 32 &&
        wm_cam_fb_win + mb <= wm_cam_budget()) {
        wm_cam_fb_win += mb;
        return 2;
    }
    if (wm_cam_nivel == 3 && wm_cam_fb_win + mb <= wm_cam_budget()) {
        wm_cam_fb_win += mb;
        return 2;
    }
    return 0;
}
static int wm_cam_is_warm(uintptr_t a) {
    if (!wm_cam_on()) return 0;
    struct { uintptr_t key; uint32_t first, out, hot_until, seen; } *e =
        wm_tr_entry(a);
    if (!e) return 0;
    if (!e->seen) e->seen = e->first;
    return wm_tr_tick - e->seen < wm_cam_cold_ticks;
}
static void wm_cam_mark_out(uintptr_t a) {
    if (!wm_cam_on()) return;
    struct { uintptr_t key; uint32_t first, out, hot_until, seen; } *e =
        wm_tr_entry(a);
    if (e) e->out = wm_tr_tick;
}


"""
OLD_REL = '            size_t want = avail < target / 2 ? (128u << 20) : (48u << 20), done = 0;\n            for (int pass = 0; pass < 2 && done < want; pass++) {\n              if (pass && (!wm_troca_on() || done >= want / 4)) break;\n              for (int looked = 0; looked < 1024 && done < want; looked++) {\n                if (range >= n) range = 0;\n                uintptr_t lo = wm_pf_range[range].lo, hi = wm_pf_range[range].hi;\n                if (lo + off >= hi) { range++; off = 0; continue; }\n                size_t len = hi - lo - off < step ? hi - lo - off : step;\n                size_t res = wm_resident(lo + off, len);\n                if (res && (pass ? !wm_tr_just_out(lo + off) : !wm_tr_skip(lo + off, len, res))) {\n                    msync((void *)(lo + off), len, MS_SYNC);\n                    syscall(SYS_madvise, (void *)(lo + off), len, 21 /* MADV_PAGEOUT */);\n                    if (!pass) wm_tr_mark_out(lo + off);\n                    size_t now = wm_resident(lo + off, len);\n                    if (res > now) total += res - now;\n                    done += res;\n                }\n                off += len;\n              }\n            }\n        }\n'
NEW_REL = '            size_t want = avail < target / 2 ? (128u << 20) : (48u << 20), done = 0;\n            long cam_swapfree = wm_cam_on() ? wm_cam_swapfree_mb() : -1;\n            for (int pass = 0; pass < 2 && done < want; pass++) {\n              if (pass && (!wm_troca_on() || done >= want / 4)) break;\n              for (int looked = 0; looked < 1024 && done < want; looked++) {\n                if (range >= n) range = 0;\n                uintptr_t lo = wm_pf_range[range].lo, hi = wm_pf_range[range].hi;\n                if (lo + off >= hi) { range++; off = 0; continue; }\n                size_t len = hi - lo - off < step ? hi - lo - off : step;\n                size_t res = wm_resident(lo + off, len);\n                if (res && (pass ? !wm_tr_just_out(lo + off) : !wm_tr_skip(lo + off, len, res))) {\n                    int cam = wm_cam_on() ? wm_cam_class(lo + off, len, res, cam_swapfree, avail, target) : 1;\n                    if (cam == 0 && wm_cam_on()) {\n                        if (!pass) { wm_cam_morno_mb += len >> 20; wm_cam_morno_win += len >> 20; }\n                    } else {\n                        msync((void *)(lo + off), len, MS_SYNC);\n                        syscall(SYS_madvise, (void *)(lo + off), len, 21 /* MADV_PAGEOUT */);\n                        if (!pass) { wm_tr_mark_out(lo + off); wm_cam_mark_out(lo + off); }\n                        if (wm_cam_on()) {\n                            if (cam == 1) { wm_cam_frio_mb += len >> 20; wm_cam_frio_win += len >> 20; }\n                            else wm_cam_fallback_mb += len >> 20;\n                        }\n                        size_t now = wm_resident(lo + off, len);\n                        if (res > now) total += res - now;\n                        done += res;\n                    }\n                }\n                off += len;\n              }\n            }\n        }\n'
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
        ("    return NULL;   /* tabela cheia na vizinhanca: sem opiniao, nao pula */", 1),
        ("static unsigned long long wm_tr_avoid_mb, wm_tr_hot_mb;", 1),
        ('troca_avoid_mb=%llu troca_hot_mb=%llu\\n"', 1),
        ("        wm_tr_avoid_mb, wm_tr_hot_mb);", 1),
        ("        wm_tr_tick = (uint32_t)ticks;", 1),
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
    out = out.replace("static unsigned long long wm_tr_avoid_mb, wm_tr_hot_mb;",
                      "static unsigned long long wm_tr_avoid_mb, wm_tr_hot_mb;\nstatic unsigned long long wm_cam_evict_fwd;")
    out = out.replace("    return NULL;   /* tabela cheia na vizinhanca: sem opiniao, nao pula */",
                      "    {   /* despeja orfa antiga: tabela tem teto e nao enche pra sempre */\n"
                      "        size_t best = (size_t)-1; uint32_t oldest = wm_tr_tick;\n"
                      "        for (int i = 0; i < 16; i++) {\n"
                      "            size_t s = (h + (size_t)i) & (WM_TR_SLOTS - 1);\n"
                      "            uint32_t seen = wm_tr_tab[s].seen ? wm_tr_tab[s].seen : wm_tr_tab[s].first;\n"
                      "            if (wm_tr_tick >= wm_tr_tab[s].hot_until && seen < oldest) { oldest = seen; best = s; }\n"
                      "        }\n"
                      "        if (best != (size_t)-1 && wm_tr_tick - oldest > 1440) {\n"
                      "            wm_tr_tab[best].key = key;\n"
                      "            wm_tr_tab[best].first = wm_tr_tick;\n"
                      "            wm_tr_tab[best].seen = wm_tr_tick;\n"
                      "            wm_tr_tab[best].out = 0;\n"
                      "            wm_tr_tab[best].hot_until = 0;\n"
                      "            wm_cam_evict_fwd++;\n"
                      "            return &wm_tr_tab[best];\n"
                      "        }\n"
                      "    }\n"
                      "    return NULL;   /* vizinhanca quente: sem opiniao, nao pula */")
    out = out.replace("char path[640], line[256];", "char path[640], line[640];")
    out = out.replace('troca_avoid_mb=%llu troca_hot_mb=%llu\\n"',
                      'troca_avoid_mb=%llu troca_hot_mb=%llu camadas_morno_mb=%llu camadas_frio_mb=%llu camadas_fallback_mb=%llu camadas_nivel=%d camadas_frio_s=%u camadas_fb_win_mb=%llu camadas_evict=%llu\\n"')
    out = out.replace("        wm_tr_avoid_mb, wm_tr_hot_mb);",
                      "        wm_tr_avoid_mb, wm_tr_hot_mb,\n        wm_cam_morno_mb, wm_cam_frio_mb, wm_cam_fallback_mb,\n        wm_cam_nivel, wm_cam_cold_ticks / 4, wm_cam_fb_win, wm_cam_evict);")
    out = out.replace("        wm_tr_tick = (uint32_t)ticks;",
                      "        wm_tr_tick = (uint32_t)ticks;\n        wm_cam_brain(avail);")
    data = out.encode("utf-8")
    if sha(data) != OUT_SHA:
        sys.exit(f"erro: variante gerada com hash {sha(data)}, esperado {OUT_SHA}; nada escrito")
    TARGET.write_bytes(data)
    assert sha(TARGET.read_bytes()) == OUT_SHA
    print(f"nextrix-camadas: camadas aplicadas {len(current)} -> {len(data)} bytes")

if __name__ == "__main__":
    main()
