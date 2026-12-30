// Conversion for drivers missing the native float16 packing instructions.
// The four channels in a UI item still occupy exactly two u32 fields.
fn crimsonExpandWord(word: u32) -> f32 {
    let s = (word & 0x8000u) << 16u;
    let e = (word >> 10u) & 31u;
    let m = word & 1023u;
    if (e == 0u) {
        return bitcast<f32>(s | bitcast<u32>(f32(m) * 0x1p-24));
    }
    let exponent = select(e + 112u, 255u, e == 31u);
    return bitcast<f32>(s | (exponent << 23u) | (m << 13u));
}
fn crimsonExpand(word: u32) -> vec2f {
    return vec2f(crimsonExpandWord(word), crimsonExpandWord(word >> 16u));
}
fn crimsonNarrowWord(value: f32) -> u32 {
    let word = bitcast<u32>(value);
    let s = (word >> 16u) & 0x8000u;
    let x = word & 0x7fffffffu;
    if (x >= 0x47800000u) {
        return s | select(0x7c00u, 0x7e00u, x > 0x7f800000u);
    }
    if (x < 0x38800000u) {
        // At 0.5 the f32 step equals the f16 subnormal spacing, 2^-24.
        return s | (bitcast<u32>(bitcast<f32>(x) + 0.5) - 0x3f000000u);
    }
    // Round a normal value to nearest, breaking ties toward an even mantissa.
    return s | ((x - 0x38000000u + 0xfffu + ((x >> 13u) & 1u)) >> 13u);
}
fn crimsonNarrow(value: vec2f) -> u32 {
    return crimsonNarrowWord(value.x) | (crimsonNarrowWord(value.y) << 16u);
}
