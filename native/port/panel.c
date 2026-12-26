// Native screen recording bridge for Linux and Windows. Ctrl/Cmd tools are native sheets in Blood.
#include "port.h"
#include <string.h>

uint64_t crimson_av_panel(const uint8_t *json, size_t n) {
    Doc d;
    if (!doc_read(&d, json, n)) return 0;
    const char *kind = d.root ? str(get(d.root, "kind")) : "";
    uint64_t able = 0;
    if (!strcmp(kind, "capture")) able = capture(d.root);
    doc_free(&d);
    return able;
}
