/*
 * Winlator 8 GB memory core v0.2.9 (original implementation for this fork).
 *
 * This is an LD_PRELOAD component for the native host processes Winlator
 * already launches (Box64 / Wine ARM64EC / FEX).  It does not contain or
 * depend on any game code.
 *
 * Two independent mechanisms:
 *
 *  1. Memory budget: large private anonymous mappings are tracked in
 *     chunks.  Under pressure, chunks that have not been written recently
 *     are aged (write-protected so the next write is observed) and then
 *     paged out by the kernel (MADV_PAGEOUT, normally to zRAM on Android).
 *
 *  2. Sparse pagefile: eligible mappings are instead backed, chunk by
 *     chunk, by MAP_PRIVATE mappings of one sparse, immediately-unlinked
 *     file in internal storage.  Dirty aged chunks are written to that
 *     file only under pressure (zero pages are punched out, never
 *     written), their private pages are dropped, and later reads come
 *     back from the file.  Decommit (MADV_DONTNEED) punches holes so a
 *     later read returns zeros, matching Windows decommit semantics.
 *
 * Either mechanism can be enabled without the other.  With both off the
 * library is a pass-through.
 *
 * Deliberate exclusions (hot or unsafe to page this way): executable,
 * shared, fixed-address, grow-down/stack and MAP_POPULATE mappings;
 * mappings below the size threshold; and large mappings whose caller is
 * the C library allocator, the Vulkan/Mesa/wrapper driver stack, or
 * gralloc.  Those stay ordinary memory, which Android compresses into
 * zRAM when cold.
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <time.h>
#include <unistd.h>

#ifndef MAP_FIXED_NOREPLACE
#define MAP_FIXED_NOREPLACE 0x100000
#endif
#ifndef MADV_PAGEOUT
#define MADV_PAGEOUT 21
#endif
#ifndef FALLOC_FL_KEEP_SIZE
#define FALLOC_FL_KEEP_SIZE 0x01
#endif
#ifndef FALLOC_FL_PUNCH_HOLE
#define FALLOC_FL_PUNCH_HOLE 0x02
#endif

#define WM_MAX_MAPS 1024
#define WM_GAP (64u << 10)          /* file gap between chunks: no VMA merge */
#define WM_DEFAULT_CHUNK (1u << 20)
#define WM_DEFAULT_MIN_MAP (16u << 20)

/* chunk state bits (low 16 bits: pin count) */
#define CS_PINS   0xffffu
#define CS_DIRTY  (1u << 16)  /* private pages differ from backing store */
#define CS_AGED   (1u << 17)  /* write-protected by us to observe writes */
#define CS_FILE   (1u << 18)  /* pagefile holds data for this chunk */
#define CS_DEAD   (1u << 19)  /* unmapped / excluded */
#define CS_LOCK   (1u << 20)
#define CS_EVICTED (1u << 21) /* anon chunk paged out; do not repeat */

typedef struct {
    uint8_t *base;
    size_t size;
    uint32_t nch;
    int pagefile;             /* backed by sparse file */
    int inherited;            /* survived fork: never write its file */
    int fd;                   /* pagefile fd for this map (-1: anon) */
    int64_t foff;             /* file offset of chunk 0 */
    _Atomic int live;
    _Atomic uint32_t *state;
    _Atomic uint32_t *last_write; /* manager tick (seconds) */
    uint8_t *guest_prot;      /* PROT_* the guest asked for, per chunk */
    uint32_t *live_lo;        /* live subrange inside chunk (munmap) */
    uint32_t *live_hi;
} WmMap;

/* ---- configuration ---------------------------------------------------- */
static int cfg_budget;              /* WINLATOR_MEM_BUDGET */
static int cfg_pagefile;            /* WINLATOR_MEM_PAGEFILE */
static uint64_t cfg_budget_mb = 6144;
static uint64_t cfg_pagefile_mb = 4096;
static uint64_t cfg_low_mb = 512;
static size_t cfg_min_map = WM_DEFAULT_MIN_MAP;
static size_t cfg_chunk = WM_DEFAULT_CHUNK;
static unsigned cfg_aging_sec = 4;
static uint64_t cfg_evict_mb_s = 64;
static int cfg_force_pressure;      /* tests only */
static int cfg_debug;
static char cfg_pagefile_dir[512];
static char cfg_status_dir[512];
static char cfg_log_path[512];

/* ---- real entry points: raw syscalls, never dlsym ----------------------
   On Android (bionic) calling dlsym from a preload constructor can
   deadlock against the linker lock before main() ever runs (proven on
   device: every LD_PRELOAD run hung, even with both mechanisms off).
   Everything below goes straight to the kernel.  Only sigaction and
   malloc_trim still need libc, and those resolve lazily on a thread
   that starts after the constructor returns. */
static int (*real_sigaction)(int, const struct sigaction *, struct sigaction *);
static int (*real_malloc_trim)(size_t);

/* syscall() already translates kernel errors to -1/errno */
static long sys_ret(long r) { return r; }
static void *real_mmap(void *a, size_t n, int prot, int flags, int fd,
                       off_t off) {
    long r = syscall(SYS_mmap, a, n, prot, flags, fd, off);
    if (r == -1) return MAP_FAILED;
    return (void *)r;
}
static int real_munmap(void *a, size_t n) {
    return (int)sys_ret(syscall(SYS_munmap, a, n));
}
static int real_mprotect(void *a, size_t n, int prot) {
    return (int)sys_ret(syscall(SYS_mprotect, a, n, prot));
}
static int real_madvise(void *a, size_t n, int advice) {
    return (int)sys_ret(syscall(SYS_madvise, a, n, advice));
}
static void *real_mremap(void *old, size_t old_len, size_t new_len,
                         int flags, void *new_addr) {
    long r = syscall(SYS_mremap, old, old_len, new_len, flags, new_addr);
    if (r == -1) return MAP_FAILED;
    return (void *)r;
}
static ssize_t real_read(int fd, void *buf, size_t n) {
    return (ssize_t)sys_ret(syscall(SYS_read, fd, buf, n));
}
static ssize_t real_pread(int fd, void *buf, size_t n, off_t off) {
#ifdef SYS_pread64
    return (ssize_t)sys_ret(syscall(SYS_pread64, fd, buf, n, off));
#else
    return (ssize_t)sys_ret(syscall(SYS_pread, fd, buf, n, off));
#endif
}
static ssize_t real_readv(int fd, const struct iovec *iov, int cnt) {
    return (ssize_t)sys_ret(syscall(SYS_readv, fd, iov, cnt));
}
static ssize_t real_preadv(int fd, const struct iovec *iov, int cnt,
                           off_t off) {
#ifdef SYS_preadv
    return (ssize_t)sys_ret(syscall(SYS_preadv, fd, iov, cnt, off, 0));
#else
    (void)fd; (void)iov; (void)cnt; (void)off;
    errno = ENOSYS; return -1;
#endif
}
static ssize_t real_recv(int fd, void *buf, size_t n, int flags) {
    return (ssize_t)sys_ret(syscall(SYS_recvfrom, fd, buf, n, flags,
                                    NULL, NULL));
}
static ssize_t real_recvfrom(int fd, void *buf, size_t n, int flags,
                             void *sa, void *sl) {
    return (ssize_t)sys_ret(syscall(SYS_recvfrom, fd, buf, n, flags,
                                    sa, sl));
}
static ssize_t real_recvmsg(int fd, struct msghdr *msg, int flags) {
    return (ssize_t)sys_ret(syscall(SYS_recvmsg, fd, msg, flags));
}

static _Atomic int g_ready;
static long g_pagesize = 4096;
static _Atomic uint32_t g_tick = 1;
static _Atomic unsigned long long st_faults, st_aged, st_evicted_bytes,
    st_evicted_chunks, st_pins, st_maps, st_rejected,
    st_pageout_verified_bytes;
static WmMap g_maps[WM_MAX_MAPS];
static _Atomic int g_nmaps;
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static int g_pf_fd = -2;            /* -2 untried, -1 unavailable */
static int64_t g_pf_next;
static _Atomic uint64_t g_pf_reserved; /* worst-case committed */
static uint64_t g_pf_room;
static int g_manager_started;

static void wm_log(const char *fmt, ...) {
    if (!cfg_debug && !cfg_log_path[0]) return;
    char buf[1024];
    va_list args;
    va_start(args, fmt);
    vsnprintf(buf, sizeof buf, fmt, args);
    va_end(args);
    if (cfg_log_path[0]) {
        int fd = open(cfg_log_path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
        if (fd >= 0) {
            char line[1200];
            int n = snprintf(line, sizeof line, "[winlator-mem %d] %s\n", (int)getpid(), buf);
            if (n > 0) { ssize_t r = write(fd, line, (size_t)n); (void)r; }
            close(fd);
        }
    }
    if (cfg_debug) {
        char line[1200];
        int n = snprintf(line, sizeof line, "[winlator-mem %d] %s\n",
                         (int)getpid(), buf);
        if (n > 0) { ssize_t r = write(2, line, (size_t)n); (void)r; }
    }
}

static uint64_t env_u64(const char *name, uint64_t dflt) {
    const char *e = getenv(name);
    if (!e || !*e) return dflt;
    char *end = NULL;
    unsigned long long v = strtoull(e, &end, 10);
    return end != e ? (uint64_t)v : dflt;
}
static int env_flag(const char *name, int dflt) {
    const char *e = getenv(name);
    if (!e || !*e) return dflt;
    return !(e[0] == '0' && e[1] == 0);
}
static void env_str(const char *name, char *dst, size_t cap) {
    const char *e = getenv(name);
    if (e) snprintf(dst, cap, "%s", e);
}

static void *raw_mmap(void *a, size_t n, int prot, int flags, int fd, off_t off) {
    return real_mmap(a, n, prot, flags, fd, off);
}
static int raw_munmap(void *a, size_t n) { return real_munmap(a, n); }
static int raw_mprotect(void *a, size_t n, int prot) {
    return real_mprotect(a, n, prot);
}
static int raw_madvise(void *a, size_t n, int advice) {
    return real_madvise(a, n, advice);
}

static size_t chunk_len(const WmMap *m, uint32_t i) {
    size_t off = (size_t)i * cfg_chunk;
    size_t left = m->size - off;
    return left < cfg_chunk ? left : cfg_chunk;
}
static uint8_t *chunk_base(const WmMap *m, uint32_t i) {
    return m->base + (size_t)i * cfg_chunk;
}
static int64_t chunk_off(const WmMap *m, uint32_t i) {
    return m->foff + (int64_t)i * (int64_t)(cfg_chunk + WM_GAP);
}

/* Live subrange of a chunk after partial munmap.  Every operation
   that touches memory (open, age, evict, drop) must stay inside it:
   touching the unmapped part would fault in the manager or fail the
   mprotect that reopens an aged chunk. */
static uint8_t *chunk_live_base(const WmMap *m, uint32_t i) {
    return chunk_base(m, i) + (m->live_lo ? m->live_lo[i] : 0);
}
static size_t chunk_live_len(const WmMap *m, uint32_t i) {
    if (!m->live_lo) return chunk_len(m, i);
    return m->live_hi[i] > m->live_lo[i]
               ? (size_t)(m->live_hi[i] - m->live_lo[i])
               : 0;
}

static WmMap *find_map(const uint8_t *a, uint32_t *ci) {
    int n = atomic_load_explicit(&g_nmaps, memory_order_acquire);
    for (int k = 0; k < n; k++) {
        WmMap *m = &g_maps[k];
        if (atomic_load_explicit(&m->live, memory_order_acquire) &&
            a >= m->base && a < m->base + m->size) {
            uint32_t i = (uint32_t)((size_t)(a - m->base) / cfg_chunk);
            uint32_t off = (uint32_t)((size_t)(a - m->base) -
                                      (size_t)i * cfg_chunk);
            uint32_t st = atomic_load_explicit(&m->state[i],
                                               memory_order_relaxed);
            if (st & CS_DEAD) continue;
            if (m->live_lo && (off < m->live_lo[i] || off >= m->live_hi[i]))
                continue;
            if (ci) *ci = i;
            return m;
        }
    }
    return NULL;
}

/* Pure atomic spin: safe to take from the SIGSEGV handler (no
   nanosleep, no mutex, no allocation).  Holders never touch the chunk
   contents in a way that can fault on themselves while holding it:
   eviction reads aged (readable) chunks, pinning opens before the
   syscall, and protection changes do not dereference the memory. */
static uint32_t chunk_lock(_Atomic uint32_t *c) {
    for (;;) {
        uint32_t v = atomic_load_explicit(c, memory_order_relaxed);
        if (!(v & CS_LOCK) &&
            atomic_compare_exchange_weak_explicit(c, &v, v | CS_LOCK,
                                                  memory_order_acquire,
                                                  memory_order_relaxed))
            return v;
#if defined(__aarch64__)
        __asm__ volatile("yield" ::: "memory");
#elif defined(__x86_64__)
        __asm__ volatile("pause" ::: "memory");
#endif
    }
}
static void chunk_unlock(_Atomic uint32_t *c, uint32_t set, uint32_t clr) {
    if (set) atomic_fetch_or_explicit(c, set, memory_order_relaxed);
    atomic_fetch_and_explicit(c, ~(clr | CS_LOCK), memory_order_release);
}

/* Make an aged chunk writable again.  Caller holds the chunk lock.
   v is the state without CS_LOCK.  Returns 1 on success. */
static int chunk_open_locked(WmMap *m, uint32_t i, uint32_t v) {
    if (!(v & CS_AGED)) return 1;
    if (chunk_live_len(m, i) &&
        raw_mprotect(chunk_live_base(m, i), chunk_live_len(m, i),
                     PROT_READ | PROT_WRITE) != 0)
        return 0;
    atomic_store_explicit(&m->last_write[i],
                          atomic_load_explicit(&g_tick, memory_order_relaxed),
                          memory_order_relaxed);
    return 1;
}

typedef void (*ChunkFn)(WmMap *m, uint32_t i, uint8_t *lo, uint8_t *hi,
                        void *ctx);
/* Apply fn to every managed chunk overlapping [p,p+n), walking map
   intervals in address order.  (Walking address-by-address from p
   would skip live chunks when p falls in a dead gap left by a
   partial munmap, leaking metadata and committed pagefile bytes.) */
static int each_chunk(void *p, size_t n, ChunkFn fn, void *ctx) {
    if (!p || !n) return 0;
    uint8_t *a = (uint8_t *)p, *e = a + n;
    int nm = atomic_load_explicit(&g_nmaps, memory_order_acquire);
    WmMap *hit[WM_MAX_MAPS];
    int nh = 0;
    for (int k = 0; k < nm; k++) {
        WmMap *m = &g_maps[k];
        if (atomic_load_explicit(&m->live, memory_order_acquire) &&
            m->base < e && m->base + m->size > a)
            hit[nh++] = m;
    }
    for (int i = 1; i < nh; i++) {
        WmMap *t = hit[i];
        int j = i - 1;
        while (j >= 0 && hit[j]->base > t->base) { hit[j + 1] = hit[j]; j--; }
        hit[j + 1] = t;
    }
    int any = 0;
    for (int k = 0; k < nh; k++) {
        WmMap *m = hit[k];
        uint8_t *lo = a > m->base ? a : m->base;
        uint8_t *hi = e < m->base + m->size ? e : m->base + m->size;
        uint32_t i0 = (uint32_t)((size_t)(lo - m->base) / cfg_chunk);
        uint32_t i1 = (uint32_t)((size_t)(hi - 1 - m->base) / cfg_chunk);
        for (uint32_t i = i0; i <= i1 && i < m->nch; i++) {
            uint8_t *cb = chunk_base(m, i);
            uint8_t *ce = cb + chunk_len(m, i);
            fn(m, i, lo > cb ? lo : cb, hi < ce ? hi : ce, ctx);
            any = 1;
        }
    }
    return any;
}

/* ---- SIGSEGV: reopen aged chunks, chain everything else --------------- */
static struct sigaction g_guest_segv;
static _Atomic int g_guest_segv_set;

static int handle_fault(void *addr) {
    uint32_t i;
    WmMap *m = find_map((const uint8_t *)addr, &i);
    if (!m) return 0;
    _Atomic uint32_t *c = &m->state[i];
    uint32_t v = chunk_lock(c);
    if ((v & CS_DEAD) || !(v & CS_AGED) ||
        m->guest_prot[i] != (PROT_READ | PROT_WRITE)) {
        chunk_unlock(c, 0, 0);
        return 0;
    }
    if (!chunk_open_locked(m, i, v)) {
        chunk_unlock(c, 0, 0);
        return 0;
    }
    chunk_unlock(c, CS_DIRTY, CS_AGED | CS_EVICTED);
    atomic_fetch_add_explicit(&st_faults, 1, memory_order_relaxed);
    return 1;
}

static void wm_segv_handler(int sig, siginfo_t *info, void *uctx) {
    if (info && info->si_code == SEGV_ACCERR && handle_fault(info->si_addr))
        return;
    if (atomic_load_explicit(&g_guest_segv_set, memory_order_acquire)) {
        struct sigaction g = g_guest_segv;
        if (g.sa_flags & SA_RESETHAND) {
            struct sigaction dfl;
            memset(&dfl, 0, sizeof dfl);
            dfl.sa_handler = SIG_DFL;
            sigemptyset(&dfl.sa_mask);
            g_guest_segv = dfl;
        }
        if (g.sa_flags & SA_SIGINFO) {
            if (g.sa_sigaction) { g.sa_sigaction(sig, info, uctx); return; }
        } else if (g.sa_handler == SIG_IGN) {
            return;
        } else if (g.sa_handler && g.sa_handler != SIG_DFL) {
            g.sa_handler(sig);
            return;
        }
    }
    /* default action: restore and re-raise so the crash is real */
    struct sigaction dfl;
    memset(&dfl, 0, sizeof dfl);
    dfl.sa_handler = SIG_DFL;
    sigemptyset(&dfl.sa_mask);
    if (real_sigaction) real_sigaction(SIGSEGV, &dfl, NULL);
    raise(SIGSEGV);
}

int sigaction(int signum, const struct sigaction *act, struct sigaction *oldact) {
    if (!real_sigaction) {
        real_sigaction = dlsym(RTLD_NEXT, "sigaction");
        if (!real_sigaction) { errno = ENOSYS; return -1; }
    }
    if (signum != SIGSEGV || !atomic_load(&g_ready) ||
        !(cfg_budget || cfg_pagefile))
        return real_sigaction(signum, act, oldact);
    if (oldact) {
        if (atomic_load(&g_guest_segv_set)) *oldact = g_guest_segv;
        else real_sigaction(signum, NULL, oldact);
    }
    if (act) {
        if ((act->sa_flags & SA_SIGINFO) &&
            act->sa_sigaction == wm_segv_handler)
            return 0; /* restoring our own handler: no change */
        g_guest_segv = *act;
        atomic_store_explicit(&g_guest_segv_set, 1, memory_order_release);
        struct sigaction ours;
        memset(&ours, 0, sizeof ours);
        ours.sa_sigaction = wm_segv_handler;
        ours.sa_flags = SA_SIGINFO | (act->sa_flags & SA_ONSTACK);
        ours.sa_mask = act->sa_mask;
        sigaddset(&ours.sa_mask, SIGSEGV);
        return real_sigaction(signum, &ours, NULL);
    }
    return 0;
}

sighandler_t signal(int signum, sighandler_t handler) {
    struct sigaction act, old;
    memset(&act, 0, sizeof act);
    act.sa_handler = handler;
    sigemptyset(&act.sa_mask);
    if (sigaction(signum, &act, &old) != 0) return SIG_ERR;
    return (old.sa_flags & SA_SIGINFO) ? SIG_DFL : old.sa_handler;
}

/* ---- pinning ranges a syscall is about to write into ------------------ */
/* Ownership is explicit: pin_collect records every chunk it actually
   pinned, and pin_release decrements exactly those, so concurrent
   operations can never release each other's pins. */
typedef struct { WmMap *m; uint32_t i; } PinEntry;
typedef struct { PinEntry *e; size_t n, cap; } PinSet;

static void pin_chunk_fn(WmMap *m, uint32_t i, uint8_t *lo, uint8_t *hi,
                         void *ctx) {
    (void)lo; (void)hi;
    PinSet *ps = ctx;
    _Atomic uint32_t *c = &m->state[i];
    uint32_t v = chunk_lock(c);
    if (!(v & CS_DEAD) && chunk_live_len(m, i) &&
        (v & CS_PINS) != CS_PINS && chunk_open_locked(m, i, v) &&
        ps->n < ps->cap) {
        atomic_fetch_add_explicit(c, 1, memory_order_relaxed);
        chunk_unlock(c, (v & CS_AGED) ? CS_DIRTY : 0, CS_AGED | CS_EVICTED);
        ps->e[ps->n].m = m;
        ps->e[ps->n].i = i;
        ps->n++;
        atomic_fetch_add_explicit(&st_pins, 1, memory_order_relaxed);
    } else {
        chunk_unlock(c, 0, 0);
    }
}
static void pin_collect(PinSet *ps, void *p, size_t n) {
    if (!p || !n || !(cfg_budget || cfg_pagefile)) return;
    size_t need = ps->n + n / cfg_chunk + 2;
    if (need > ps->cap) {
        PinEntry *t = realloc(ps->e, need * sizeof *t);
        if (!t) return; /* cannot pin safely: leave memory as-is */
        ps->e = t; ps->cap = need;
    }
    each_chunk(p, n, pin_chunk_fn, ps);
}
static void pin_release(PinSet *ps) {
    for (size_t k = 0; k < ps->n; k++) {
        _Atomic uint32_t *c = &ps->e[k].m->state[ps->e[k].i];
        uint32_t v = atomic_load_explicit(c, memory_order_relaxed);
        while (v & CS_PINS) {
            if (atomic_compare_exchange_weak_explicit(
                    c, &v, v - 1, memory_order_release,
                    memory_order_relaxed))
                break;
        }
    }
    free(ps->e);
    ps->e = NULL; ps->n = ps->cap = 0;
}

#define PIN_WRAP(name, decl, call, buf, len)                                   \
    decl {                                                                     \
        PinSet ps = {0};                                                       \
        pin_collect(&ps, (void *)(buf), (len));                                \
        ssize_t r = call;                                                      \
        pin_release(&ps);                                                      \
        return r;                                                              \
    }

PIN_WRAP(read, ssize_t read(int fd, void *buf, size_t n),
         real_read(fd, buf, n), buf, n)
PIN_WRAP(pread, ssize_t pread(int fd, void *buf, size_t n, off_t off),
         real_pread(fd, buf, n, off), buf, n)
PIN_WRAP(recv, ssize_t recv(int fd, void *buf, size_t n, int flags),
         real_recv(fd, buf, n, flags), buf, n)
PIN_WRAP(recvfrom,
         ssize_t recvfrom(int fd, void *buf, size_t n, int flags,
                          struct sockaddr *sa, socklen_t *sl),
         real_recvfrom(fd, buf, n, flags, sa, sl), buf, n)

ssize_t readv(int fd, const struct iovec *iov, int cnt) {
    PinSet ps = {0};
    for (int k = 0; k < cnt; k++) pin_collect(&ps, iov[k].iov_base, iov[k].iov_len);
    ssize_t r = real_readv(fd, iov, cnt);
    pin_release(&ps);
    return r;
}
ssize_t preadv(int fd, const struct iovec *iov, int cnt, off_t off) {
    PinSet ps = {0};
    for (int k = 0; k < cnt; k++) pin_collect(&ps, iov[k].iov_base, iov[k].iov_len);
    ssize_t r = real_preadv(fd, iov, cnt, off);
    pin_release(&ps);
    return r;
}
ssize_t recvmsg(int fd, struct msghdr *msg, int flags) {
    PinSet ps = {0};
    if (msg)
        for (size_t k = 0; k < msg->msg_iovlen; k++)
            pin_collect(&ps, msg->msg_iov[k].iov_base, msg->msg_iov[k].iov_len);
    ssize_t r = real_recvmsg(fd, msg, flags);
    pin_release(&ps);
    return r;
}

/* ---- sparse pagefile --------------------------------------------------- */
/* Caller holds g_lock.  Returns fd or -1. */
static int pagefile_open_locked(void) {
    if (g_pf_fd != -2) return g_pf_fd;
    g_pf_fd = -1;
    if (!cfg_pagefile || !cfg_pagefile_dir[0]) return -1;
    struct statfs sf;
    uint64_t freeb = statfs(cfg_pagefile_dir, &sf) == 0
                         ? (uint64_t)sf.f_bavail * (uint64_t)sf.f_bsize
                         : 0;
    uint64_t room = freeb > (1ull << 30) ? freeb - (1ull << 30) : 0;
    if (room < cfg_min_map) {
        wm_log("pagefile: not enough free space in %s; disabled",
               cfg_pagefile_dir);
        return -1;
    }
    g_pf_room = room;
    char path[640];
    snprintf(path, sizeof path, "%s/winlator-pagefile.%d",
             cfg_pagefile_dir, (int)getpid());
    int fd = open(path, O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0) {
        wm_log("pagefile: cannot create in %s (errno %d)", cfg_pagefile_dir,
               errno);
        return -1;
    }
    unlink(path); /* disappears with the process, even if killed */
    if (ftruncate(fd, 1 << 20) != 0 ||
        fallocate(fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, 0,
                  1 << 20) != 0) {
        wm_log("pagefile: %s cannot punch holes (errno %d); disabled",
               cfg_pagefile_dir, errno);
        close(fd);
        return -1;
    }
    g_pf_fd = fd;
    g_pf_next = 0;
    atomic_store(&g_pf_reserved, 0);
    wm_log("pagefile: on, up to %llu MB on disk, mappings >= %zu MB",
           (unsigned long long)cfg_pagefile_mb, cfg_min_map >> 20);
    return fd;
}

/* ---- mapping eligibility ---------------------------------------------- */
static int caller_is_hot(void *ret) {
    Dl_info info;
    if (!ret || !dladdr(ret, &info) || !info.dli_fname) return 0;
    const char *f = info.dli_fname;
    static const char *hot[] = {
        "libc.so", "libscudo", "libvulkan", "libVkLayer", "mesa",
        "libGLES", "libEGL", "gralloc", "wrapper", "adreno", "xclipse",
        "libmali", "libPVR", NULL
    };
    for (int i = 0; hot[i]; i++)
        if (strcasestr(f, hot[i])) return 1;
    return 0;
}

static int eligible(void *addr, size_t len, int prot, int flags, int fd,
                    void *caller) {
    if (!(cfg_budget || cfg_pagefile)) return 0;
    if (addr != NULL || fd != -1) return 0;
    if (len < cfg_min_map || len > (4ull << 30)) return 0;
    if (!(flags & MAP_PRIVATE) || !(flags & MAP_ANONYMOUS)) return 0;
    if (flags & (MAP_SHARED | MAP_FIXED | MAP_FIXED_NOREPLACE |
                 MAP_GROWSDOWN | MAP_POPULATE))
        return 0;
#ifdef MAP_STACK
    if (flags & MAP_STACK) return 0;
#endif
    if (prot & PROT_EXEC) return 0;
    if (prot & ~(PROT_READ | PROT_WRITE)) return 0;
    if (caller_is_hot(caller)) return 0;
    return 1;
}

/* Build a managed mapping.  Returns base or MAP_FAILED (errno set).
   On any failure the caller falls back to a plain anonymous mapping:
   memory management must never make an allocation fail that would
   otherwise have succeeded. */
static void *managed_mmap(size_t len, int prot, int flags) {
    size_t size = (len + (size_t)g_pagesize - 1) &
                  ~(size_t)(g_pagesize - 1);
    uint32_t nch = (uint32_t)((size + cfg_chunk - 1) / cfg_chunk);

    pthread_mutex_lock(&g_lock);
    int slot = atomic_load_explicit(&g_nmaps, memory_order_relaxed);
    if (slot >= WM_MAX_MAPS) {
        pthread_mutex_unlock(&g_lock);
        return MAP_FAILED;
    }

    int use_pf = 0, fd = -1;
    int64_t foff = -1;
    if (cfg_pagefile) {
        fd = pagefile_open_locked();
        if (fd >= 0) {
            /* Worst-case accounting: a backed mapping can eventually
               write every byte, so admission reserves its full size
               against the limit.  Disk use can therefore never exceed
               WINLATOR_MEM_PAGEFILE_MB, whatever the game writes. */
            uint64_t limit = cfg_pagefile_mb << 20;
            uint64_t committed = atomic_load(&g_pf_reserved);
            if (committed + size <= limit &&
                committed + size <= g_pf_room) {
                use_pf = 1;
                foff = g_pf_next;
            } else {
                wm_log("pagefile: %zu MB mapping left anonymous "
                       "(%llu MB committed of %llu MB)",
                       size >> 20,
                       (unsigned long long)(committed >> 20),
                       (unsigned long long)cfg_pagefile_mb);
            }
        }
    }

    /* reserve the VA range first so chunk mappings land contiguously */
    uint8_t *base = raw_mmap(NULL, size, PROT_NONE,
                             MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE,
                             -1, 0);
    if (base == MAP_FAILED) {
        pthread_mutex_unlock(&g_lock);
        return MAP_FAILED;
    }

    size_t meta = ((size_t)nch * 4 + 4095) & ~(size_t)4095;
    _Atomic uint32_t *state = raw_mmap(NULL, meta, PROT_READ | PROT_WRITE,
                                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    _Atomic uint32_t *lastw = raw_mmap(NULL, meta, PROT_READ | PROT_WRITE,
                                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    uint8_t *gprot = raw_mmap(NULL, meta, PROT_READ | PROT_WRITE,
                              MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    uint32_t *live_lo = raw_mmap(NULL, meta, PROT_READ | PROT_WRITE,
                                 MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    uint32_t *live_hi = raw_mmap(NULL, meta, PROT_READ | PROT_WRITE,
                                 MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (state == MAP_FAILED || lastw == MAP_FAILED || gprot == MAP_FAILED ||
        live_lo == MAP_FAILED || live_hi == MAP_FAILED) {
        if (state != MAP_FAILED) raw_munmap(state, meta);
        if (lastw != MAP_FAILED) raw_munmap(lastw, meta);
        if (gprot != MAP_FAILED) raw_munmap(gprot, meta);
        if (live_lo != MAP_FAILED) raw_munmap(live_lo, meta);
        if (live_hi != MAP_FAILED) raw_munmap(live_hi, meta);
        raw_munmap(base, size);
        pthread_mutex_unlock(&g_lock);
        return MAP_FAILED;
    }

    if (use_pf) {
        int64_t span = (int64_t)nch * (int64_t)(cfg_chunk + WM_GAP);
        if (ftruncate(fd, foff + span) != 0) use_pf = 0;
    }

    WmMap *m = &g_maps[slot];
    memset(m, 0, sizeof *m);
    m->base = base;
    m->size = size;
    m->nch = nch;
    m->pagefile = use_pf;
    m->fd = use_pf ? fd : -1;
    m->foff = use_pf ? foff : -1;
    m->state = state;
    m->last_write = lastw;
    m->guest_prot = gprot;
    m->live_lo = live_lo;
    m->live_hi = live_hi;

    int ok = 1;
    for (uint32_t i = 0; i < nch && ok; i++) {
        size_t clen = chunk_len(m, i);
        int actual = prot;
        uint32_t st = 0;
        if (use_pf) {
            /* clean file pages; first write faults and is observed */
            if (prot == (PROT_READ | PROT_WRITE)) {
                actual = PROT_READ;
                st = CS_AGED;
            }
            void *q = raw_mmap(chunk_base(m, i), clen, actual,
                               MAP_PRIVATE | MAP_FIXED | MAP_NORESERVE,
                               fd, (off_t)chunk_off(m, i));
            if (q == MAP_FAILED) ok = 0;
        } else {
            /* anonymous: contents unknown once written; age later */
            if (prot == (PROT_READ | PROT_WRITE)) st = CS_DIRTY;
            void *q = raw_mmap(chunk_base(m, i), clen, actual,
                               MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED |
                                   MAP_NORESERVE,
                               -1, 0);
            if (q == MAP_FAILED) ok = 0;
        }
        gprot[i] = (uint8_t)prot;
        live_lo[i] = 0;
        live_hi[i] = (uint32_t)clen;
        atomic_store_explicit(&state[i], st, memory_order_relaxed);
        atomic_store_explicit(&lastw[i],
                              atomic_load_explicit(&g_tick,
                                                   memory_order_relaxed),
                              memory_order_relaxed);
    }
    if (!ok) {
        raw_munmap(base, size);
        raw_munmap(state, meta);
        raw_munmap(lastw, meta);
        raw_munmap(gprot, meta);
        raw_munmap(live_lo, meta);
        raw_munmap(live_hi, meta);
        pthread_mutex_unlock(&g_lock);
        return MAP_FAILED;
    }

    if (use_pf) {
        g_pf_next = foff + (int64_t)nch * (int64_t)(cfg_chunk + WM_GAP);
        atomic_fetch_add(&g_pf_reserved, size);
    }
    (void)flags;
    atomic_store_explicit(&m->live, 1, memory_order_release);
    atomic_store_explicit(&g_nmaps, slot + 1, memory_order_release);
    atomic_fetch_add_explicit(&st_maps, 1, memory_order_relaxed);
    pthread_mutex_unlock(&g_lock);
    wm_log("managed %zu MB mapping at %p (%s)", size >> 20, (void *)base,
           use_pf ? "pagefile" : "anonymous/budget");
    return base;
}

static void wm_lazy_init(void);
static void wm_ensure_runtime(void);
void *mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {
    if (!atomic_load(&g_ready) && len >= (1u << 20) &&
        (flags & MAP_ANONYMOUS) && !(flags & MAP_SHARED))
        wm_lazy_init();
    if (atomic_load(&g_ready) &&
        eligible(addr, len, prot, flags, fd,
                 __builtin_return_address(0))) {
        /* Only a genuinely eligible guest mapping starts the runtime:
           allocator arena mmaps during libc startup must never reach
           handler install / pthread_create (S24 FE hang, v0.2.8). */
        wm_ensure_runtime();
        void *p = managed_mmap(len, prot, flags);
        if (p != MAP_FAILED) return p;
        atomic_fetch_add_explicit(&st_rejected, 1, memory_order_relaxed);
        /* fall through to the plain mapping */
    }
    return real_mmap(addr, len, prot, flags, fd, off);
}
void *mmap64(void *addr, size_t len, int prot, int flags, int fd,
             off64_t off) {
    return mmap(addr, len, prot, flags, fd, (off_t)off);
}

static void drop_chunk_range(WmMap *m, uint32_t i, uint8_t *lo, uint8_t *hi,
                             void *ctx) {
    (void)ctx;
    size_t ps = (size_t)g_pagesize;
    lo = (uint8_t *)(((uintptr_t)lo + ps - 1) & ~(uintptr_t)(ps - 1));
    hi = (uint8_t *)((uintptr_t)hi & ~(uintptr_t)(ps - 1));
    if (hi <= lo) return;
    _Atomic uint32_t *c = &m->state[i];
    uint32_t v = chunk_lock(c);
    if (v & CS_DEAD) { chunk_unlock(c, 0, 0); return; }
    if (m->pagefile && !m->inherited && (v & CS_FILE))
        fallocate(m->fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE,
                  chunk_off(m, i) + (lo - chunk_base(m, i)),
                  (off_t)(hi - lo));
    raw_madvise(lo, (size_t)(hi - lo), MADV_DONTNEED);
    uint8_t *cb = chunk_live_base(m, i);
    if (lo <= cb && hi >= cb + chunk_live_len(m, i) && !(v & CS_PINS)) {
        /* whole live chunk empty again: clean, write-protected if RW */
        if (m->guest_prot[i] == (PROT_READ | PROT_WRITE) &&
            !(v & CS_AGED))
            raw_mprotect(cb, chunk_live_len(m, i), PROT_READ);
        chunk_unlock(c,
                     m->guest_prot[i] == (PROT_READ | PROT_WRITE)
                         ? CS_AGED : 0,
                     CS_DIRTY | CS_FILE | CS_EVICTED);
    } else {
        chunk_unlock(c, 0, 0);
    }
}

int madvise(void *addr, size_t len, int advice) {
    if (atomic_load(&g_ready) && (advice == MADV_DONTNEED) &&
        each_chunk(addr, len, drop_chunk_range, NULL)) {
        /* ranges outside managed maps still need the real call; the
           managed parts are already dropped, and DONTNEED on them again
           would discard nothing (clean file pages / zero anon), so one
           pass over the whole range is safe and simpler */
        return real_madvise(addr, len, advice);
    }
    return real_madvise(addr, len, advice);
}

static void return_chunk_reserve(WmMap *m, uint32_t i);
/* When a chunk leaves management, its surviving memory must go back
   to the protection the guest asked for: an aged chunk is effectively
   read-only, and nobody will reopen it once it is dead, so a later
   guest write would fault into the guest handler.  Ranges are chunk
   offsets, page-aligned by the caller.  Chunk lock held. */
/* Returns 0 when every surviving range is back at guest protection,
   -1 when a raw_mprotect failed (caller reports it; the chunk still
   leaves management, but never silently). */
static int restore_guest_prot(WmMap *m, uint32_t i,
                              uint32_t excl_lo, uint32_t excl_hi) {
    uint32_t lo = m->live_lo[i], hi = m->live_hi[i];
    int prot = m->guest_prot[i];
    int failed = 0;
    if (excl_lo > lo) {
        uint32_t e = excl_lo < hi ? excl_lo : hi;
        if (e > lo &&
            raw_mprotect(chunk_base(m, i) + lo, e - lo, prot) != 0)
            failed = 1;
    }
    if (excl_hi < hi) {
        uint32_t b = excl_hi > lo ? excl_hi : lo;
        if (hi > b &&
            raw_mprotect(chunk_base(m, i) + b, hi - b, prot) != 0)
            failed = 1;
    }
    return failed ? -1 : 0;
}
struct ProtCtx { int prot; int failed; };
static void prot_chunk(WmMap *m, uint32_t i, uint8_t *lo, uint8_t *hi,
                       void *ctx_) {
    struct ProtCtx *ctx = ctx_;
    uint8_t *cb = chunk_live_base(m, i);
    size_t clen = chunk_live_len(m, i);
    if (lo > cb || hi < cb + clen) {
        /* sub-chunk protection: apply literally, stop managing writes
           to this chunk (guest guard pages etc. must be exact) */
        if (raw_mprotect(lo, (size_t)(hi - lo), ctx->prot) != 0)
            ctx->failed = 1;
        _Atomic uint32_t *c = &m->state[i];
        uint32_t v = chunk_lock(c);
        if (!(v & CS_DEAD)) {
            size_t ps = (size_t)g_pagesize;
            uint8_t *cb0 = chunk_base(m, i);
            uint32_t elo = lo > cb0 ? (uint32_t)(lo - cb0) : 0;
            uint32_t ehi = (uint32_t)(((uintptr_t)hi + ps - 1) &
                                      ~(uintptr_t)(ps - 1)) -
                           (uint32_t)(uintptr_t)cb0;
            if (restore_guest_prot(m, i, elo, ehi) != 0)
                ctx->failed = 1;
            return_chunk_reserve(m, i);
            m->live_lo[i] = m->live_hi[i] = 0;
        }
        chunk_unlock(c, CS_DEAD, CS_AGED);
        return;
    }
    _Atomic uint32_t *c = &m->state[i];
    uint32_t v = chunk_lock(c);
    if (v & CS_DEAD) {
        /* unmanaged chunk: literal protection over the whole chunk */
        if (raw_mprotect(chunk_base(m, i), chunk_len(m, i), ctx->prot) != 0)
            ctx->failed = 1;
        chunk_unlock(c, 0, 0);
        return;
    }
    m->guest_prot[i] = (uint8_t)ctx->prot;
    int actual = ctx->prot;
    uint32_t set = 0, clr = 0;
    if (ctx->prot & PROT_EXEC) {
        /* code: never age or evict it; leaving management returns
           its pagefile reserve exactly once */
        return_chunk_reserve(m, i);
        m->live_lo[i] = m->live_hi[i] = 0;
        set = CS_DEAD;
        clr = CS_AGED;
    } else if (ctx->prot == (PROT_READ | PROT_WRITE) && !(v & CS_DIRTY)) {
        /* clean chunk: keep it write-protected so the first write is
           observed and timestamped */
        actual = PROT_READ;
        set = CS_AGED;
    } else if (ctx->prot != (PROT_READ | PROT_WRITE)) {
        clr = CS_AGED;
    }
    if (raw_mprotect(cb, clen, actual) != 0) ctx->failed = 1;
    chunk_unlock(c, set, clr);
}

int mprotect(void *addr, size_t len, int prot) {
    if (atomic_load(&g_ready) && (cfg_budget || cfg_pagefile)) {
        struct ProtCtx ctx = {prot, 0};
        if (each_chunk(addr, len, prot_chunk, &ctx)) {
            /* apply literally to unmanaged gaps in the range; managed
               chunks already have their actual protection (re-applying
               the guest protection would undo aging) */
            uint8_t *a = (uint8_t *)addr, *e = a + len, *cur = a;
            int nm = atomic_load_explicit(&g_nmaps, memory_order_acquire);
            for (;;) {
                uint8_t *next_base = NULL, *next_end = NULL;
                for (int k = 0; k < nm; k++) {
                    WmMap *m = &g_maps[k];
                    if (!atomic_load_explicit(&m->live,
                                              memory_order_acquire))
                        continue;
                    uint8_t *mb = m->base, *me = m->base + m->size;
                    if (me <= cur || mb >= e) continue;
                    if (!next_base || mb < next_base) {
                        next_base = mb; next_end = me;
                    }
                }
                if (!next_base) break;
                if (next_base > cur &&
                    real_mprotect(cur, (size_t)(next_base - cur), prot) != 0)
                    ctx.failed = 1;
                if (next_end > cur) cur = next_end;
                if (cur >= e) break;
            }
            if (cur < e && real_mprotect(cur, (size_t)(e - cur), prot) != 0)
                ctx.failed = 1;
            return ctx.failed ? -1 : 0;
        }
    }
    return real_mprotect(addr, len, prot);
}

typedef struct {
    WmMap *m; uint32_t i; uint8_t *lo, *hi; uint32_t set, clr;
    int prot_failed;
} UnmapEntry;
typedef struct { UnmapEntry *e; size_t n, cap; int oom; } UnmapSet;
static void unmap_collect(WmMap *m, uint32_t i, uint8_t *lo, uint8_t *hi,
                          void *ctx) {
    UnmapSet *us = ctx;
    for (size_t k = 0; k < us->n; k++)
        if (us->e[k].m == m && us->e[k].i == i) return; /* dedupe */
    if (us->n == us->cap) {
        size_t nn = us->cap ? us->cap * 2 : 16;
        UnmapEntry *t = realloc(us->e, nn * sizeof *t);
        if (!t) { us->oom = 1; return; }
        us->e = t; us->cap = nn;
    }
    us->e[us->n].m = m; us->e[us->n].i = i;
    us->e[us->n].lo = lo; us->e[us->n].hi = hi;
    us->e[us->n].set = us->e[us->n].clr = 0;
    us->e[us->n].prot_failed = 0;
    us->n++;
}
/* Return a chunk's entire remaining pagefile reserve.  Caller holds
   the chunk lock and zeroes the live range right after, so a later
   unmap of the same bytes cannot return it twice. */
static void return_chunk_reserve(WmMap *m, uint32_t i) {
    if (m->pagefile && !m->inherited && m->live_hi[i] > m->live_lo[i])
        atomic_fetch_sub(&g_pf_reserved, m->live_hi[i] - m->live_lo[i]);
}

/* Metadata half of unmap; chunk lock held, kernel already unmapped. */
static void unmap_apply(UnmapEntry *en) {
    WmMap *m = en->m;
    uint32_t i = en->i;
    uint8_t *cb = chunk_base(m, i);
    size_t clen = chunk_len(m, i);
    uint32_t v = atomic_load_explicit(&m->state[i], memory_order_relaxed);
    if (v & CS_DEAD) {
        /* already out of management: accounting was returned then,
           do not resurrect a live range or return it twice */
        en->set = CS_DEAD; en->clr = CS_AGED;
        if (en->lo <= m->base && en->hi >= m->base + m->size)
            atomic_store_explicit(&m->live, 0, memory_order_release);
        return;
    }
    size_t ps = (size_t)g_pagesize;
    uint8_t *hi_pg = (uint8_t *)(((uintptr_t)en->hi + ps - 1) &
                                  ~(uintptr_t)(ps - 1));
    uint32_t ulo = en->lo > cb ? (uint32_t)(en->lo - cb) : 0;
    uint32_t uhi = hi_pg < cb + clen ? (uint32_t)(hi_pg - cb)
                                     : (uint32_t)clen;
    int middle = ulo > m->live_lo[i] && uhi < m->live_hi[i];
    if (middle) {
        /* the whole chunk leaves management below, so its entire
           remaining reserve comes back, not just the unmapped part */
        return_chunk_reserve(m, i);
    } else if (m->pagefile && !m->inherited) {
        uint32_t olo = ulo > m->live_lo[i] ? ulo : m->live_lo[i];
        uint32_t ohi = uhi < m->live_hi[i] ? uhi : m->live_hi[i];
        if (ohi > olo)
            atomic_fetch_sub(&g_pf_reserved, ohi - olo);
    }
    if (m->pagefile && !m->inherited && (v & CS_FILE) && uhi > ulo)
        fallocate(m->fd, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE,
                  chunk_off(m, i) + ulo, (off_t)(uhi - ulo));
    /* shrink the live subrange; a middle unmap leaves two live sides
       we cannot represent in one interval, so the chunk leaves
       management (memory stays valid, just unmanaged) */
    if (ulo <= m->live_lo[i] && uhi >= m->live_hi[i]) {
        m->live_lo[i] = m->live_hi[i] = 0;
        en->set = CS_DEAD; en->clr = CS_AGED;
    } else if (ulo <= m->live_lo[i]) {
        m->live_lo[i] = uhi;
    } else if (uhi >= m->live_hi[i]) {
        m->live_hi[i] = ulo;
    } else {
        /* middle unmap: surviving sides leave management with us,
           so hand them back at the guest's protection (an aged
           chunk is read-only and nobody would reopen it) */
        if (restore_guest_prot(m, i, ulo, uhi) != 0)
            en->prot_failed = 1;
        m->live_lo[i] = m->live_hi[i] = 0;
        en->set = CS_DEAD; en->clr = CS_AGED;
    }
    if (en->lo <= m->base && en->hi >= m->base + m->size)
        atomic_store_explicit(&m->live, 0, memory_order_release);
}

int munmap(void *addr, size_t len) {
    if (!atomic_load(&g_ready) || !(cfg_budget || cfg_pagefile))
        return real_munmap(addr, len);
    /* Validate exactly what the kernel validates, before touching
       any metadata: a failed munmap must leave management and
       pagefile accounting exactly as they were. */
    if (!addr || len == 0 ||
        (uintptr_t)addr % (uintptr_t)g_pagesize != 0 ||
        (uintptr_t)addr + len < (uintptr_t)addr)
        return real_munmap(addr, len); /* kernel sets errno */
    UnmapSet us = {0};
    each_chunk(addr, len, unmap_collect, &us);
    if (us.oom || us.n == 0) {
        free(us.e);
        return real_munmap(addr, len);
    }
    /* Lock every affected chunk (address order; everyone else takes
       at most one chunk lock, so no lock-order cycle), unmap for
       real, and only then commit metadata/accounting.  A fault in
       the range during the window waits on the lock and then sees
       the final state. */
    for (size_t k = 0; k < us.n; k++)
        chunk_lock(&us.e[k].m->state[us.e[k].i]);
    int r = real_munmap(addr, len);
    int saved = errno;
    if (r == 0)
        for (size_t k = 0; k < us.n; k++) unmap_apply(&us.e[k]);
    int prot_failed = 0;
    for (size_t k = 0; k < us.n; k++) {
        prot_failed |= us.e[k].prot_failed;
        chunk_unlock(&us.e[k].m->state[us.e[k].i], us.e[k].set, us.e[k].clr);
    }
    free(us.e);
    if (prot_failed)
        wm_log("warning: restoring guest protection on a chunk leaving "
               "management failed; surviving memory may fault");
    errno = saved;
    return r;
}

void *mremap(void *old, size_t old_len, size_t new_len, int flags, ...) {
    va_list ap;
    va_start(ap, flags);
    void *new_addr = (flags & MREMAP_FIXED) ? va_arg(ap, void *) : NULL;
    va_end(ap);
    uint32_t i;
    if (atomic_load(&g_ready) && find_map((const uint8_t *)old, &i)) {
        if (flags & MREMAP_FIXED) { errno = ENOMEM; return MAP_FAILED; }
#ifndef MREMAP_DONTUNMAP
#define MREMAP_DONTUNMAP 4
#endif
        if (flags & MREMAP_DONTUNMAP) {
            /* Kernel semantics move the pages and leave the old VMA
               faulting; copying would silently diverge.  Reject
               explicitly instead of declaring wrong support. */
            errno = EINVAL;
            return MAP_FAILED;
        }
        /* materialise as a plain anonymous mapping, preserving contents */
        WmMap *m = find_map((const uint8_t *)old, &i);
        int gprot = m ? m->guest_prot[i] : (PROT_READ | PROT_WRITE);
        void *p = real_mmap(NULL, new_len, PROT_READ | PROT_WRITE,
                            MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (p == MAP_FAILED) return p;
        if (gprot & PROT_READ) {
            memcpy(p, old, old_len < new_len ? old_len : new_len);
        } else if (gprot & PROT_WRITE) {

            /* write-only: briefly make the source readable to copy,
               the destination gets the original protection back */
            if (raw_mprotect(old, old_len, PROT_READ | PROT_WRITE) != 0) {
                raw_munmap(p, new_len);
                errno = ENOMEM;
                return MAP_FAILED;
            }
            memcpy(p, old, old_len < new_len ? old_len : new_len);
        }
        if (gprot != (PROT_READ | PROT_WRITE) &&
            real_mprotect(p, new_len, gprot) != 0) {
            int saved = errno;
            raw_munmap(p, new_len);
            errno = saved;
            return MAP_FAILED;
        }
        if (munmap(old, old_len) != 0) {
            /* transition incomplete: roll back rather than report
               success with both mappings live */
            int saved = errno;
            raw_munmap(p, new_len);
            errno = saved;
            return MAP_FAILED;
        }
        return p;
    }
    if (flags & MREMAP_FIXED)
        return real_mremap(old, old_len, new_len, flags, new_addr);
    return real_mremap(old, old_len, new_len, flags, new_addr);
}

/* ---- manager: aging + eviction under pressure ------------------------- */
static int64_t meminfo_kb(const char *key) {
    FILE *f = fopen("/proc/meminfo", "r");
    if (!f) return -1;
    char line[160];
    int64_t v = -1;
    size_t kl = strlen(key);
    while (fgets(line, sizeof line, f)) {
        if (!strncmp(line, key, kl) && line[kl] == ':') {
            v = atoll(line + kl + 1);
            break;
        }
    }
    fclose(f);
    return v;
}
static uint64_t self_rss_bytes(void) {
    FILE *f = fopen("/proc/self/statm", "r");
    if (!f) return 0;
    unsigned long total = 0, resident = 0;
    int ok = fscanf(f, "%lu %lu", &total, &resident) == 2;
    fclose(f);
    return ok ? (uint64_t)resident * (uint64_t)g_pagesize : 0;
}
static int page_is_zero(const uint8_t *p, size_t n) {
    const uint64_t *q = (const uint64_t *)p;
    uint64_t acc = 0;
    for (size_t k = 0; k < n / 8; k++) {
        acc |= q[k];
        if (acc) return 0;
    }
    return 1;
}

/* Evict one aged dirty chunk.  1 done, 0 skipped, -1 backing error. */
static int evict_chunk(WmMap *m, uint32_t i) {
    _Atomic uint32_t *c = &m->state[i];
    uint32_t v = atomic_load_explicit(c, memory_order_relaxed);
    if ((v & (CS_LOCK | CS_DEAD | CS_PINS | CS_EVICTED)) ||
        (v & (CS_DIRTY | CS_AGED)) != (CS_DIRTY | CS_AGED))
        return 0;
    if (!atomic_compare_exchange_strong_explicit(
            c, &v, v | CS_LOCK, memory_order_acquire, memory_order_relaxed))
        return 0;
    uint8_t *b = chunk_live_base(m, i);
    size_t len = chunk_live_len(m, i);
    if (!len) { chunk_unlock(c, CS_DEAD, CS_AGED); return 0; }

    if (m->pagefile && !m->inherited) {
        size_t ps = (size_t)g_pagesize;
        size_t wrote = 0;
        int bad = 0;
        for (size_t p = 0; p < len && !bad;) {
            int z = page_is_zero(b + p, ps);
            size_t q = p + ps;
            while (q < len && page_is_zero(b + q, ps) == z) q += ps;
            if (!z) {
                size_t w = p;
                while (w < q) {
                    ssize_t k = pwrite(m->fd, b + w, q - w,
                                       (off_t)(chunk_off(m, i) +
                                               m->live_lo[i] + (int64_t)w));
                    if (k < 0 && errno == EINTR) continue;
                    if (k <= 0) { bad = 1; break; }
                    w += (size_t)k;
                }
                wrote += w - p;
            } else if (v & CS_FILE) {
                if (fallocate(m->fd,
                              FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE,
                              chunk_off(m, i) + m->live_lo[i] + (int64_t)p,
                              (off_t)(q - p)) != 0)
                    bad = 1;
            }
            p = q;
        }
        if (bad) {
            chunk_unlock(c, 0, 0);
            wm_log("pagefile: write-out failed (errno %d); chunk kept in RAM",
                   errno);
            return -1;
        }
        raw_madvise(b, len, MADV_DONTNEED); /* reads come from file now */
        chunk_unlock(c, wrote ? CS_FILE : 0, CS_DIRTY);
        atomic_fetch_add_explicit(&st_evicted_bytes, len,
                                  memory_order_relaxed);
        atomic_fetch_add_explicit(&st_evicted_chunks, 1,
                                  memory_order_relaxed);
        return 1;
    }

    /* budget-only / inherited: kernel pages it out (zRAM on Android).
       MADV_PAGEOUT is a request, not a guarantee, so verify with
       mincore how much actually left RAM and report both numbers. */
    if (raw_madvise(b, len, MADV_PAGEOUT) != 0)
        raw_madvise(b, len, 20 /* MADV_COLD */);
    {
        unsigned char vec[256];
        size_t ps = (size_t)g_pagesize, resident = 0;
        for (size_t off = 0; off < len; off += sizeof vec * ps) {
            size_t l = len - off < sizeof vec * ps ? len - off
                                                   : sizeof vec * ps;
            if (mincore(b + off, l, vec) != 0) { resident = len; break; }
            for (size_t q = 0; q < l / ps; q++)
                if (vec[q] & 1) resident += ps;
        }
        if (resident < len)
            atomic_fetch_add_explicit(&st_pageout_verified_bytes,
                                      len - resident, memory_order_relaxed);
    }
    chunk_unlock(c, CS_EVICTED, CS_DIRTY);
    atomic_fetch_add_explicit(&st_evicted_bytes, len, memory_order_relaxed);
    atomic_fetch_add_explicit(&st_evicted_chunks, 1, memory_order_relaxed);
    return 1;
}

typedef struct { uint32_t lastw; uint16_t map; uint32_t chunk; } Cand;
static int cand_cmp(const void *a, const void *b) {
    const Cand *x = a, *y = b;
    return x->lastw < y->lastw ? -1 : x->lastw > y->lastw;
}

static void write_status(int64_t eff_avail_kb, uint64_t tracked,
                         uint64_t resident_est) {
    if (!cfg_status_dir[0]) return;
    char path[640], tmp[672];
    snprintf(path, sizeof path, "%s/status-%d.txt", cfg_status_dir,
             (int)getpid());
    snprintf(tmp, sizeof tmp, "%s.tmp", path);
    FILE *f = fopen(tmp, "w");
    if (!f) return;
    uint64_t pf_disk = 0;
    pthread_mutex_lock(&g_lock);
    if (g_pf_fd >= 0) {
        struct stat st;
        if (fstat(g_pf_fd, &st) == 0) pf_disk = (uint64_t)st.st_blocks * 512u;
    }
    pthread_mutex_unlock(&g_lock);
    fprintf(f,
            "pid=%d\nbudget=%d\nbudget_mb=%llu\nbudget_kind=pressure\npagefile=%d\n"
            "pagefile_mb=%llu\nrss_bytes=%llu\ntracked_bytes=%llu\n"
            "tracked_resident_est_bytes=%llu\npagefile_disk_bytes=%llu\n"
            "effective_available_kb=%lld\nfaults=%llu\naged=%llu\n"
            "evicted_bytes=%llu\nevicted_chunks=%llu\n"
            "pageout_verified_bytes=%llu\npagefile_committed_bytes=%llu\npins=%llu\n"
            "managed_maps=%llu\nrejected_maps=%llu\n",
            (int)getpid(), cfg_budget, (unsigned long long)cfg_budget_mb,
            cfg_pagefile, (unsigned long long)cfg_pagefile_mb,
            (unsigned long long)self_rss_bytes(),
            (unsigned long long)tracked,
            (unsigned long long)resident_est,
            (unsigned long long)pf_disk, (long long)eff_avail_kb,
            atomic_load(&st_faults), atomic_load(&st_aged),
            atomic_load(&st_evicted_bytes), atomic_load(&st_evicted_chunks),
            atomic_load(&st_pageout_verified_bytes),
            (unsigned long long)atomic_load(&g_pf_reserved),
            atomic_load(&st_pins), atomic_load(&st_maps),
            atomic_load(&st_rejected));
    fclose(f);
    rename(tmp, path);
}

static void *manager_thread(void *arg) {
    (void)arg;
    Cand *cand = NULL;
    size_t cand_cap = 0;
    unsigned round = 0;
    uint64_t resident_est = 0;
    for (;;) {
        struct timespec ts = {0, 250000000};
        nanosleep(&ts, NULL);
        round++;
        if (round % 4 == 0)
            atomic_fetch_add_explicit(&g_tick, 1, memory_order_relaxed);
        uint32_t now = atomic_load_explicit(&g_tick, memory_order_relaxed);

        int64_t avail_kb = meminfo_kb("MemAvailable");
        int64_t total_kb = meminfo_kb("MemTotal");
        if (avail_kb < 0 || total_kb < 0) continue;
        /* Budget = planned device RAM.  RAM beyond the plan counts as
           already used, so on an 8 GB phone with a 6 GB budget the
           manager starts acting while ~2 GB is still "available". */
        int64_t eff_kb = avail_kb;
        if (cfg_budget) {
            int64_t plan_kb = (int64_t)cfg_budget_mb << 10;
            if (total_kb > plan_kb) eff_kb -= (total_kb - plan_kb);
        }
        if (cfg_force_pressure) eff_kb = 0;
        int64_t low_kb = (int64_t)cfg_low_mb << 10;
        int near = eff_kb < low_kb + (256 << 10);
        int under = eff_kb < low_kb;

        int nm = atomic_load_explicit(&g_nmaps, memory_order_acquire);
        uint64_t tracked = 0;
        for (int k = 0; k < nm; k++) {
            WmMap *m = &g_maps[k];
            if (atomic_load_explicit(&m->live, memory_order_acquire))
                tracked += m->size;
        }

        if (round % 4 == 0) write_status(eff_kb, tracked, resident_est);
        if (!near) continue;

        /* aging: write-protect dirty chunks not written recently */
        if (round % 4 == 0) {
            for (int k = 0; k < nm; k++) {
                WmMap *m = &g_maps[k];
                if (!atomic_load_explicit(&m->live, memory_order_acquire))
                    continue;
                for (uint32_t i = 0; i < m->nch; i++) {
                    if (m->guest_prot[i] != (PROT_READ | PROT_WRITE))
                        continue;
                    _Atomic uint32_t *c = &m->state[i];
                    uint32_t v = atomic_load_explicit(c, memory_order_relaxed);
                    if ((v & (CS_AGED | CS_LOCK | CS_DEAD | CS_PINS)) ||
                        !(v & CS_DIRTY))
                        continue;
                    if (now - atomic_load_explicit(&m->last_write[i],
                                                   memory_order_relaxed) <
                        cfg_aging_sec)
                        continue;
                    if (!atomic_compare_exchange_strong_explicit(
                            c, &v, v | CS_LOCK, memory_order_acquire,
                            memory_order_relaxed))
                        continue;
                    if (chunk_live_len(m, i) &&
                        raw_mprotect(chunk_live_base(m, i),
                                     chunk_live_len(m, i),
                                     PROT_READ) == 0) {
                        chunk_unlock(c, CS_AGED, 0);
                        atomic_fetch_add_explicit(&st_aged, 1,
                                                  memory_order_relaxed);
                    } else {
                        chunk_unlock(c, 0, 0);
                    }
                }
            }
            if (real_malloc_trim) real_malloc_trim(0);
        }
        if (!under) continue;

        /* eviction: oldest-written aged chunks first, rate-capped */
        size_t nc = 0;
        for (int k = 0; k < nm; k++) {
            WmMap *m = &g_maps[k];
            if (!atomic_load_explicit(&m->live, memory_order_acquire))
                continue;
            for (uint32_t i = 0; i < m->nch; i++) {
                uint32_t v = atomic_load_explicit(&m->state[i],
                                                  memory_order_relaxed);
                if ((v & (CS_LOCK | CS_DEAD | CS_PINS | CS_EVICTED)) ||
                    (v & (CS_DIRTY | CS_AGED)) != (CS_DIRTY | CS_AGED))
                    continue;
                if (nc == cand_cap) {
                    size_t nn = cand_cap ? cand_cap * 2 : 4096;
                    Cand *t = realloc(cand, nn * sizeof *t);
                    if (!t) break;
                    cand = t;
                    cand_cap = nn;
                }
                cand[nc].lastw = atomic_load_explicit(&m->last_write[i],
                                                      memory_order_relaxed);
                cand[nc].map = (uint16_t)k;
                cand[nc].chunk = i;
                nc++;
            }
        }
        if (!nc) continue;
        qsort(cand, nc, sizeof *cand, cand_cmp);
        int64_t need = (low_kb + (128 << 10) - eff_kb) << 10;
        int64_t cap = (int64_t)(cfg_evict_mb_s << 20) / 4; /* per 250 ms */
        if (eff_kb < low_kb - (128 << 10)) cap *= 3;
        if (need > cap) need = cap;
        for (size_t j = 0; j < nc && need > 0; j++) {
            int r = evict_chunk(&g_maps[cand[j].map], cand[j].chunk);
            if (r < 0) break;
            if (r > 0) need -= (int64_t)cfg_chunk;
        }

        /* resident estimate via mincore, sampled to bound overhead */
        if (round % 4 == 0) {
            uint64_t est = 0;
            unsigned char vec[256];
            size_t ps = (size_t)g_pagesize;
            for (int k = 0; k < nm; k++) {
                WmMap *m = &g_maps[k];
                if (!atomic_load_explicit(&m->live, memory_order_acquire))
                    continue;
                for (size_t off = 0; off < m->size; off += sizeof vec * ps) {
                    size_t len = m->size - off < sizeof vec * ps
                                     ? m->size - off
                                     : sizeof vec * ps;
                    if (mincore(m->base + off, len, vec) != 0) continue;
                    for (size_t p = 0; p < len / ps; p++)
                        if (vec[p] & 1) est += ps;
                }
            }
            resident_est = est;
        }
    }
    return NULL;
}

/* ---- fork / init ------------------------------------------------------- */
static void atfork_child(void) {
    /* Inherited pagefile mappings keep the parent's file: never write
       them from here (the two processes now hold private copies).
       New mappings get a fresh pagefile. */
    int nm = atomic_load_explicit(&g_nmaps, memory_order_acquire);
    for (int k = 0; k < nm; k++)
        if (g_maps[k].pagefile) g_maps[k].inherited = 1;
    g_pf_fd = -2;
    g_pf_next = 0;
    atomic_store(&g_pf_reserved, 0);
    g_manager_started = 0;
    if (cfg_budget || cfg_pagefile) {
        pthread_t t;
        if (pthread_create(&t, NULL, manager_thread, NULL) == 0) {
            pthread_detach(t);
            g_manager_started = 1;
        }
    }
}

/* Lazy init, triggered by the first large anonymous mmap.  There is
   deliberately NO preload constructor: on the S24 FE every
   LD_PRELOAD run hung before main(), even with both mechanisms off
   and even with a constructor that only spawned a thread.  Until
   this sets g_ready, every wrapper is a raw-syscall pass-through. */
static _Atomic int g_init_state;    /* 0 new, 1 running, 2 done */
static _Atomic int g_runtime_state; /* handler+manager installed */
static void wm_init_once(void) {
    g_pagesize = sysconf(_SC_PAGESIZE);
    if (g_pagesize <= 0) g_pagesize = 4096;

    cfg_budget = env_flag("WINLATOR_MEM_BUDGET", 0);
    cfg_pagefile = env_flag("WINLATOR_MEM_PAGEFILE", 0);
    cfg_budget_mb = env_u64("WINLATOR_MEM_BUDGET_MB", 6144);
    cfg_pagefile_mb = env_u64("WINLATOR_MEM_PAGEFILE_MB", 4096);
    cfg_low_mb = env_u64("WINLATOR_MEM_LOW_MB", 512);
    cfg_min_map = (size_t)env_u64("WINLATOR_MEM_MIN_MAP_MB", 16) << 20;
    if (cfg_min_map < (1u << 20)) cfg_min_map = 1u << 20;
    cfg_chunk = (size_t)env_u64("WINLATOR_MEM_CHUNK_KB", 1024) << 10;
    if (cfg_chunk < (64u << 10) || cfg_chunk > (4u << 20) ||
        (cfg_chunk & (cfg_chunk - 1)) != 0)
        cfg_chunk = WM_DEFAULT_CHUNK;
    cfg_aging_sec = (unsigned)env_u64("WINLATOR_MEM_AGING_SEC", 4);
    cfg_evict_mb_s = env_u64("WINLATOR_MEM_EVICT_MB_S", 64);
    if (cfg_evict_mb_s == 0) cfg_evict_mb_s = 64;
    cfg_force_pressure = env_flag("WINLATOR_MEM_FORCE_PRESSURE", 0);
    cfg_debug = env_flag("WINLATOR_MEM_DEBUG", 0);
    env_str("WINLATOR_MEM_PAGEFILE_DIR", cfg_pagefile_dir,
            sizeof cfg_pagefile_dir);
    env_str("WINLATOR_MEM_STATUS_DIR", cfg_status_dir, sizeof cfg_status_dir);
    env_str("WINLATOR_MEM_LOG", cfg_log_path, sizeof cfg_log_path);

    real_sigaction = dlsym(RTLD_NEXT, "sigaction");
    real_malloc_trim = dlsym(RTLD_NEXT, "malloc_trim");

    atomic_store_explicit(&g_ready, 1, memory_order_release);
    /* Handler install, logging and the manager thread are deferred
       to wm_ensure_runtime(), called from a later guest mmap: this
       init can run during libc startup (allocator arena mmap), where
       pthread_create/fprintf deadlocked on the S24 FE. */
}

static void wm_lazy_init(void) {
    int expected = 0;
    if (!atomic_compare_exchange_strong(&g_init_state, &expected, 1))
        return; /* running elsewhere (or done): pass through, never block */
    wm_init_once();
    atomic_store_explicit(&g_init_state, 2, memory_order_release);
}

static void wm_ensure_runtime(void) {
    int expected = 0;
    if (!atomic_compare_exchange_strong(&g_runtime_state, &expected, 1))
        return;
    struct sigaction ours;
    memset(&ours, 0, sizeof ours);
    ours.sa_sigaction = wm_segv_handler;
    ours.sa_flags = SA_SIGINFO;
    sigemptyset(&ours.sa_mask);
    struct sigaction prev;
    if (real_sigaction && real_sigaction(SIGSEGV, &ours, &prev) == 0) {
        if (!atomic_load(&g_guest_segv_set)) {
            g_guest_segv = prev;
            atomic_store_explicit(&g_guest_segv_set, 1,
                                  memory_order_release);
        }
    }
    pthread_atfork(NULL, NULL, atfork_child);
    wm_log("on: budget=%d (%llu MB) pagefile=%d (%llu MB) min_map=%zu MB "
           "chunk=%zu KB aging=%us low=%llu MB",
           cfg_budget, (unsigned long long)cfg_budget_mb, cfg_pagefile,
           (unsigned long long)cfg_pagefile_mb, cfg_min_map >> 20,
           cfg_chunk >> 10, cfg_aging_sec,
           (unsigned long long)cfg_low_mb);
    pthread_t t;
    if (pthread_create(&t, NULL, manager_thread, NULL) == 0) {
        pthread_detach(t);
        g_manager_started = 1;
    }
}
