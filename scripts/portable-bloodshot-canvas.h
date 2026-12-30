// The default 128 MiB WebGPU binding fits UHD, but a 4096 x 2160 Film
// frame needs 135 MiB per RGBA32Float shutter buffer. Ask for the device's
// supported limit up to Crimson's largest canvas. No buffers are allocated
// until a shot actually requests them.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <webgpu/webgpu.h>

#define CRIMSON_CANVAS_BYTES (8192ull * 4320ull * 16ull)

static inline uint64_t crimson_binding_bytes(const WGPULimits *limits) {
  uint64_t bytes = limits->maxStorageBufferBindingSize;
  if (limits->maxBufferSize < bytes) bytes = limits->maxBufferSize;
  return bytes;
}

static inline void crimson_request_canvas(const WGPULimits *adapter, WGPULimits *want) {
  uint64_t bytes = crimson_binding_bytes(adapter);
  if (bytes <= (128ull << 20)) return;
  if (bytes > CRIMSON_CANVAS_BYTES) bytes = CRIMSON_CANVAS_BYTES;
  want->maxStorageBufferBindingSize = bytes;
  if (bytes > (256ull << 20)) want->maxBufferSize = bytes;
}

static inline bool crimson_canvas_fits(WGPUDevice device, uint32_t w, uint32_t h,
                                       char *error, size_t cap) {
  const uint64_t bytes = (uint64_t)w * h * 16;
  if (bytes <= (128ull << 20)) return true;
  WGPULimits limits = WGPU_LIMITS_INIT;
  if (wgpuDeviceGetLimits(device, &limits) != WGPUStatus_Success) {
    snprintf(error, cap, "Cannot check the GPU limit for %ux%u. Try 3840x2160.", w, h);
    return false;
  }
  uint64_t available = crimson_binding_bytes(&limits);
  if (bytes <= available) return true;
  snprintf(error, cap,
           "Film at %ux%u needs %.1f MiB per buffer. This GPU allows %.1f MiB. "
           "Choose a smaller canvas such as 3840x2160.",
           w, h, (double)bytes / 1048576., (double)available / 1048576.);
  return false;
}
