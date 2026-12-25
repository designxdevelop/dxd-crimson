// What Crimson has the Mac's own programs do there, asked for by name in src/platform.blood: title cards, photos as
// PNGs, the file of a font, and API keys. Those are in Windows' Credential Manager; on Linux in the desktop's keyring,
// or in a file only its owner can read where there is no keyring, as on a server.
#define _GNU_SOURCE
#include "port.h"
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <wincred.h>
#else
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

#define SERVICE "com.designxdevelop.crimson"

#ifdef _WIN32
static char *key_read(const char *account) {
    char *name = format(SERVICE "/%s", account), *value = NULL;
    wchar_t *target = wide(name);
    CREDENTIALW *c;
    if (CredReadW(target, CRED_TYPE_GENERIC, 0, &c)) {
        value = format("%.*s", (int)c->CredentialBlobSize, (const char *)c->CredentialBlob);
        CredFree(c);
    }
    free(target);
    free(name);
    return value;
}
static bool key_write(const char *account, const char *value) {
    char *name = format(SERVICE "/%s", account);
    wchar_t *target = wide(name);
    CREDENTIALW c = { .Type = CRED_TYPE_GENERIC, .TargetName = target, .UserName = L"Crimson", .Persist = CRED_PERSIST_LOCAL_MACHINE,
        .CredentialBlob = (BYTE *)value, .CredentialBlobSize = (DWORD)strlen(value) };
    bool ok = *value ? CredWriteW(&c, 0) : CredDeleteW(target, CRED_TYPE_GENERIC, 0) || GetLastError() == ERROR_NOT_FOUND;
    free(target);
    free(name);
    return ok;
}
#else
static char *key_file(const char *account) {
    char *root = env("XDG_CONFIG_HOME"), *home = env("HOME"), *file = NULL;
    if (root && *root == '/') file = format("%s/crimson/keys/%s", root, account);
    else if (home) file = format("%s/.config/crimson/keys/%s", home, account);
    free(root);
    free(home);
    return file;
}
// It may ask for the keyring's password first. Without a screen to do that on, it would wait for ever.
#define KEYRING(verb, ...) (const char *const[]){ "timeout", getenv("WAYLAND_DISPLAY") || getenv("DISPLAY") ? "120" : "20", "secret-tool", verb, __VA_ARGS__ "service", SERVICE, "account", account, NULL }
static char *key_read(const char *account) {
    char *path = key_file(account), room[4097] = { 0 };
    FILE *f = path ? file_open(path, "rb") : NULL;
    free(path);
    if (!f) return run_text(KEYRING("lookup", ), NULL);
    fread(room, 1, sizeof room - 1, f);
    fclose(f);
    return copy_str(room);
}
static bool key_write(const char *account, const char *value) {
    char *path = key_file(account);
    if (!path) return false;
    Proc *p = *value ? run(KEYRING("store", "--label=Crimson API key", ), P_IN) : run(KEYRING("clear", ), 0);
    if (p && *value) proc_write(p, value, strlen(value));
    if (p) proc_end(p);
    // It can say that all is well without a keyring to put the key in.
    char *now = run_text(KEYRING("lookup", ), NULL);
    bool ok = strcmp(now ? now : "", value) == 0;
    if (ok) unlink(path);
    else if (*value) {
        char *part = format("%s.new", path);
        *strrchr(path, '/') = 0;
        make_dirs(path);
        chmod(path, 0700);
        path[strlen(path)] = '/';
        unlink(part);
        int f = open(part, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
        ok = f >= 0 && write(f, value, strlen(value)) == (ssize_t)strlen(value);
        if (f >= 0 && close(f) != 0) ok = false;
        ok = ok && rename(part, path) == 0;
        if (!ok) unlink(part);
        free(part);
    }
    free(now);
    free(path);
    return ok;
}
#endif

/// Returns the length of the reply. That is what went wrong for "card", "photo" and "keep", nothing when all is well.
uint64_t crimson_port(const uint8_t *what, size_t what_len, const uint8_t *request, size_t n, uint8_t *dst, size_t cap) {
    char verb[16] = { 0 }, *reply = NULL;
    memcpy(verb, what, what_len < 15 ? what_len : 15);
    Doc d;
    if (!doc_read(&d, request, n)) return 0;
    const J *q = d.root;
    const char *account = str(get(q, "account"));
    bool named = *account && !strpbrk(account, "/\\.");
    if (!strcmp(verb, "tools")) configure_tools(str(get(q, "path")), str(get(q, "out")));
#ifdef _WIN32
    else if (!strcmp(verb, "terminal")) {
        if (!terminal(str(get(q, "dir")), get(q, "args"))) reply = copy_str("The terminal did not open.");
    }
#endif
    else if (!strcmp(verb, "card")) reply = title_card(get(q, "card"), str(get(q, "out")));
    else if (!strcmp(verb, "photo")) reply = photo_png(str(get(q, "path")), str(get(q, "out")), num(get(q, "most"), 0));
    else if (!strcmp(verb, "font")) reply = font_path(str(get(q, "name")), 700);
    else if (!strcmp(verb, "secret")) reply = named ? key_read(account) : NULL;
    else if (!strcmp(verb, "keep") && !(named && key_write(account, str(get(q, "value"))))) reply = copy_str("The key could not be saved on this computer.");
    doc_free(&d);
    size_t len = reply ? strlen(reply) : 0;
    if (len > cap) len = cap;
    if (len) memcpy(dst, reply, len);
    free(reply);
    return len;
}
