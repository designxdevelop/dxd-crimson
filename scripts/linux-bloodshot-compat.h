// glibc added arc4random in 2.36. The two Bloodshot plate writers need
// a random suffix for exclusively created temporary files on glibc 2.34.
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>

#if defined(__GLIBC__) && !__GLIBC_PREREQ(2, 36)
static inline uint32_t arc4random(void) {
    uint32_t suffix;
    if (getentropy(&suffix, sizeof suffix) != 0) abort();
    return suffix;
}
#endif
