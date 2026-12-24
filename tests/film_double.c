// A Windows executable for each local stand-in in test_films.py. Keep the
// original arguments and the redirected pipes, even when the PATH is empty.
#include <windows.h>
#include <wchar.h>

int main(void) {
    static wchar_t command[32768];
    const wchar_t *rest = GetCommandLineW();
    int quoted = 0;
    while (*rest && (quoted || (*rest != ' ' && *rest != '\t'))) quoted ^= *rest++ == '"';
    if (swprintf(command, 32768, L"%ls%ls", DOUBLE_COMMAND, rest) < 0) return 2;
    STARTUPINFOW start = { .cb = sizeof start };
    PROCESS_INFORMATION child;
    if (!CreateProcessW(NULL, command, NULL, NULL, TRUE, 0, NULL, NULL, &start, &child)) return 2;
    CloseHandle(child.hThread);
    WaitForSingleObject(child.hProcess, INFINITE);
    DWORD code = 2;
    GetExitCodeProcess(child.hProcess, &code);
    CloseHandle(child.hProcess);
    return (int)code;
}
