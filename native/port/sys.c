// Memory, text, threads, files and other programs, for Linux and Windows alike.
#define _GNU_SOURCE
#include "port.h"
#include <errno.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#ifdef _WIN32
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#include <process.h>
#else
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <poll.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#endif
extern char **environ;
#endif

// ---- Memory and text ------------------------------------------------------------------------

static void *must(void *p) {
    if (!p) { fputs("crimson: out of memory\n", stderr); abort(); }
    return p;
}
void *zalloc(size_t bytes) { return must(calloc(1, bytes ? bytes : 1)); }

char *copy_str(const char *s) {
    size_t n = strlen(s) + 1;
    return memcpy(zalloc(n), s, n);
}

static char *vformat(const char *fmt, va_list args, size_t *len) {
    va_list again;
    va_copy(again, args);
    int n = vsnprintf(NULL, 0, fmt, args);
    char *s = zalloc((size_t)(n < 0 ? 0 : n) + 1);
    if (n > 0) vsnprintf(s, (size_t)n + 1, fmt, again);
    va_end(again);
    if (len) *len = n < 0 ? 0 : (size_t)n;
    return s;
}
char *format(const char *fmt, ...) {
    va_list args;
    va_start(args, fmt);
    char *s = vformat(fmt, args, NULL);
    va_end(args);
    return s;
}

void put(Buf *b, const void *data, size_t n) {
    if (b->n + n + 1 > b->cap) {
        b->cap = (b->n + n + 1) * 2;
        b->p = must(realloc(b->p, b->cap));
    }
    if (n) memcpy(b->p + b->n, data, n);
    b->n += n;
    b->p[b->n] = 0;
}
void puts_(Buf *b, const char *s) { put(b, s, strlen(s)); }
void putf(Buf *b, const char *fmt, ...) {
    va_list args;
    va_start(args, fmt);
    size_t n;
    char *s = vformat(fmt, args, &n);
    va_end(args);
    put(b, s, n);
    free(s);
}
void put_json(Buf *b, const char *s) {
    put(b, "\"", 1);
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') { put(b, "\\", 1); put(b, s, 1); }
        else if (c < 32) putf(b, "\\u%04x", c);
        else put(b, s, 1);
    }
    put(b, "\"", 1);
}

// ---- Threads --------------------------------------------------------------------------------

#ifdef _WIN32
struct Lock { SRWLOCK lock; CONDITION_VARIABLE wake; };
void lock(Lock *l) { AcquireSRWLockExclusive(&l->lock); }
void unlock(Lock *l) { ReleaseSRWLockExclusive(&l->lock); }
void wait_on(Lock *l, int ms) { SleepConditionVariableSRW(&l->wake, &l->lock, ms < 0 ? INFINITE : (DWORD)ms, 0); }
void wake_all(Lock *l) { WakeAllConditionVariable(&l->wake); }
Lock *lock_new(void) { return zalloc(sizeof(Lock)); } // both start as zeros
double now_ms(void) {
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    return (double)t.QuadPart * 1000 / (double)f.QuadPart;
}
void sleep_ms(double ms) { Sleep(ms > 0 ? (DWORD)(ms + .5) : 0); }
int cores(void) { SYSTEM_INFO i; GetSystemInfo(&i); return (int)i.dwNumberOfProcessors; }
#else
struct Lock { pthread_mutex_t lock; pthread_cond_t wake; };
Lock *lock_new(void) {
    Lock *l = zalloc(sizeof *l);
    pthread_mutex_init(&l->lock, NULL);
#ifdef __APPLE__
    pthread_cond_init(&l->wake, NULL);
#else
    pthread_condattr_t steady;
    pthread_condattr_init(&steady);
    pthread_condattr_setclock(&steady, CLOCK_MONOTONIC);
    pthread_cond_init(&l->wake, &steady);
    pthread_condattr_destroy(&steady);
#endif
    return l;
}
void lock(Lock *l) { pthread_mutex_lock(&l->lock); }
void unlock(Lock *l) { pthread_mutex_unlock(&l->lock); }
void wait_on(Lock *l, int ms) {
    if (ms < 0) { pthread_cond_wait(&l->wake, &l->lock); return; }
#ifdef __APPLE__
    struct timespec t = { ms / 1000, ms % 1000 * 1000000L };
    pthread_cond_timedwait_relative_np(&l->wake, &l->lock, &t);
#else
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    t.tv_nsec += ms % 1000 * 1000000L;
    t.tv_sec += ms / 1000 + t.tv_nsec / 1000000000L;
    t.tv_nsec %= 1000000000L;
    pthread_cond_timedwait(&l->wake, &l->lock, &t);
#endif
}
void wake_all(Lock *l) { pthread_cond_broadcast(&l->wake); }
double now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1000 + (double)t.tv_nsec / 1e6;
}
void sleep_ms(double ms) {
    if (ms <= 0) return;
    struct timespec t = { (time_t)(ms / 1000), (long)((ms - (double)(time_t)(ms / 1000) * 1000) * 1e6) };
    nanosleep(&t, NULL);
}
int cores(void) { long n = sysconf(_SC_NPROCESSORS_ONLN); return n < 1 ? 1 : (int)n; }
#endif

typedef struct { void (*run)(void *); void *arg; } Start;
#ifdef _WIN32
static unsigned __stdcall thread_main(void *p) {
#else
static void *thread_main(void *p) {
#endif
    Start s = *(Start *)p;
    free(p);
    s.run(s.arg);
    return 0;
}
void spawn_thread(void (*run)(void *), void *arg) {
    Start *s = zalloc(sizeof *s);
    *s = (Start){ run, arg };
#ifdef _WIN32
    HANDLE t = (HANDLE)_beginthreadex(NULL, 0, thread_main, s, 0, NULL);
    if (t) CloseHandle(t);
    else { free(s); run(arg); }
#else
    pthread_t t;
    if (pthread_create(&t, NULL, thread_main, s) == 0) pthread_detach(t);
    else { free(s); run(arg); }
#endif
}

void once(atomic_int *state, void (*fn)(void)) {
    int none = 0;
    if (atomic_load_explicit(state, memory_order_acquire) == 2) return;
    if (atomic_compare_exchange_strong(state, &none, 1)) {
        fn();
        atomic_store_explicit(state, 2, memory_order_release);
    } else while (atomic_load_explicit(state, memory_order_acquire) != 2) sleep_ms(1);
}

// One set of helpers for all callers. A caller works on its own job too, so nested and simultaneous calls cannot lock up.
typedef struct Job { void (*work)(void *, int, int); void *ctx; int n, step, next, busy; struct Job *more; } Job;
static Job *jobs;
static Lock *jobs_lock;

static bool take(Job *j, int *from, int *to) { // with the lock held
    if (j->next >= j->n) return false;
    *from = j->next;
    j->next = *to = j->n - j->next > j->step ? j->next + j->step : j->n;
    return true;
}
static void helper(void *unused) {
    (void)unused;
    lock(jobs_lock);
    for (;;) {
        Job *j = jobs;
        int from, to;
        while (j && !take(j, &from, &to)) j = j->more;
        if (!j) { wait_on(jobs_lock, -1); continue; }
        j->busy++;
        do {
            unlock(jobs_lock);
            j->work(j->ctx, from, to);
            lock(jobs_lock);
        } while (take(j, &from, &to));
        if (--j->busy == 0) wake_all(jobs_lock);
    }
}
static void start_helpers(void) {
    jobs_lock = lock_new();
    for (int i = 1; i < cores() && i < 32; i++) spawn_thread(helper, NULL);
}
void parallel(int n, int least, void (*work)(void *ctx, int from, int to), void *ctx) {
    if (n <= 0) return;
    if (n <= least) { work(ctx, 0, n); return; }
    static atomic_int started;
    once(&started, start_helpers);
    int step = n / (cores() * 3);
    Job j = { work, ctx, n, step < least ? least : step, 0, 0, NULL };
    int from, to;
    lock(jobs_lock);
    Job **end = &jobs;
    while (*end) end = &(*end)->more;
    *end = &j;
    wake_all(jobs_lock);
    while (take(&j, &from, &to)) {
        unlock(jobs_lock);
        work(ctx, from, to);
        lock(jobs_lock);
    }
    while (j.busy) wait_on(jobs_lock, -1);
    for (end = &jobs; *end != &j; end = &(*end)->more) {}
    *end = j.more;
    unlock(jobs_lock);
}

// ---- Files ----------------------------------------------------------------------------------

#ifdef _WIN32
wchar_t *wide(const char *s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    wchar_t *w = zalloc((size_t)(n + 1) * sizeof *w);
    MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);
    return w;
}
char *narrow(const wchar_t *w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, NULL, 0, NULL, NULL);
    char *s = zalloc((size_t)n + 1);
    WideCharToMultiByte(CP_UTF8, 0, w, -1, s, n, NULL, NULL);
    return s;
}
bool file_info(const char *path, FileInfo *out) {
    wchar_t *w = wide(path);
    WIN32_FILE_ATTRIBUTE_DATA a;
    bool ok = GetFileAttributesExW(w, GetFileExInfoStandard, &a);
    free(w);
    if (!ok) return false;
    *out = (FileInfo){ (int64_t)((uint64_t)a.nFileSizeHigh << 32 | a.nFileSizeLow),
        (int64_t)(((uint64_t)a.ftLastWriteTime.dwHighDateTime << 32 | a.ftLastWriteTime.dwLowDateTime) / 10000),
        a.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY };
    return true;
}
FILE *file_open(const char *path, const char *mode) {
    wchar_t *w = wide(path), m[8] = { 0 };
    for (int i = 0; i < 5 && mode[i]; i++) m[i] = (wchar_t)mode[i];
    wcscat(m, L"N");
    FILE *f = _wfopen(w, m);
    free(w);
    return f;
}
bool make_dir(const char *path) {
    wchar_t *w = wide(path);
    bool ok = CreateDirectoryW(w, NULL);
    free(w);
    return ok;
}
bool remove_file(const char *path) {
    wchar_t *w = wide(path);
    bool ok = DeleteFileW(w);
    free(w);
    return ok;
}
bool replace_file(const char *from, const char *to) {
    wchar_t *a = wide(from), *b = wide(to);
    bool ok = MoveFileExW(a, b, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
    free(a);
    free(b);
    return ok;
}
char *program_path(void) {
    wchar_t w[4096] = { 0 };
    GetModuleFileNameW(NULL, w, 4095);
    return narrow(w);
}
char *env(const char *name) {
    wchar_t *w = wide(name), *v = _wgetenv(w);
    free(w);
    return v && *v ? narrow(v) : NULL;
}
#else
bool file_info(const char *path, FileInfo *out) {
    struct stat s;
    if (stat(path, &s) != 0) return false;
#ifdef __APPLE__
    int64_t ms = (int64_t)s.st_mtimespec.tv_sec * 1000 + s.st_mtimespec.tv_nsec / 1000000;
#else
    int64_t ms = (int64_t)s.st_mtim.tv_sec * 1000 + s.st_mtim.tv_nsec / 1000000;
#endif
    *out = (FileInfo){ s.st_size, ms, S_ISDIR(s.st_mode) };
    return true;
}
FILE *file_open(const char *path, const char *mode) {
    char m[8] = { 0 };
    snprintf(m, sizeof m, "%se", mode);
    return fopen(path, m);
}
bool make_dir(const char *path) { return mkdir(path, 0755) == 0; }
bool remove_file(const char *path) { return unlink(path) == 0; }
bool replace_file(const char *from, const char *to) { return rename(from, to) == 0; }
char *program_path(void) {
    char p[4096] = { 0 };
#ifdef __APPLE__
    uint32_t n = sizeof p - 1;
    _NSGetExecutablePath(p, &n);
#else
    if (readlink("/proc/self/exe", p, sizeof p - 1) < 0) return copy_str("");
#endif
    return copy_str(p);
}
char *env(const char *name) { const char *v = getenv(name); return v && *v ? copy_str(v) : NULL; }
#endif

bool make_dirs(const char *path) {
    char *p = copy_str(path);
    for (char *c = p + 1; *c; c++) {
        if (*c != '/' && *c != '\\') continue;
        char was = *c;
        *c = 0;
        make_dir(p);
        *c = was;
    }
    make_dir(p);
    free(p);
    FileInfo i;
    return file_info(path, &i) && i.dir;
}

char *cache_dir(void) {
    char *set = env("CRIMSON_CACHE_DIR"), *dir;
    if (set) return set;
#ifdef _WIN32
    char *root = env("LOCALAPPDATA");
    dir = format("%s/Crimson/cache", root ? root : "C:/Windows/Temp");
#else
    char *root = env("XDG_CACHE_HOME"), *home = env("HOME");
    dir = root && *root == '/' ? format("%s/crimson", root) : format("%s/.cache/crimson", home ? home : "/tmp");
    free(home);
#endif
    free(root);
    return dir;
}

// ---- Programs -------------------------------------------------------------------------------

#ifdef _WIN32
struct Proc { HANDLE process, job, in, out, err; }; // the job holds what the program starts itself

// The way programs of the Microsoft C library take their command line apart again.
static void quote(Buf *b, const char *a) {
    if (b->n) put(b, " ", 1);
    if (*a && !strpbrk(a, " \t\n\v\"")) { puts_(b, a); return; }
    put(b, "\"", 1);
    for (;; a++) {
        size_t slashes = 0;
        while (*a == '\\') { a++; slashes++; }
        if (!*a || *a == '"') slashes *= 2;
        while (slashes--) put(b, "\\", 1);
        if (!*a) break;
        if (*a == '"') put(b, "\\", 1);
        put(b, a, 1);
    }
    put(b, "\"", 1);
}
// Start the selected executable directly. Project and clip names are arguments, never command text.
bool terminal(const char *dir, const J *args) {
    if (!*dir || !args || args->type != J_LIST || !*str(args->child)) return false;
    Buf line = { 0 };
    for (const J *a = args->child; a; a = a->next) quote(&line, str(a));
    wchar_t *exe = wide(str(args->child)), *cwd = wide(dir), *command = wide(line.p);
    STARTUPINFOW start = { .cb = sizeof start };
    PROCESS_INFORMATION child = { 0 };
    bool ok = exe && cwd && command && CreateProcessW(exe, command, NULL, NULL, FALSE, CREATE_NEW_CONSOLE, NULL, cwd, &start, &child);
    if (ok) { CloseHandle(child.hThread); CloseHandle(child.hProcess); }
    free(exe);
    free(cwd);
    free(command);
    free(line.p);
    return ok;
}
static bool pipe_pair(HANDLE *ours, HANDLE *theirs, bool into) {
    SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, FALSE };
    HANDLE r, w;
    if (!CreatePipe(&r, &w, &sa, 1 << 20)) return false;
    *ours = into ? w : r;
    *theirs = into ? r : w;
    SetHandleInformation(*theirs, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT);
    return true;
}
Proc *run(const char *const *argv, int pipes) {
    Buf line = { 0 };
    for (int i = 0; argv[i]; i++) quote(&line, argv[i]);
    wchar_t *command = wide(line.p ? line.p : "");
    free(line.p);
    Proc *p = zalloc(sizeof *p);
    SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, TRUE };
    HANDLE none = CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, NULL);
    HANDLE theirs[3] = { none, none, none };
    bool ok = none != INVALID_HANDLE_VALUE && (!(pipes & P_IN) || pipe_pair(&p->in, &theirs[0], true))
        && (!(pipes & P_OUT) || pipe_pair(&p->out, &theirs[1], false)) && (!(pipes & P_ERR) || pipe_pair(&p->err, &theirs[2], false));
    // Only these handles go to the program, so another one starting at the same time cannot keep a pipe open.
    HANDLE give[4];
    DWORD count = 0;
    give[count++] = none;
    for (int i = 0; i < 3; i++) if (theirs[i] != none) give[count++] = theirs[i];
    SIZE_T size = 0;
    InitializeProcThreadAttributeList(NULL, 2, 0, &size);
    LPPROC_THREAD_ATTRIBUTE_LIST list = zalloc(size);
    PROCESS_INFORMATION child = { 0 };
    p->job = CreateJobObjectW(NULL, NULL);
    if (ok && p->job && InitializeProcThreadAttributeList(list, 2, 0, &size)) {
        UpdateProcThreadAttribute(list, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, give, count * sizeof *give, NULL, NULL);
        UpdateProcThreadAttribute(list, 0, PROC_THREAD_ATTRIBUTE_JOB_LIST, &p->job, sizeof p->job, NULL, NULL);
        STARTUPINFOEXW s = { .StartupInfo = { .cb = sizeof s, .dwFlags = STARTF_USESTDHANDLES,
            .hStdInput = theirs[0], .hStdOutput = theirs[1], .hStdError = theirs[2] }, .lpAttributeList = list };
        ok = CreateProcessW(NULL, command, NULL, NULL, TRUE, EXTENDED_STARTUPINFO_PRESENT | CREATE_NO_WINDOW, NULL, NULL, &s.StartupInfo, &child);
        DeleteProcThreadAttributeList(list);
    } else ok = false;
    free(list);
    free(command);
    for (DWORD i = 0; i < count; i++) if (give[i] != INVALID_HANDLE_VALUE) CloseHandle(give[i]);
    if (ok) {
        CloseHandle(child.hThread);
        p->process = child.hProcess;
        return p;
    }
    if (p->in) CloseHandle(p->in);
    if (p->out) CloseHandle(p->out);
    if (p->err) CloseHandle(p->err);
    if (p->job) CloseHandle(p->job);
    free(p);
    return NULL;
}
static size_t read_some(HANDLE h, void *dst, size_t n) {
    DWORD got = 0;
    return h && ReadFile(h, dst, n > 1 << 24 ? 1 << 24 : (DWORD)n, &got, NULL) ? got : 0;
}
bool proc_write(Proc *p, const void *src, size_t n) {
    for (const uint8_t *s = src; n;) {
        DWORD put = 0;
        if (!p->in || !WriteFile(p->in, s, n > 1 << 24 ? 1 << 24 : (DWORD)n, &put, NULL)) return false;
        s += put;
        n -= put;
    }
    return true;
}
void proc_close_in(Proc *p) { if (p->in) CloseHandle(p->in); p->in = NULL; }
// Chocolatey's ffmpeg.exe, for one, only starts the real one, which would go on alone.
void proc_kill(Proc *p) { TerminateJobObject(p->job, 1); }
bool proc_over(Proc *p) { return WaitForSingleObject(p->process, 0) != WAIT_TIMEOUT; }
int proc_end(Proc *p) {
    proc_close_in(p);
    if (p->out) CloseHandle(p->out);
    if (p->err) CloseHandle(p->err);
    DWORD code = 1;
    WaitForSingleObject(p->process, INFINITE);
    GetExitCodeProcess(p->process, &code);
    CloseHandle(p->process);
    CloseHandle(p->job);
    free(p);
    return (int)code;
}
static bool comes(HANDLE h, int ms) { // Windows cannot wait for a pipe
    DWORD there = 0;
    for (double end = now_ms() + ms; ms >= 0 && PeekNamedPipe(h, NULL, 0, NULL, &there, NULL) && !there; Sleep(1)) if (now_ms() > end) return false;
    return true;
}
bool proc_wait(Proc *p, int ms) { return comes(p->out, ms); }
#else
struct Proc { pid_t pid; int in, out, err; Buf said; size_t told; }; // `said` was read from `err` while waiting for `out`

static bool pipe_pair(int *ours, int *theirs, bool into) {
    int ends[2];
#ifdef __APPLE__
    if (pipe(ends) != 0) return false;
    fcntl(ends[0], F_SETFD, FD_CLOEXEC);
    fcntl(ends[1], F_SETFD, FD_CLOEXEC);
#else
    if (pipe2(ends, O_CLOEXEC) != 0) return false;
#endif
    *ours = ends[into];
    *theirs = ends[!into];
    return true;
}
Proc *run(const char *const *argv, int pipes) {
    // A program that ends early must not end Crimson when it is still being written to.
    struct sigaction now;
    if (sigaction(SIGPIPE, NULL, &now) == 0 && now.sa_handler == SIG_DFL) signal(SIGPIPE, SIG_IGN);
    Proc *p = zalloc(sizeof *p);
    int theirs[3] = { -1, -1, -1 };
    p->in = p->out = p->err = -1;
    bool ok = (!(pipes & P_IN) || pipe_pair(&p->in, &theirs[0], true)) && (!(pipes & P_OUT) || pipe_pair(&p->out, &theirs[1], false))
        && (!(pipes & P_ERR) || pipe_pair(&p->err, &theirs[2], false));
#ifdef F_SETPIPE_SZ // more room for pictures; messages do without, as all pipes of a user share 64 MB
    if (p->in >= 0) fcntl(p->in, F_SETPIPE_SZ, 1 << 20);
    if (p->out >= 0) fcntl(p->out, F_SETPIPE_SZ, 1 << 20);
#endif
    posix_spawn_file_actions_t files;
    posix_spawnattr_t how;
    sigset_t normal, open;
    posix_spawn_file_actions_init(&files);
    posix_spawnattr_init(&how);
    sigemptyset(&normal);
    sigaddset(&normal, SIGPIPE);
    sigemptyset(&open);
    posix_spawnattr_setsigdefault(&how, &normal);
    posix_spawnattr_setsigmask(&how, &open);
    posix_spawnattr_setflags(&how, POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK);
    for (int i = 0; i < 3; i++) {
        if (theirs[i] >= 0) posix_spawn_file_actions_adddup2(&files, theirs[i], i);
        else posix_spawn_file_actions_addopen(&files, i, "/dev/null", i ? O_WRONLY : O_RDONLY, 0);
    }
    ok = ok && posix_spawnp(&p->pid, argv[0], &files, &how, (char *const *)argv, environ) == 0;
    posix_spawn_file_actions_destroy(&files);
    posix_spawnattr_destroy(&how);
    for (int i = 0; i < 3; i++) if (theirs[i] >= 0) close(theirs[i]);
    if (ok) return p;
    if (p->in >= 0) close(p->in);
    if (p->out >= 0) close(p->out);
    if (p->err >= 0) close(p->err);
    free(p);
    return NULL;
}
static size_t read_some(int fd, void *dst, size_t n) {
    ssize_t got;
    do got = fd < 0 ? 0 : read(fd, dst, n); while (got < 0 && errno == EINTR);
    return got < 0 ? 0 : (size_t)got;
}
bool proc_write(Proc *p, const void *src, size_t n) {
    for (const uint8_t *s = src; n;) {
        ssize_t put = p->in < 0 ? -1 : write(p->in, s, n);
        if (put < 0 && p->in >= 0 && errno == EINTR) continue;
        if (put <= 0) return false;
        s += put;
        n -= (size_t)put;
    }
    return true;
}
void proc_close_in(Proc *p) { if (p->in >= 0) close(p->in); p->in = -1; }
void proc_kill(Proc *p) { kill(p->pid, SIGKILL); }
bool proc_over(Proc *p) {
    siginfo_t it = { 0 };
    return waitid(P_PID, (id_t)p->pid, &it, WEXITED | WNOHANG | WNOWAIT) != 0 || it.si_pid != 0;
}
int proc_end(Proc *p) {
    proc_close_in(p);
    if (p->out >= 0) close(p->out);
    if (p->err >= 0) close(p->err);
    int status = 0;
    pid_t done;
    do done = waitpid(p->pid, &status, 0); while (done < 0 && errno == EINTR);
    free(p->said.p);
    free(p);
    return done > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
/// A program that cannot get rid of its messages does not go on either: the pipe for them only holds 8 KB when this user
/// has many open.
bool proc_wait(Proc *p, int ms) {
    struct pollfd both[2] = { { .fd = p->out, .events = POLLIN }, { .fd = p->err, .events = POLLIN } };
    while (p->err >= 0) {
        int is = poll(both, 2, ms);
        if (is < 0 && errno == EINTR) continue;
        if (is <= 0) return is < 0;
        char part[4096];
        size_t got = both[1].revents ? read_some(p->err, part, sizeof part) : 0;
        if (got) put(&p->said, part, got);
        else if (both[1].revents) both[1].fd = -1; // it said all
        if (both[0].revents) break;
    }
    return true;
}
#endif

size_t proc_read(Proc *p, void *dst, size_t n) {
    size_t done = 0, got = 1;
    while (done < n && got) {
#ifndef _WIN32
        proc_wait(p, -1);
#endif
        done += got = read_some(p->out, (uint8_t *)dst + done, n - done);
    }
    return done;
}
size_t proc_read_err(Proc *p, void *dst, size_t n, int ms) {
#ifdef _WIN32
    if (!comes(p->err, ms)) return 0;
#else
    if (p->told < p->said.n) {
        if (n > p->said.n - p->told) n = p->said.n - p->told;
        memcpy(dst, p->said.p + p->told, n);
        p->told += n;
        if (p->told == p->said.n) p->told = p->said.n = 0;
        return n;
    }
    struct pollfd it = { .fd = p->err, .events = POLLIN };
    int is;
    do is = p->err < 0 ? 0 : poll(&it, 1, ms); while (is < 0 && errno == EINTR);
    if (is <= 0) return 0;
#endif
    return read_some(p->err, dst, n);
}

char *run_text(const char *const *argv, size_t *len) {
    Proc *p = run(argv, P_OUT);
    if (!p) return NULL;
    Buf b = { 0 };
    char part[16384];
    size_t got;
    while ((got = read_some(p->out, part, sizeof part))) put(&b, part, got);
    if (proc_end(p) != 0) { free(b.p); return NULL; }
    if (len) *len = b.n;
    return b.p ? b.p : copy_str("");
}

#ifdef _WIN32
#define PATH_MARK ';'
#define PROGRAM_END ".exe"
#else
#define PATH_MARK ':'
#define PROGRAM_END ""
#endif
static bool can_run(const char *path) {
    FileInfo i;
#ifndef _WIN32
    if (access(path, X_OK) != 0) return false;
#endif
    return file_info(path, &i) && !i.dir;
}
char *find_program(const char *name) {
    char *all = env("PATH");
    for (char *dir = all, *end; dir; dir = end) {
        end = strchr(dir, PATH_MARK);
        if (end) *end++ = 0;
        if (!*dir) continue;
        char *path = format("%s/%s" PROGRAM_END, dir, name);
        if (can_run(path)) { free(all); return path; }
        free(path);
    }
    free(all);
    return NULL;
}
static char *encoder_path, *browser_path;
void configure_tools(const char *encoder, const char *chrome) {
    free(encoder_path);
    free(browser_path);
    encoder_path = *encoder ? copy_str(encoder) : NULL;
    browser_path = *chrome ? copy_str(chrome) : NULL;
}
const char *tool(const char *name) {
    static char *found[2];
    int i = strcmp(name, "ffprobe") == 0;
    if (!i && encoder_path) return encoder_path;
    if (found[i]) return found[i];
    char *set = encoder_path ? copy_str(encoder_path) : env("FFMPEG_BIN"), *end = set ? strrchr(set, '/') : NULL, *path = NULL;
#ifdef _WIN32
    char *back = set ? strrchr(set, '\\') : NULL, *local = env("LOCALAPPDATA");
    if (back > end) end = back;
    // What ran already when winget installed it does not have it on its PATH.
    if (!end && !(path = find_program(name)) && local) path = format("%s/Microsoft/WinGet/Links/%s.exe", local, name);
    free(local);
#endif
    if (end) path = format("%.*s/%s" PROGRAM_END, (int)(end - set), set, name);
    free(set);
    return found[i] = path ? path : copy_str(name); // the same from every thread, so a race only wastes a few bytes
}
bool ffmpeg_has(const char *list, const char *name) {
    static char *known[2];
    char **all = &known[!strcmp(list, "-filters")];
    if (!*all) *all = run_text((const char *[]){ tool("ffmpeg"), "-hide_banner", "-v", "error", list, NULL }, NULL);
    if (!*all) return false;
    char *word = format(" %s ", name);
    bool found = strstr(*all, word);
    free(word);
    return found;
}
char *last_line(char *text) {
    size_t n = strlen(text);
    while (n && strchr("\r\n ", text[n - 1])) text[--n] = 0;
    char *line = text;
    for (char *c = text; *c; c++) if (*c == '\n' && c[1]) line = c + 1;
    return line;
}
const char *browser(void) {
    static _Atomic(char *) found;
    char *known = atomic_load(&found);
    if (known) return known;
    char *path = env("CRIMSON_CHROME");
#ifdef _WIN32
    static const char *const places[][2] = { { "ProgramFiles", "Google/Chrome/Application/chrome.exe" }, { "LOCALAPPDATA", "Google/Chrome/Application/chrome.exe" },
        { "ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe" }, { "ProgramFiles", "Microsoft/Edge/Application/msedge.exe" },
        { "ProgramFiles", "BraveSoftware/Brave-Browser/Application/brave.exe" }, { "LOCALAPPDATA", "Chromium/Application/chrome.exe" } };
    for (size_t i = 0; i < sizeof places / sizeof *places && !path; i++) {
        char *root = env(places[i][0]);
        if (!root) continue;
        path = format("%s/%s", root, places[i][1]);
        free(root);
        if (!can_run(path)) { free(path); path = NULL; }
    }
#else
    static const char *const names[] = { "chromium", "chromium-browser", "google-chrome-stable", "google-chrome", "brave", "brave-browser", "microsoft-edge-stable", "microsoft-edge", "vivaldi-stable", "vivaldi" };
    for (size_t i = 0; i < sizeof names / sizeof *names && !path; i++) path = find_program(names[i]);
#endif
    // Setup can finish while the editor is already open. Only cache a successful lookup.
    if (!path && browser_path && can_run(browser_path)) path = copy_str(browser_path);
    if (path && !atomic_compare_exchange_strong(&found, &known, path)) free(path);
    return atomic_load(&found);
}
char *file_url(const char *path) {
    Buf b = { 0 };
    puts_(&b, *path == '/' ? "file://" : "file:///");
    for (const uint8_t *c = (const uint8_t *)path; *c; c++) {
        if (*c == '\\') put(&b, "/", 1);
        else if ((*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || (*c >= '0' && *c <= '9') || strchr("/-_.~:", *c)) put(&b, c, 1);
        else putf(&b, "%%%02X", *c);
    }
    return b.p;
}
bool browser_picture(const char *url, const char *png, int w, int h) {
    if (!browser()) return false;
    char *dir = cache_dir(), *own = format("--user-data-dir=%s/browser", dir), *size = format("--window-size=%d,%d", w > 500 ? w : 500, h + 200), *to = format("--screenshot=%s", png);
    const char *argv[] = { browser(), "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--force-device-scale-factor=1",
        "--default-background-color=00000000", "--allow-file-access-from-files", own, size, to, url, NULL };
    Proc *p = run(argv, 0);
    bool ok = p && proc_end(p) == 0;
    free(dir);
    free(own);
    free(size);
    free(to);
    FileInfo i;
    return ok && file_info(png, &i) && i.size > 0;
}

// ---- Updates --------------------------------------------------------------------------------

// An MCP server runs for days. The request it waited for stays unread, so the program that has taken this one's place by
// then answers it.
#ifdef _WIN32
static bool file_index(const wchar_t *path, uint64_t *index) {
    BY_HANDLE_FILE_INFORMATION f;
    HANDLE h = CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL);
    bool ok = h != INVALID_HANDLE_VALUE && GetFileInformationByHandle(h, &f);
    if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
    if (ok) *index = (uint64_t)f.nFileIndexHigh << 32 | f.nFileIndexLow;
    return ok;
}
uint64_t crimson_av_follow(void) {
    static wchar_t me[4096];
    static uint64_t was;
    uint64_t now = 0;
    if (!was && (!GetModuleFileNameW(NULL, me, 4095) || !file_index(me, &was))) return 0;
    HANDLE pipes[3] = { GetStdHandle(STD_INPUT_HANDLE), GetStdHandle(STD_OUTPUT_HANDLE), GetStdHandle(STD_ERROR_HANDLE) };
    if (GetFileType(pipes[0]) != FILE_TYPE_PIPE) return 0;
    // Reading nothing waits until there is something, and leaves it there.
    char none;
    DWORD got;
    ReadFile(pipes[0], &none, 0, &got, NULL);
    if (!file_index(me, &now) || now == was) return 0;
    // No process here can become another program, so the new one is a child with the same pipes, and this one only waits.
    for (int i = 0; i < 3; i++) SetHandleInformation(pipes[i], HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT);
    STARTUPINFOW s = { .cb = sizeof s, .dwFlags = STARTF_USESTDHANDLES, .hStdInput = pipes[0], .hStdOutput = pipes[1], .hStdError = pipes[2] };
    PROCESS_INFORMATION child;
    wchar_t *line = _wcsdup(GetCommandLineW());
    // Without a console here, Windows would open one for it.
    if (!CreateProcessW(me, line, NULL, NULL, TRUE, GetConsoleWindow() ? 0 : CREATE_NO_WINDOW, NULL, NULL, &s, &child)) { free(line); return 0; }
    DWORD code = 1;
    WaitForSingleObject(child.hProcess, INFINITE);
    GetExitCodeProcess(child.hProcess, &code);
    ExitProcess(code);
}
#else
static char **g_args;
__attribute__((constructor)) static void keep_args(int n, char **args) { g_args = args; } // glibc and macOS pass them

uint64_t crimson_av_follow(void) {
    static char *me;
    static struct stat was;
    struct stat now;
    // Once the app is replaced, the system would name the old one's new place.
    if (!me) me = program_path();
    if (!was.st_ino && stat(me, &was) != 0) return 0;
    poll(&(struct pollfd){ .fd = STDIN_FILENO, .events = POLLIN }, 1, -1);
    if (stat(me, &now) == 0 && now.st_ino != was.st_ino) execv(me, g_args);
    return 0;
}
#endif
