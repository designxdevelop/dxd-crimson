#include "port.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef struct Block { struct Block *next; size_t used, size; _Alignas(16) char data[]; } Block;
typedef struct { const char *p, *end; Block *blocks; int depth; } Parse;

static void *take(Parse *s, size_t n) {
    n = (n + 15) & ~(size_t)15;
    if (!s->blocks || s->blocks->size - s->blocks->used < n) {
        size_t size = n > 65536 ? n : 65536;
        Block *b = zalloc(sizeof(Block) + size);
        b->size = size;
        b->next = s->blocks;
        s->blocks = b;
    }
    void *out = s->blocks->data + s->blocks->used;
    s->blocks->used += n;
    return out;
}

static void space(Parse *s) {
    while (s->p < s->end && (*s->p == ' ' || *s->p == '\n' || *s->p == '\t' || *s->p == '\r')) s->p++;
}

static int hex4(Parse *s) {
    int v = 0;
    if (s->end - s->p < 4) return -1;
    for (int i = 0; i < 4; i++) {
        char c = *s->p++;
        v = v * 16 + (c >= '0' && c <= '9' ? c - '0' : (c | 32) >= 'a' && (c | 32) <= 'f' ? (c | 32) - 'a' + 10 : -65536);
    }
    return v;
}

static const char *text(Parse *s) {
    if (s->p >= s->end || *s->p != '"') return NULL;
    const char *close = ++s->p;
    while (close < s->end && *close != '"') close += *close == '\\' ? 2 : 1;
    if (close >= s->end) return NULL;
    char *out = take(s, (size_t)(close - s->p) + 1), *o = out; // an escape is never shorter than what it stands for
    while (s->p < close) {
        char c = *s->p++;
        if (c != '\\') { *o++ = c; continue; }
        c = *s->p++;
        if (c == 'u') {
            int v = hex4(s);
            if (v >= 0xd800 && v < 0xdc00 && close - s->p >= 6 && s->p[0] == '\\' && s->p[1] == 'u') {
                s->p += 2;
                int low = hex4(s);
                if (low < 0xdc00 || low > 0xdfff) return NULL;
                v = 0x10000 + ((v - 0xd800) << 10) + (low - 0xdc00);
            }
            if (v < 0) return NULL;
            if (v >= 0xd800 && v < 0xe000) v = 0xfffd;
            if (v < 0x80) *o++ = (char)v;
            else if (v < 0x800) { *o++ = (char)(0xc0 | v >> 6); *o++ = (char)(0x80 | (v & 63)); }
            else if (v < 0x10000) { *o++ = (char)(0xe0 | v >> 12); *o++ = (char)(0x80 | (v >> 6 & 63)); *o++ = (char)(0x80 | (v & 63)); }
            else { *o++ = (char)(0xf0 | v >> 18); *o++ = (char)(0x80 | (v >> 12 & 63)); *o++ = (char)(0x80 | (v >> 6 & 63)); *o++ = (char)(0x80 | (v & 63)); }
        } else {
            const char *at = strchr("n\nt\tr\rb\bf\f\"\"\\\\//", c); // pairs: the letter, then what it means
            if (!at || !c) return NULL;
            *o++ = at[1];
        }
    }
    s->p = close + 1;
    return out;
}

static bool value(Parse *s, J *v) {
    space(s);
    if (s->p >= s->end) return false;
    char c = *s->p;
    if (c == '{' || c == '[') {
        if (++s->depth > 128) return false;
        s->p++;
        v->type = c == '{' ? J_DICT : J_LIST;
        J **tail = &v->child;
        space(s);
        if (s->p < s->end && *s->p == c + 2) { s->p++; s->depth--; return true; }
        for (;;) {
            J *item = take(s, sizeof(J));
            space(s);
            if (c == '{') {
                if (!(item->key = text(s))) return false;
                space(s);
                if (s->p >= s->end || *s->p++ != ':') return false;
            }
            if (!value(s, item)) return false;
            *tail = item;
            tail = &item->next;
            v->count++;
            space(s);
            if (s->p >= s->end) return false;
            char next = *s->p++;
            if (next == c + 2) { s->depth--; return true; }
            if (next != ',') return false;
        }
    }
    if (c == '"') { v->type = J_STR; return (v->str = text(s)) != NULL; }
    size_t left = (size_t)(s->end - s->p);
    if (left >= 4 && !memcmp(s->p, "true", 4)) { v->type = J_TRUE; s->p += 4; return true; }
    if (left >= 5 && !memcmp(s->p, "false", 5)) { v->type = J_FALSE; s->p += 5; return true; }
    if (left >= 4 && !memcmp(s->p, "null", 4)) { v->type = J_NULL; s->p += 4; return true; }
    char digits[64];
    size_t n = 0;
    while (n < left && n < sizeof digits - 1 && s->p[n] && strchr("+-.0123456789eE", s->p[n])) { digits[n] = s->p[n]; n++; }
    digits[n] = 0;
    char *stop;
    v->type = J_NUM;
    v->num = strtod(digits, &stop); // the program never sets a locale, so this always reads a point
    s->p += n;
    return n && !*stop && isfinite(v->num);
}

bool doc_read(Doc *d, const uint8_t *json, size_t len) {
    Parse s = { .p = (const char *)json, .end = (const char *)json + len };
    J *root = take(&s, sizeof(J));
    bool ok = value(&s, root);
    space(&s);
    ok = ok && s.p == s.end;
    *d = (Doc){ root, s.blocks };
    if (!ok) doc_free(d);
    return ok;
}

void doc_free(Doc *d) {
    for (Block *b = d->blocks, *next; b; b = next) { next = b->next; free(b); }
    *d = (Doc){0};
}

const J *get(const J *d, const char *key) {
    if (!d || d->type != J_DICT) return NULL;
    for (const J *v = d->child; v; v = v->next) if (!strcmp(v->key, key)) return v;
    return NULL;
}
bool numeric(const J *v) { return v && (v->type == J_NUM || v->type == J_TRUE || v->type == J_FALSE); }
double num(const J *v, double fallback) { return numeric(v) ? v->type == J_NUM ? v->num : v->type == J_TRUE : fallback; }
const char *str(const J *v) { return v && v->type == J_STR ? v->str : ""; }
