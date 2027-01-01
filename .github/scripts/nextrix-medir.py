#!/usr/bin/env python3
"""Medicao: log 1x/s na biblioteca de memoria, sem mudar comportamento.

Roda DEPOIS do nextrix-lib.py: aceita como origem so a biblioteca
atualizada exata (81.718 B, sha256 1ab57829...) e gera a variante medida
(83.832 B, sha256 8c5b9f97...), que e a que embarca no APK e a que o job
native-tests compila. O patch so acrescenta log: nao toca FREE_MB,
velocidades de compressao/liberacao nem pagefile.

Log novo: medir.log na mesma pasta dos outros (Winlator/memoria, via
WINLATOR_MEM_STATUS_DIR), 1 linha por segundo por processo que tem a
thread de memoria ativa:
  t=<monotonico s.ms> pid=<pid> free_mb=<MemAvailable>
  swapfree_mb=<SwapFree> majflt=<falhas maiores do processo>
  thread_cpu_ms=<CPU acumulada da thread de memoria>
Sem fsync por linha; teto simples de 8 MB (trunca e recomeca).
Idempotente; hash inesperado = erro claro sem escrever.
"""
import hashlib, pathlib, sys

TARGET = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
SRC_SHA = "1ab57829c3b18dcdf35952da3bd9dc7782c9af020b9f253b13fd7ec1c2d5bd4e"
OUT_SHA = "04c7b0e86122e0ea3e812125eef594e05b717c12c121ff9f6725e10fadc2e783"
HELPER = r'''/* nextrix-medir: log de medicao 1x/s, so observa, nao muda comportamento. */
static void wm_medir(const char *dir, long avail_mb) {
    if (!dir) return;
    long swap_free_mb = -1;
    char b[2048];
    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/meminfo", O_RDONLY | O_CLOEXEC);
    if (f >= 0) {
        long n = syscall(SYS_read, f, b, sizeof b - 1);
        syscall(SYS_close, f);
        if (n > 0) { b[n] = 0; char *q = strstr(b, "SwapFree:");
                     if (q) swap_free_mb = atol(q + 9) / 1024; }
    }
    long majflt = -1;
    f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/self/stat", O_RDONLY | O_CLOEXEC);
    if (f >= 0) {
        long n = syscall(SYS_read, f, b, sizeof b - 1);
        syscall(SYS_close, f);
        if (n > 0) { b[n] = 0; char *p = strrchr(b, ')');
            if (p) { /* campos apos comm: state e o 3o; majflt e o 12o */
                p += 2; int field = 3;
                while (*p && field < 12) {
                    while (*p && *p != ' ') p++;
                    while (*p == ' ') p++;
                    field++;
                }
                if (*p) majflt = atol(p);
            } }
    }
    struct timespec mono = {0, 0}, cpu = {0, 0};
    clock_gettime(CLOCK_MONOTONIC, &mono);
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &cpu);
    char path[640], line[256];
    snprintf(path, sizeof path, "%s/medir.log", dir);
    int len = snprintf(line, sizeof line,
        "t=%lld.%03lld pid=%d free_mb=%ld swapfree_mb=%ld majflt=%ld thread_cpu_ms=%lld\n",
        (long long)mono.tv_sec, (long long)(mono.tv_nsec / 1000000),
        (int)getpid(), avail_mb, swap_free_mb, majflt,
        (long long)cpu.tv_sec * 1000 + cpu.tv_nsec / 1000000);
    f = (int)syscall(SYS_openat, AT_FDCWD, path,
                     O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    if (f < 0) return;
    struct stat st;
    if (fstat(f, &st) == 0 && st.st_size > (8 << 20)) {
        if (ftruncate(f, 0) == 0) lseek(f, 0, SEEK_SET);
    }
    syscall(SYS_write, f, line, (size_t)len);
    syscall(SYS_close, f);
}

'''
ANCHOR = "static void *wm_rel_thread(void *arg) {"
CALL_ANCHOR = "        ++ticks;\n"
CALL = "        if (ticks % 4 == 0) wm_medir(dir, avail);\n"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    if not TARGET.is_file():
        sys.exit(f"erro: {TARGET} nao encontrado (rodar na raiz da arvore)")
    current = TARGET.read_bytes()
    current_sha = sha(current)
    if current_sha == OUT_SHA:
        print("nextrix-medir: already applied (variante medida)")
        return
    if current_sha != SRC_SHA:
        sys.exit(f"erro: hash inesperado em {TARGET}: {current_sha} "
                 f"(esperado biblioteca atualizada {SRC_SHA}, rode o "
                 f"nextrix-lib.py antes); nada escrito")
    text = current.decode("utf-8")
    if text.count(ANCHOR) != 1 or text.count(CALL_ANCHOR) != 1:
        sys.exit("erro: ancora da thread de memoria nao encontrada 1x; nada escrito")
    if "wm_medir" in text:
        sys.exit("erro: wm_medir ja presente mas hash nao e o da variante; nada escrito")
    out = text.replace(ANCHOR, HELPER + ANCHOR)
    out = out.replace(CALL_ANCHOR, CALL_ANCHOR + CALL)
    data = out.encode("utf-8")
    if sha(data) != OUT_SHA:
        sys.exit(f"erro: variante gerada com hash {sha(data)}, esperado {OUT_SHA}; nada escrito")
    TARGET.write_bytes(data)
    assert sha(TARGET.read_bytes()) == OUT_SHA
    print(f"nextrix-medir: log de medicao aplicado {len(current)} -> {len(data)} bytes")

if __name__ == "__main__":
    main()
