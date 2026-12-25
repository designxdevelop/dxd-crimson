// The C compiler for Blood on Windows (BLOOD_CC). Blood refuses inline assembly in fetched packages, but <wchar.h> of
// current Windows SDKs brings some in through Clang's own <intrin.h> (anomalyco/blood#214). Blood's desktop package
// needs only wmemchr from that header, to look for a 0, so leave it out for that one file.
// Blood builds for processors with AVX2, so Crimson's own C files do too.
//   clang scripts/blood-cc.c -o scripts/blood-cc.exe
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

int main(void) {
    const wchar_t *rest = GetCommandLineW();
    int quoted = 0;
    while (*rest && (quoted || (*rest != ' ' && *rest != '\t'))) quoted ^= *rest++ == '"';
    size_t room = wcslen(rest) + MAX_PATH + 256;
    wchar_t *line = malloc(room * sizeof *line);
    const wchar_t *named = _wgetenv(L"CRIMSON_CLANG");
    if (!line) return 1;
    const wchar_t *more = wcsstr(rest, L"desktop_win.c") ? L" -D_INC_WCHAR -Dwmemchr(s,c,n)=(wcsnlen(s,n)<(n)?(s):0)"
        : wcsstr(rest, L"native/port/") || wcsstr(rest, L"native\\port\\") ? L" -march=x86-64-v3" : L"";
    const wchar_t *cc = named && wcslen(named) < 90 ? named : L"clang.exe";
    if (wcsstr(rest, L"shell_win.c")) {
        wchar_t path[MAX_PATH];
        DWORD n = GetModuleFileNameW(NULL, path, MAX_PATH);
        if (!n || n >= MAX_PATH || !wcsrchr(path, L'\\')) return 1;
        *wcsrchr(path, L'\\') = 0;
        swprintf(line, room, L"python.exe \"%ls\\ui-pointer.py\" \"%ls\"%ls", path, cc, rest);
    } else swprintf(line, room, L"\"%ls\"%ls%ls", cc, more, rest);
    STARTUPINFOW start = { .cb = sizeof start };
    PROCESS_INFORMATION child;
    if (!CreateProcessW(NULL, line, NULL, NULL, TRUE, 0, NULL, NULL, &start, &child)) {
        fprintf(stderr, "blood-cc: clang.exe did not start (%lu)\n", GetLastError());
        return 1;
    }
    DWORD code = 1;
    WaitForSingleObject(child.hProcess, INFINITE);
    GetExitCodeProcess(child.hProcess, &code);
    return (int)code;
}
