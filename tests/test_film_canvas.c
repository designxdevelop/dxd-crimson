// Use the same webgpu.h as the renderer without requiring a GPU in CI.
#include "../scripts/portable-bloodshot-canvas.h"
#include <assert.h>
#include <string.h>

static WGPULimits device_limits = WGPU_LIMITS_INIT;

WGPUStatus wgpuDeviceGetLimits(WGPUDevice device, WGPULimits *limits) {
    (void)device;
    *limits = device_limits;
    return WGPUStatus_Success;
}

int main(void) {
    const uint64_t mib = 1ull << 20;
    char error[256] = "";
    WGPULimits want = WGPU_LIMITS_INIT;
    device_limits.maxBufferSize = 256 * mib;
    device_limits.maxStorageBufferBindingSize = 128 * mib;
    crimson_request_canvas(&device_limits, &want);
    assert(want.maxStorageBufferBindingSize == WGPU_LIMIT_U64_UNDEFINED);
    assert(crimson_canvas_fits(NULL, 3840, 2160, error, sizeof error));
    assert(!crimson_canvas_fits(NULL, 4096, 2160, error, sizeof error));
    assert(strstr(error, "135.0 MiB") && strstr(error, "3840x2160"));
    device_limits.maxStorageBufferBindingSize = 135 * mib;
    crimson_request_canvas(&device_limits, &want);
    assert(want.maxStorageBufferBindingSize == 135 * mib);
    assert(want.maxBufferSize == WGPU_LIMIT_U64_UNDEFINED);
    assert(crimson_canvas_fits(NULL, 4096, 2160, error, sizeof error));
    assert(crimson_canvas_fits(NULL, 2160, 4096, error, sizeof error));
    device_limits.maxStorageBufferBindingSize = 1024 * mib;
    crimson_request_canvas(&device_limits, &want);
    assert(want.maxStorageBufferBindingSize == 256 * mib);
    assert(!crimson_canvas_fits(NULL, 8192, 4320, error, sizeof error));
    device_limits.maxBufferSize = 2048 * mib;
    crimson_request_canvas(&device_limits, &want);
    assert(want.maxStorageBufferBindingSize == 540 * mib && want.maxBufferSize == 540 * mib);
    assert(crimson_canvas_fits(NULL, 8192, 4320, error, sizeof error));
    return 0;
}
