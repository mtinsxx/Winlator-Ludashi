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

# Core coverage of Wine reservations (private page file, per committed chunk).
# Off by default. Set WINLATOR_MEM_RESERVE=1 to use it instead of the MAP_SHARED experiment.
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
t = p.read_bytes().decode()
def sub(old, new):
    global t
    assert t.count(old) == 1, "anchor not found: " + old
    t = t.replace(old, new)
if "wm_rv_mmap" not in t:
    # only one mechanism at a time
    sub('    const char *on = getenv("WINLATOR_MEM_PAGEFILE");\n',
        '    const char *rv = getenv("WINLATOR_MEM_RESERVE");\n'
        '    if (rv && rv[0] == \'1\') return MAP_FAILED;\n'
        '    const char *on = getenv("WINLATOR_MEM_PAGEFILE");\n')
    code = r'''/* ---- hinted PROT_NONE reservations: manage chunks as they are committed ---- */
#define CS_USED (1u << 22)        /* may hold data outside the file: never adopt */
#define WM_RV_MAX 512
static struct { uint8_t *base; size_t size; int map; } g_rv[WM_RV_MAX];
static _Atomic int g_nrv;
static int rv_on(void) {
    const char *e = getenv("WINLATOR_MEM_RESERVE");
    return e && e[0] == '1' && cfg_pagefile;
}
static void wm_ensure_runtime(void);
static void return_chunk_reserve(WmMap *m, uint32_t i);
static int restore_guest_prot(WmMap *m, uint32_t i, uint32_t lo, uint32_t hi);

static void rv_add(uint8_t *base, size_t size) {
    pthread_mutex_lock(&g_lock);
    int n = atomic_load(&g_nrv), k = 0;
    while (k < n && g_rv[k].size) k++;
    if (k < WM_RV_MAX) {
        g_rv[k].base = base; g_rv[k].size = size; g_rv[k].map = -1;
        if (k == n) atomic_store(&g_nrv, n + 1);
    }
    pthread_mutex_unlock(&g_lock);
}

/* g_lock held.  One WmMap per reservation, created on its first commit. */
static WmMap *rv_map_locked(int k) {
    if (g_rv[k].map >= 0) return &g_maps[g_rv[k].map];
    uint8_t *base = g_rv[k].base;
    size_t size = g_rv[k].size;
    int slot = atomic_load(&g_nmaps);
    if (slot >= WM_MAX_MAPS) return NULL;
    for (int j = 0; j < slot; j++)
        if (atomic_load(&g_maps[j].live) && g_maps[j].base < base + size &&
            g_maps[j].base + g_maps[j].size > base)
            return NULL;                    /* never two maps over one range */
    int fd = pagefile_open_locked();
    if (fd < 0) return NULL;
    uint32_t nch = (uint32_t)((size + cfg_chunk - 1) / cfg_chunk);
    int64_t span = (int64_t)nch * (int64_t)(cfg_chunk + WM_GAP);
    if (ftruncate(fd, g_pf_next + span) != 0) return NULL;
    size_t meta = ((size_t)nch * 4 + 4095) & ~(size_t)4095;
    uint8_t *mem = raw_mmap(NULL, meta * 6, PROT_READ | PROT_WRITE,
                            MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (mem == MAP_FAILED) return NULL;
    WmMap *m = &g_maps[slot];
    memset(m, 0, sizeof *m);
    m->base = base; m->size = size; m->nch = nch;
    m->pagefile = 1; m->fd = fd; m->foff = g_pf_next;
    m->state = (void *)mem;
    m->last_write = (void *)(mem + meta);
    m->guest_prot = mem + meta * 2;
    m->live_lo = (void *)(mem + meta * 3);
    m->live_hi = (void *)(mem + meta * 4);
    for (uint32_t i = 0; i < nch; i++) atomic_store(&m->state[i], CS_DEAD);
    g_pf_next += span;
    atomic_store_explicit(&m->live, 1, memory_order_release);
    atomic_store_explicit(&g_nmaps, slot + 1, memory_order_release);
    atomic_fetch_add(&st_maps, 1);
    g_rv[k].map = slot;
    wm_log("reservation: first commit in %zu MB at %p", size >> 20, (void *)base);
    return m;
}

static int rv_find_locked(uint8_t *a) {
    for (int k = 0; k < atomic_load(&g_nrv); k++)
        if (g_rv[k].size && a >= g_rv[k].base && a < g_rv[k].base + g_rv[k].size)
            return k;
    return -1;
}

/* Before a writable mprotect: back every whole, never-used chunk it covers. */
static void rv_commit(uint8_t *a, size_t len, int prot) {
    if (!(prot & PROT_WRITE) || !len || !atomic_load(&g_nrv)) return;
    pthread_mutex_lock(&g_lock);
    int k = rv_find_locked(a);
    WmMap *m = k >= 0 ? rv_map_locked(k) : NULL;
    if (m && !m->inherited) {
        uint8_t *e = a + len;
        if (e > m->base + m->size) e = m->base + m->size;
        uint32_t i0 = (uint32_t)((size_t)(a - m->base) / cfg_chunk);
        uint32_t i1 = (uint32_t)((size_t)(e - 1 - m->base) / cfg_chunk);
        uint64_t limit = cfg_pagefile_mb << 20;
        for (uint32_t i = i0; i <= i1 && i < m->nch; i++) {
            _Atomic uint32_t *c = &m->state[i];
            uint32_t v = chunk_lock(c);
            uint8_t *cb = chunk_base(m, i);
            size_t cl = chunk_len(m, i);
            uint64_t used = atomic_load(&g_pf_reserved);
            if ((v & CS_DEAD) && !(v & CS_USED) && prot == (PROT_READ | PROT_WRITE) &&
                a <= cb && e >= cb + cl && used + cl <= limit && used + cl <= g_pf_room &&
                raw_mmap(cb, cl, PROT_READ, MAP_PRIVATE | MAP_FIXED | MAP_NORESERVE,
                         m->fd, (off_t)chunk_off(m, i)) != MAP_FAILED) {
                m->guest_prot[i] = (uint8_t)prot;
                m->live_lo[i] = 0;
                m->live_hi[i] = (uint32_t)cl;
                atomic_store(&m->last_write[i], atomic_load(&g_tick));
                atomic_fetch_add(&g_pf_reserved, cl);
                chunk_unlock(c, CS_AGED | CS_USED, CS_DEAD);
            } else {
                chunk_unlock(c, CS_USED, 0);
            }
        }
    }
    pthread_mutex_unlock(&g_lock);
}

/* A MAP_FIXED mapping replaced [a, a+len): those chunks leave management. */
static void rv_replaced(uint8_t *a, size_t len, int fresh_none) {
    if (!atomic_load(&g_nrv)) return;
    uint8_t *e = a + len;
    pthread_mutex_lock(&g_lock);
    for (int n = 0; n < atomic_load(&g_nrv); n++) {
        if (!g_rv[n].size || g_rv[n].map < 0) continue;
        WmMap *m = &g_maps[g_rv[n].map];
        if (e <= m->base || a >= m->base + m->size) continue;
        uint8_t *lo = a > m->base ? a : m->base;
        uint8_t *hi = e < m->base + m->size ? e : m->base + m->size;
        for (uint32_t i = (uint32_t)((size_t)(lo - m->base) / cfg_chunk);
             i < m->nch && chunk_base(m, i) < hi; i++) {
            _Atomic uint32_t *c = &m->state[i];
            uint32_t v = chunk_lock(c);
            uint8_t *cb = chunk_base(m, i);
            size_t cl = chunk_len(m, i);
            int whole = lo <= cb && hi >= cb + cl;
            if (!(v & CS_DEAD)) {
                uint32_t xlo = lo > cb ? (uint32_t)(lo - cb) : 0;
                uint32_t xhi = hi < cb + cl ? (uint32_t)(hi - cb) : (uint32_t)cl;
                if (!whole) restore_guest_prot(m, i, xlo, xhi);
                return_chunk_reserve(m, i);
                if (!m->inherited && (v & CS_FILE))
                    fallocate(m->fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE,
                              chunk_off(m, i), (off_t)cl);
                m->live_lo[i] = m->live_hi[i] = 0;
            }
            if (whole && fresh_none)
                chunk_unlock(c, CS_DEAD, CS_USED | CS_AGED | CS_DIRTY | CS_FILE | CS_EVICTED);
            else
                chunk_unlock(c, fresh_none ? CS_DEAD : (CS_DEAD | CS_USED), CS_AGED);
        }
    }
    pthread_mutex_unlock(&g_lock);
}

static void rv_unmapped(uint8_t *a, size_t len) {
    if (!atomic_load(&g_nrv)) return;
    uint8_t *e = a + len;
    pthread_mutex_lock(&g_lock);
    for (int k = 0; k < atomic_load(&g_nrv); k++) {
        uint8_t *b = g_rv[k].base, *be = b + g_rv[k].size;
        if (!g_rv[k].size || e <= b || a >= be) continue;
        if (a <= b && e >= be) {
            if (g_rv[k].map >= 0) atomic_store(&g_maps[g_rv[k].map].live, 0);
        } else if (g_rv[k].map >= 0) {      /* holes are never adopted again */
            WmMap *m = &g_maps[g_rv[k].map];
            uint8_t *lo = a > b ? a : b;
            for (uint32_t i = (uint32_t)((size_t)(lo - b) / cfg_chunk);
                 i < m->nch && chunk_base(m, i) < e; i++)
                atomic_fetch_or(&m->state[i], CS_USED);
            continue;
        }
        g_rv[k].size = 0;                   /* partial unmap before any commit: drop */
    }
    pthread_mutex_unlock(&g_lock);
}

static void *wm_rv_mmap(void *addr, size_t len, int prot, int flags, int fd,
                        off_t off, void *caller) {
    void *p = real_mmap(addr, len, prot, flags, fd, off);
    if (p == MAP_FAILED || !atomic_load(&g_ready) || !rv_on()) return p;
    int anon = (flags & MAP_ANONYMOUS) && (flags & MAP_PRIVATE);
    if (flags & MAP_FIXED) {
        rv_replaced(p, len, anon && prot == PROT_NONE);
    } else if (addr && anon && fd == -1 && prot == PROT_NONE && len >= cfg_min_map &&
               len <= (4ull << 30) && !caller_is_hot(caller)) {
        int saved = errno;
        wm_ensure_runtime();
        rv_add(p, (len + (size_t)g_pagesize - 1) & ~(size_t)(g_pagesize - 1));
        errno = saved;
    }
    return p;
}

'''
    sub("void *mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {\n",
        code + "void *mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {\n")
    sub("    return real_mmap(addr, len, prot, flags, fd, off);\n}\nvoid *mmap64(",
        "    return wm_rv_mmap(addr, len, prot, flags, fd, off, __builtin_return_address(0));\n}\nvoid *mmap64(")
    # unmanaged chunks: apply the protection only to the requested bytes
    sub("        if (raw_mprotect(chunk_base(m, i), chunk_len(m, i), ctx->prot) != 0)\n",
        "        if (!find_map(lo, NULL) && raw_mprotect(lo, (size_t)(hi - lo), ctx->prot) != 0)\n")
    sub("int mprotect(void *addr, size_t len, int prot) {\n",
        "int mprotect(void *addr, size_t len, int prot) {\n"
        "    if (atomic_load(&g_ready) && rv_on()) rv_commit(addr, len, prot);\n")
    sub("int munmap(void *addr, size_t len) {\n", "static int wm_core_munmap(void *addr, size_t len) {\n")
    sub("void *mremap(void *old,",
        "int munmap(void *addr, size_t len) {\n"
        "    int r = wm_core_munmap(addr, len);\n"
        "    if (r == 0 && atomic_load(&g_ready)) rv_unmapped(addr, len);\n"
        "    return r;\n}\n\nvoid *mremap(void *old,")
    p.write_bytes(t.encode())
PY

# Active release: before the low memory killer acts, write page-file pages out
# and drop them from RAM. Starts below WINLATOR_MEM_FREE_MB available (default 1500).
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
t = p.read_bytes().decode()
def sub(old, new):
    global t
    assert t.count(old) == 1, "anchor not found: " + old
    t = t.replace(old, new)
if "wm_rel_thread" not in t:
    code = r'''static _Atomic int wm_rel_owner;

static long wm_avail_mb(void) {
    char b[2048];
    int f = (int)syscall(SYS_openat, AT_FDCWD, "/proc/meminfo", O_RDONLY | O_CLOEXEC);
    if (f < 0) return -1;
    long n = syscall(SYS_read, f, b, sizeof b - 1);
    syscall(SYS_close, f);
    if (n <= 0) return -1;
    b[n] = 0;
    char *q = strstr(b, "MemAvailable:");
    return q ? atol(q + 13) / 1024 : -1;
}

static size_t wm_resident(uintptr_t a, size_t n) {
    unsigned char vec[2048];
    size_t ps = (size_t)sysconf(_SC_PAGESIZE), r = 0;
    if (n / ps > sizeof vec || mincore((void *)a, n, vec) != 0) return 0;
    for (size_t i = 0; i < n / ps; i++) r += vec[i] & 1;
    return r * ps;
}

/* Only msync + PAGEOUT: neither can change the contents of memory. */
static void *wm_rel_thread(void *arg) {
    (void)arg;
    const char *e = getenv("WINLATOR_MEM_FREE_MB");
    const char *dir = getenv("WINLATOR_MEM_STATUS_DIR");
    long target = e ? atol(e) : 1500;
    const size_t step = 4u << 20;
    int range = 0, ticks = 0;
    size_t off = 0, total = 0;
    for (;;) {
        struct timespec ts = {0, 250000000};
        nanosleep(&ts, NULL);
        long avail = wm_avail_mb();
        int n = atomic_load(&wm_pf_count);
        if (n > WM_PF_RANGES) n = WM_PF_RANGES;
        if (avail >= 0 && avail < target && n > 0) {
            size_t want = avail < target / 2 ? (128u << 20) : (48u << 20), done = 0;
            for (int looked = 0; looked < 1024 && done < want; looked++) {
                if (range >= n) range = 0;
                uintptr_t lo = wm_pf_range[range].lo, hi = wm_pf_range[range].hi;
                if (lo + off >= hi) { range++; off = 0; continue; }
                size_t len = hi - lo - off < step ? hi - lo - off : step;
                size_t res = wm_resident(lo + off, len);
                if (res) {
                    msync((void *)(lo + off), len, MS_SYNC);
                    syscall(SYS_madvise, (void *)(lo + off), len, 21 /* MADV_PAGEOUT */);
                    size_t now = wm_resident(lo + off, len);
                    if (res > now) total += res - now;
                    done += res;
                }
                off += len;
            }
        }
        if (dir && ++ticks % 20 == 0) {
            char path[640], line[160];
            snprintf(path, sizeof path, "%s/release.log", dir);
            int len = snprintf(line, sizeof line,
                "pid=%d free_mb=%ld target_mb=%ld ranges=%d released_mb=%zu\n",
                (int)getpid(), avail, target, n, total >> 20);
            int f = (int)syscall(SYS_openat, AT_FDCWD, path,
                                 O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
            if (f >= 0) { syscall(SYS_write, f, line, (size_t)len); syscall(SYS_close, f); }
        }
    }
    return NULL;
}

static void wm_rel_start(void) {
    int me = (int)getpid(), old = atomic_load(&wm_rel_owner);
    if (old == me || !atomic_compare_exchange_strong(&wm_rel_owner, &old, me)) return;
    pthread_t t;
    if (pthread_create(&t, NULL, wm_rel_thread, NULL) == 0) pthread_detach(t);
}

static void *wm_pf_try('''
    sub("static void *wm_pf_try(void *addr, size_t len, int prot, int flags, int fd) {", code + "void *addr, size_t len, int prot, int flags, int fd) {")
    sub("    wm_pf_range[slot].hi = (uintptr_t)p + len;\n",
        "    wm_pf_range[slot].hi = (uintptr_t)p + len;\n    wm_rel_start();\n")
    sub('env_u64("WINLATOR_MEM_LOW_MB", 512)', 'env_u64("WINLATOR_MEM_LOW_MB", rv_on() ? 1500 : 512)')
    p.write_bytes(t.encode())
PY

# Automatic (WINLATOR_MEM_COMPRESS=0 turns it off): when memory is low, also push private
# anonymous memory to zRAM, where Android keeps it compressed in RAM.
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/cpp/winlator/winlator_mem.c")
t = p.read_bytes().decode()
def sub(old, new):
    global t
    assert t.count(old) == 1, "anchor not found: " + old
    t = t.replace(old, new)
if "wm_compress_step" not in t:
    code = r'''/* PAGEOUT only: contents are kept, the kernel just swaps them to zRAM. */
static size_t wm_compress_step(uintptr_t *cursor, size_t budget) {
    FILE *f = fopen("/proc/self/maps", "r");
    if (!f) return 0;
    char line[512];
    size_t done = 0;
    uintptr_t next = 0;
    while (done < budget && fgets(line, sizeof line, f)) {
        unsigned long lo, hi, ino;
        char perm[8], name[256] = "";
        if (sscanf(line, "%lx-%lx %7s %*s %*s %lu %255s", &lo, &hi, perm, &ino, name) < 4)
            continue;
        if (hi <= *cursor || strcmp(perm, "rw-p") || ino || hi - lo < (1ul << 20))
            continue;
        if (name[0] && strncmp(name, "[anon", 5)) continue;   /* no stack, no files */
        uintptr_t a = lo > *cursor ? lo : *cursor;
        size_t len = hi - a < budget - done ? hi - a : budget - done;
        syscall(SYS_madvise, (void *)a, len, 21 /* MADV_PAGEOUT */);
        done += len;
        next = a + len;
    }
    fclose(f);
    *cursor = done >= budget ? next : 0;      /* 0: start over next time */
    return done;
}

static void *wm_rel_thread(void *arg) {'''
    sub("static void *wm_rel_thread(void *arg) {", code)
    sub("    size_t off = 0, total = 0;\n",
        '    size_t off = 0, total = 0, zram = 0;\n'
        '    uintptr_t cursor = 0;\n'
        '    const char *cz = getenv("WINLATOR_MEM_COMPRESS");\n')
    sub("        if (dir && ++ticks % 20 == 0) {\n",
        "        ++ticks;\n"
        "        if (!(cz && cz[0] == '0') && avail >= 0 && avail < target && ticks % 4 == 0)\n"
        "            zram += wm_compress_step(&cursor, (size_t)(avail < target / 2 ? 128 : avail < target * 2 / 3 ? 64 : 32) << 20);\n"
        "        if (dir && ticks % 20 == 0) {\n")
    sub('ranges=%d released_mb=%zu\\n",', 'ranges=%d released_mb=%zu zram_asked_mb=%zu\\n",')
    sub("n, total >> 20);\n", "n, total >> 20, zram >> 20);\n")
    p.write_bytes(t.encode())
PY
