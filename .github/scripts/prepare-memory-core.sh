#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

SOURCE="app/src/main/cpp/winlator/winlator_mem.c"
test -s "$SOURCE"
grep -q wm_diag "$SOURCE" || echo "a23f7456aff4505da42a22265bc7f8c52d90e7920bf98c18cb76da1586609b5e  $SOURCE" | sha256sum -c -

# Keep the regression test fixture compressed for now; the production source
# is tracked directly in Git and is no longer reconstructed from split chunks.
base64 -d .github/integrations/memory-core-tests-v0.2.9.part1 | gzip -dc > "$RUNNER_TEMP/memory-core-test.c"
echo "d4422a9fa0fb5bdba1749af7936e2762503392d3b8f439f5ab05772d9f51c4f9  $RUNNER_TEMP/memory-core-test.c" | sha256sum -c -

# Show the Memory Core card in the container editor (Compatibility tab).
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/java/com/winlator/cmod/ui/container/ContainerEditorV2.kt")
t = p.read_bytes()
if b"MemoryCoreCard(" not in t:
    anchor = b'item(key = "compatibility-1")'
    assert t.count(anchor) == 1, "compatibility anchor not found"
    card = b's.editing?.let { c -> item(key = "compatibility-memory") { MemoryCoreCard(c) } }\n            '
    p.write_bytes(t.replace(anchor, card + anchor))
PY

# Put the Memory Core log in a visible folder: <internal storage>/Winlator/memoria
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/java/com/winlator/cmod/xenvironment/components/GuestProgramLauncherComponent.java")
t = p.read_bytes()
if b"launcher.txt" not in t:
    old = b'new File(environment.getContext().getFilesDir(), "winlator-mem")'
    new = b'new File(android.os.Environment.getExternalStorageDirectory(), "Winlator/memoria")'
    assert t.count(old) == 1, "state dir anchor not found"
    t = t.replace(old, new)
    anchor = b'Log.d("GuestLauncher", "Memory Core v0.2.9: budget="'
    assert t.count(anchor) == 1, "log anchor not found"
    marker = (b'FileUtils.writeString(new File(stateDir, "launcher.txt"), "budget=" + memBudget\n'
              b'                    + "\\npagefile=" + memPagefile\n'
              b'                    + "\\nlib=" + memDest.isFile()\n'
              b'                    + "\\nLD_PRELOAD=" + ld_preload + "\\n");\n            ')
    p.write_bytes(t.replace(anchor, marker + anchor))
PY

# Diagnostic: record every mapping of 16 MB or more in Winlator/memoria/maps.log
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
t = p.read_bytes()
if b"wm_diag" not in t:
    diag = rb'''#include <sys/syscall.h>
static void wm_diag(int load, void *addr, size_t len, int prot, int flags, int fd) {
    static _Atomic int count;
    if (!load && len < (16u << 20)) return;
    if (atomic_fetch_add(&count, 1) >= 400) return;
    const char *dir = getenv("WINLATOR_MEM_STATUS_DIR");
    if (!dir) return;
    int saved = errno;
    char path[640], line[200];
    snprintf(path, sizeof path, "%s/maps.log", dir);
    int n = snprintf(line, sizeof line,
        "%s pid=%d mb=%zu addr=%d fixed=%d anon=%d priv=%d prot=%d fd=%d\n",
        load ? "load" : "map", (int)getpid(), len >> 20, addr != NULL,
        !!(flags & MAP_FIXED), !!(flags & MAP_ANONYMOUS),
        !!(flags & MAP_PRIVATE), prot, fd);
    int f = (int)syscall(SYS_openat, AT_FDCWD, path,
                         O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    if (f >= 0) {
        syscall(SYS_write, f, line, (size_t)n);
        syscall(SYS_close, f);
    }
    errno = saved;
}
__attribute__((constructor)) static void wm_diag_load(void) {
    wm_diag(1, NULL, 0, 0, 0, -1);
}

'''
    head = b"void *mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {\n"
    assert t.count(head) == 1, "mmap anchor not found"
    t = t.replace(head, diag + head + b"    wm_diag(0, addr, len, prot, flags, fd);\n")
    p.write_bytes(t)
PY

# Experiment: back every 16 MB..2 GB anonymous mapping (hinted and fixed too)
# with a sparse page file, so the kernel can drop those pages from RAM.
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
t = p.read_bytes()
if b"wm_pf_try" not in t:
    code = rb'''#if defined(__ANDROID__) || defined(WM_PF_TEST)
#include <sys/syscall.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#ifndef MADV_REMOVE
#define MADV_REMOVE 9
#endif
#define WM_PF_RANGES 16384
#define WM_PF_SPAN (256ull << 30)   /* sparse: offsets cost no disk */
static struct { uintptr_t lo, hi; } wm_pf_range[WM_PF_RANGES];
static _Atomic int wm_pf_count;
static _Atomic uint64_t wm_pf_used;   /* next free offset, never reused */
static int wm_pf_file = -1, wm_pf_owner;

static void *wm_pf_try(void *addr, size_t len, int prot, int flags, int fd) {
    if (fd != -1 || !(flags & MAP_PRIVATE) || !(flags & MAP_ANONYMOUS)) return MAP_FAILED;
    if (len < (16u << 20) || len > (2ull << 30) || (prot & PROT_EXEC)) return MAP_FAILED;
    if (flags & (MAP_GROWSDOWN | MAP_STACK | MAP_HUGETLB)) return MAP_FAILED;
    const char *on = getenv("WINLATOR_MEM_PAGEFILE");
    const char *dir = getenv("WINLATOR_MEM_PAGEFILE_DIR");
    const char *mb = getenv("WINLATOR_MEM_PAGEFILE_MB");
    if (!on || on[0] != '1' || !dir) return MAP_FAILED;
    uint64_t cap = (mb ? strtoull(mb, NULL, 10) : 4096) << 20;
    size_t size = (len + 65535) & ~(size_t)65535;
    int saved = errno;
    if (wm_pf_owner != (int)getpid()) {   /* a forked child needs its own file */
        char path[640];
        snprintf(path, sizeof path, "%s/pf-%d", dir, (int)getpid());
        int f = (int)syscall(SYS_openat, AT_FDCWD, path,
                             O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
        if (f < 0) { errno = saved; return MAP_FAILED; }
        unlink(path);
        if (ftruncate(f, (off_t)WM_PF_SPAN) != 0) { close(f); errno = saved; return MAP_FAILED; }
        wm_pf_file = f;
        wm_pf_owner = (int)getpid();
        atomic_store(&wm_pf_used, 0);
    }
    /* Wine reserves far more than it touches: limit real disk blocks, not reservations. */
    struct stat st;
    struct statvfs vfs;
    if (fstat(wm_pf_file, &st) != 0 || (uint64_t)st.st_blocks * 512 >= cap ||
        fstatvfs(wm_pf_file, &vfs) != 0 ||
        (uint64_t)vfs.f_bavail * vfs.f_frsize < (2ull << 30)) { errno = saved; return MAP_FAILED; }
    uint64_t off = atomic_fetch_add(&wm_pf_used, size);
    int slot = atomic_fetch_add(&wm_pf_count, 1);
    if (off + size > WM_PF_SPAN || slot >= WM_PF_RANGES) { errno = saved; return MAP_FAILED; }
    void *p = (void *)syscall(SYS_mmap, addr, len, prot,
                              (flags & ~(MAP_PRIVATE | MAP_ANONYMOUS)) | MAP_SHARED,
                              wm_pf_file, (off_t)off);
    if (p == MAP_FAILED) { errno = saved; return MAP_FAILED; }
    wm_pf_range[slot].lo = (uintptr_t)p;
    wm_pf_range[slot].hi = (uintptr_t)p + len;
    wm_diag(0, p, len, prot, MAP_SHARED, wm_pf_file);
    errno = saved;
    return p;
}

/* A file mapping keeps its data after DONTNEED; punch a hole so it reads zero. */
static int wm_pf_advise(void *addr, size_t len, int advice) {
    if (advice != MADV_DONTNEED && advice != 8 /* MADV_FREE */) return 0;
    uintptr_t a = (uintptr_t)addr;
    int n = atomic_load(&wm_pf_count);
    for (int i = 0; i < n && i < WM_PF_RANGES; i++)
        if (a >= wm_pf_range[i].lo && a + len <= wm_pf_range[i].hi) {
            int saved = errno;
            if (syscall(SYS_madvise, addr, len, MADV_REMOVE) == 0) return 1;
            errno = saved;
        }
    return 0;
}
#else
static void *wm_pf_try(void *a, size_t l, int p, int f, int d) {
    (void)a; (void)l; (void)p; (void)f; (void)d; return MAP_FAILED;
}
static int wm_pf_advise(void *a, size_t l, int v) { (void)a; (void)l; (void)v; return 0; }
#endif

'''
    head = b"void *mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {\n"
    assert t.count(head) == 1, "mmap anchor not found"
    t = t.replace(head, code + head +
                  b"    void *pf = wm_pf_try(addr, len, prot, flags, fd);\n"
                  b"    if (pf != MAP_FAILED) return pf;\n")
    head = b"int madvise(void *addr, size_t len, int advice) {\n"
    assert t.count(head) == 1, "madvise anchor not found"
    t = t.replace(head, head + b"    if (wm_pf_advise(addr, len, advice)) return 0;\n")
    p.write_bytes(t)
PY
