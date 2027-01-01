#!/usr/bin/env python3
"""Itens 1 e 2 da auditoria: nomear PIDs e thread auxiliar dormindo.

Roda DEPOIS do nextrix-camadas.py: aceita como origem so a variante em
camadas exata (100.344 B, sha256 c6b9688d...) e gera a variante aux, que embarca no APK e que o job
native-tests compila.

Item 1 (so log, risco zero): medir.log ganha name= (basename do .exe
do cmdline, ou comm), rss_mb= (residente real via /proc/self/statm; pequeno
significa o resto comprimido/no arquivo, nao erro), vsz_mb= (tamanho
total do processo, mesma leitura) e aux_sleep= (1 se a thread esta no sono longo). Nome e lido uma vez por
PID e guardado; RSS e uma leitura pequena 1x/s no log que ja existia.
Nada aloca no caminho quente.

Item 2 (CPU nossa devolvida): processo auxiliar quieto dorme 2 s em
vez de 250 ms. Criterio seguro, todos juntos: WINLATOR_MEM_AUX ligado
(padrao), pelo menos 10 s de vida da thread, nenhum trabalho de
liberacao/compressao e nenhum range novo nos ultimos 5 s, RSS abaixo
de 256 MB e sem pressao forte (avail >= target/2). Acorda no ritmo
normal se aparecer trabalho, range novo, RSS crescer ou a pressao
apertar -- no pior caso com 2 s de atraso, e so na thread de memoria,
nunca bloqueando o jogo. Processo do jogo, que trabalha e tem RSS
grande, nao entra no sono longo: compressao/liberacao dele intactas.
Ticks avancam pelo tempo real dormido, entao troca/camadas nao mudam
de relogio. WINLATOR_MEM_AUX=0 desliga e volta ao ritmo de 250 ms
(A/B no mesmo APK). Nao muda FREE_MB, velocidades, cartao, tema, menu
nem HUD.

Ganho esperado honesto: CPU das nossas threads auxiliares perto de
zero; teto teorico ~0,5 nucleo (auditoria), provavel 0,1-0,3, porque
a troca inteligente ja derrubou o total pra ~0,16 nucleo. RAM de
auxiliar passa a ser medida pelo rss_mb por nome, nao prometida.
Como medir: soma de thread_cpu_ms cai, free_min nao piora, sem
fechamento novo. Voltar atras: WINLATOR_MEM_AUX=0 ou tirar o passo.
Idempotente; hash inesperado = erro claro sem escrever.
"""
import hashlib, pathlib, sys

TARGET = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
SRC_SHA = "c6b9688d346598c49fdd7ee00a9edf496475f9d3ba2807f6d44efc98b6a08eb2"
OUT_SHA = "10087cca44eb9d364fa9acf56bbfac51c0ab760835873ac0d65e4775fce284f3"

HELPER = '/* nextrix-aux: nome/RSS no log + thread auxiliar dormindo.\n   Item 1: medir.log ganha name= (basename do .exe do cmdline, ou\n   comm), rss_mb= (residente via /proc/self/statm) e aux_sleep=.\n   Nome lido uma vez por PID; RSS e leitura pequena no log 1x/s.\n   Item 2: auxiliar quieto dorme 2 s em vez de 250 ms. Criterio:\n   >=10 s de thread, sem trabalho de liberacao/compressao e sem\n   range novo por 5 s, RSS < 256 MB, sem pressao forte\n   (avail >= target/2). Acorda no ritmo normal com trabalho, range\n   novo, RSS grande ou pressao -- atraso maximo de 2 s so na thread\n   de memoria, nunca no jogo. Processo do jogo trabalha e tem RSS\n   grande: nao dorme, compressao/liberacao intactas.\n   WINLATOR_MEM_AUX=0 desliga (A/B no mesmo APK); padrao ligado.\n   Nao muda FREE_MB, velocidades nem o cartao. */\nstatic int wm_aux_on_cache = -1;\nstatic int wm_aux_quiet;\nstatic int wm_aux_on(void) {\n    if (wm_aux_on_cache < 0) {\n        const char *e = getenv("WINLATOR_MEM_AUX");\n        wm_aux_on_cache = !(e && e[0] == \'0\');\n    }\n    return wm_aux_on_cache;\n}\nstatic long wm_rss_mb(void) {\n    char b[256];\n    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/self/statm",\n                         O_RDONLY | O_CLOEXEC);\n    if (f < 0) return -1;\n    long n = syscall(SYS_read, f, b, sizeof b - 1);\n    syscall(SYS_close, f);\n    if (n <= 0) return -1;\n    b[n] = 0;\n    char *p = strchr(b, \' \');\n    if (!p) return -1;\n    long pages = atol(p + 1);\n    long ps = sysconf(_SC_PAGESIZE);\n    return pages > 0 && ps > 0 ? (long)(pages * (ps / 1024) / 1024) : -1;\n}\nstatic long wm_vsz_mb(void) {\n    char b[256];\n    int f = (int)syscall(SYS_openat, AT_FDCWD, \"/proc/self/statm\",\n                         O_RDONLY | O_CLOEXEC);\n    if (f < 0) return -1;\n    long n = syscall(SYS_read, f, b, sizeof b - 1);\n    syscall(SYS_close, f);\n    if (n <= 0) return -1;\n    b[n] = 0;\n    long pages = atol(b);\n    long ps = sysconf(_SC_PAGESIZE);\n    return pages > 0 && ps > 0 ? (long)(pages * (ps / 1024) / 1024) : -1;\n}\nstatic char wm_name_cache[64];\nstatic int wm_name_pid;\nstatic const char *wm_proc_name(void) {\n    int me = (int)getpid();\n    if (wm_name_pid == me && wm_name_cache[0]) return wm_name_cache;\n    wm_name_pid = me;\n    strcpy(wm_name_cache, "?");\n    char b[1024];\n    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/self/cmdline",\n                         O_RDONLY | O_CLOEXEC);\n    long n = f >= 0 ? syscall(SYS_read, f, b, sizeof b - 1) : -1;\n    if (f >= 0) syscall(SYS_close, f);\n    const char *pick = NULL, *first = NULL;\n    if (n > 0) {\n        b[n] = 0;\n        for (long i = 0; i < n;) {\n            const char *tok = b + i;\n            long len = (long)strlen(tok);\n            if (len && !first) first = tok;\n            if (len && strcasestr(tok, ".exe")) { pick = tok; break; }\n            i += len + 1;\n        }\n    }\n    if (!pick) pick = first;\n    if (pick) {\n        const char *base = pick;\n        for (const char *p = pick; *p; p++)\n            if (*p == \'/\' || *p == \'\\\\\') base = p + 1;\n        size_t j = 0;\n        for (size_t i = 0; base[i] && j < sizeof wm_name_cache - 1; i++) {\n            char c = base[i];\n            wm_name_cache[j++] = (c >= \'A\' && c <= \'Z\') ||\n                (c >= \'a\' && c <= \'z\') || (c >= \'0\' && c <= \'9\') ||\n                c == \'.\' || c == \'_\' || c == \'-\' ? c : \'_\';\n        }\n        wm_name_cache[j] = 0;\n        if (!j) strcpy(wm_name_cache, "?");\n    }\n    return wm_name_cache;\n}\n/* 1 = auxiliar quieto, pode dormir 2 s. Puro, testavel no host. */\nstatic int wm_aux_decide(int on, uint32_t ticks, uint32_t last_work,\n                         long rss_mb, long avail_mb, long target_mb) {\n    if (!on || ticks < 40 || ticks - last_work < 20) return 0;\n    if (rss_mb < 0 || rss_mb >= 256) return 0;\n    if (avail_mb < 0 || avail_mb < target_mb / 2) return 0;\n    return 1;\n}\n\n'

OLD_VARS = """    int range = 0, ticks = 0;
    size_t off = 0, total = 0, zram = 0;
"""
NEW_VARS = """    int range = 0, ticks = 0, prev_n = 0;
    uint32_t last_work = 0;
    size_t off = 0, total = 0, zram = 0, prev_work = 0;
"""
OLD_HEAD = """    for (;;) {
        struct timespec ts = {0, 250000000};
        nanosleep(&ts, NULL);
        long avail = wm_avail_mb();
        wm_tr_tick = (uint32_t)ticks;
        wm_cam_brain(avail);
        int n = atomic_load(&wm_pf_count);
"""
NEW_HEAD = """    for (;;) {
        int sleep_ticks = wm_aux_quiet ? 8 : 1;
        struct timespec ts = {0, 250000000L * sleep_ticks};
        nanosleep(&ts, NULL);
        int prev_ticks = ticks;
        ticks += sleep_ticks;
        long avail = wm_avail_mb();
        wm_tr_tick = (uint32_t)ticks;
        wm_cam_brain(avail);
        int n = atomic_load(&wm_pf_count);
"""
OLD_SCHED = """        ++ticks;
        if (ticks % 4 == 0) wm_medir(dir, avail);
        if (!(cz && cz[0] == '0') && avail >= 0 && avail < target && ticks % 4 == 0)
            zram += wm_compress_step(&cursor, (size_t)(avail < target / 2 ? 128 : avail < target * 2 / 3 ? 64 : 32) << 20);
        if (dir && ticks % 20 == 0) {
"""
NEW_SCHED = """        if (ticks / 4 != prev_ticks / 4) wm_medir(dir, avail);
        if (!(cz && cz[0] == '0') && avail >= 0 && avail < target && ticks / 4 != prev_ticks / 4)
            zram += wm_compress_step(&cursor, (size_t)(avail < target / 2 ? 128 : avail < target * 2 / 3 ? 64 : 32) << 20);
        if (total + zram != prev_work || n != prev_n) {
            last_work = (uint32_t)ticks;
            prev_work = total + zram;
        }
        prev_n = n;
        wm_aux_quiet = wm_aux_decide(wm_aux_on(), (uint32_t)ticks, last_work,
            (uint32_t)ticks - last_work >= 20 ? wm_rss_mb() : -1,
            avail, target);
        if (dir && ticks / 20 != prev_ticks / 20) {
"""
OLD_START = """    if (old == me || !atomic_compare_exchange_strong(&wm_rel_owner, &old, me)) return;
    pthread_t t;
"""
NEW_START = """    if (old == me || !atomic_compare_exchange_strong(&wm_rel_owner, &old, me)) return;
    wm_aux_quiet = 0;
    pthread_t t;
"""

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    if not TARGET.is_file():
        sys.exit(f"erro: {TARGET} nao encontrado (rodar na raiz da arvore)")
    current = TARGET.read_bytes()
    current_sha = sha(current)
    if current_sha == OUT_SHA:
        print("nextrix-aux: already applied (variante aux)")
        return
    if current_sha != SRC_SHA:
        sys.exit(f"erro: hash inesperado em {TARGET}: {current_sha} "
                 f"(esperado variante em camadas {SRC_SHA}, rode lib, "
                 f"medir, troca e camadas antes); nada escrito")
    text = current.decode("utf-8")
    checks = [
        ("/* nextrix-medir:", 1),
        ("char path[640], line[640];", 1),
        ('camadas_evict=%llu\\n"', 1),
        ("        wm_cam_nivel, wm_cam_cold_ticks / 4, wm_cam_fb_win, wm_cam_evict);", 1),
        (OLD_VARS, 1),
        (OLD_HEAD, 1),
        (OLD_SCHED, 1),
        (OLD_START, 1),
    ]
    for anchor, want in checks:
        if text.count(anchor) != want:
            sys.exit(f"erro: ancora nao encontrada {want}x: {anchor[:60]!r}; nada escrito")
    if "wm_aux_decide" in text:
        sys.exit("erro: aux ja presente mas hash nao e o da variante; nada escrito")
    out = text.replace("/* nextrix-medir:", HELPER + "/* nextrix-medir:")
    out = out.replace("char path[640], line[640];", "char path[640], line[768];")
    out = out.replace('camadas_evict=%llu\\n"',
                      'camadas_evict=%llu name=%s rss_mb=%ld vsz_mb=%ld aux_sleep=%d\\n"')
    out = out.replace("        wm_cam_nivel, wm_cam_cold_ticks / 4, wm_cam_fb_win, wm_cam_evict);",
                      "        wm_cam_nivel, wm_cam_cold_ticks / 4, wm_cam_fb_win, wm_cam_evict,\n"
                      "        wm_proc_name(), wm_rss_mb(), wm_vsz_mb(), wm_aux_quiet);")
    out = out.replace(OLD_VARS, NEW_VARS)
    out = out.replace(OLD_HEAD, NEW_HEAD)
    out = out.replace(OLD_SCHED, NEW_SCHED)
    out = out.replace(OLD_START, NEW_START)
    data = out.encode("utf-8")
    if sha(data) != OUT_SHA:
        sys.exit(f"erro: variante gerada com hash {sha(data)}, esperado {OUT_SHA}; nada escrito")
    TARGET.write_bytes(data)
    assert sha(TARGET.read_bytes()) == OUT_SHA
    print(f"nextrix-aux: aux aplicado {len(current)} -> {len(data)} bytes")

if __name__ == "__main__":
    main()
