// Name: FSR1
// Author: AMD
// Version: 1
// AMD FidelityFX Super Resolution 1 (EASU) in one pass, plus light sharpening limited to the
// colours of the nearest pixels (stands in for RCAS, which needs a second pass).
// Based on the MIT licensed port at https://www.shadertoy.com/view/stXSWB
// Copyright (c) 2021 Advanced Micro Devices, Inc. MIT licence.

#pragma parameter sharpness "Sharpness" 0.40 0.00 1.50 0.05

uniform float sharpness;

vec3 tap(vec2 p) {
    vec2 n = max(u_native_resolution, vec2(1.0));
    return texture2D(u_tex, (clamp(p, vec2(0.0), n - 1.0) + 0.5) / n).rgb;
}

float luma(vec3 c) {
    return c.g + 0.5 * (c.r + c.b);
}

void edge(inout vec2 dir, inout float len, float w, float a, float b, float c, float d, float e) {
    float dx = d - b;
    float dy = e - a;
    float lx = clamp(abs(dx) / max(max(abs(d - c), abs(c - b)), 0.0001), 0.0, 1.0);
    float ly = clamp(abs(dy) / max(max(abs(e - c), abs(c - a)), 0.0001), 0.0, 1.0);
    dir += vec2(dx, dy) * w;
    len += (lx * lx + ly * ly) * w;
}

void add(inout vec4 sum, vec2 off, vec2 dir, vec2 len, float lob, float clp, vec3 c) {
    vec2 v = vec2(dot(off, dir), dot(off, vec2(-dir.y, dir.x))) * len;
    float d2 = min(dot(v, v), clp);
    float b = 0.4 * d2 - 1.0;
    float a = lob * d2 - 1.0;
    float w = (1.5625 * b * b - 0.5625) * a * a;
    sum += vec4(c * w, w);
}

void main() {
    vec2 p = v_uv * max(u_native_resolution, vec2(1.0)) - 0.5;
    vec2 q = floor(p);
    vec2 s = p - q;

    //    b c
    //  e f g h
    //  i j k l
    //    n o
    vec3 b = tap(q + vec2( 0.0, -1.0)), c = tap(q + vec2(1.0, -1.0));
    vec3 e = tap(q + vec2(-1.0,  0.0)), f = tap(q);
    vec3 g = tap(q + vec2( 1.0,  0.0)), h = tap(q + vec2(2.0,  0.0));
    vec3 i = tap(q + vec2(-1.0,  1.0)), j = tap(q + vec2(0.0,  1.0));
    vec3 k = tap(q + vec2( 1.0,  1.0)), l = tap(q + vec2(2.0,  1.0));
    vec3 n = tap(q + vec2( 0.0,  2.0)), o = tap(q + vec2(1.0,  2.0));

    float bL = luma(b), cL = luma(c), eL = luma(e), fL = luma(f), gL = luma(g), hL = luma(h);
    float iL = luma(i), jL = luma(j), kL = luma(k), lL = luma(l), nL = luma(n), oL = luma(o);

    vec4 w = vec4((1.0 - s.x) * (1.0 - s.y), s.x * (1.0 - s.y), (1.0 - s.x) * s.y, s.x * s.y);
    vec2 dir = vec2(0.0);
    float len = 0.0;
    edge(dir, len, w.x, bL, eL, fL, gL, jL);
    edge(dir, len, w.y, cL, fL, gL, hL, kL);
    edge(dir, len, w.z, fL, iL, jL, kL, nL);
    edge(dir, len, w.w, gL, jL, kL, lL, oL);

    float d2 = dot(dir, dir);
    dir = d2 < 0.00003 ? vec2(1.0, 0.0) : dir * inversesqrt(d2);
    len = len * 0.5;
    len *= len;
    float stretch = 1.0 / max(abs(dir.x), abs(dir.y));
    vec2 len2 = vec2(1.0 + (stretch - 1.0) * len, 1.0 - 0.5 * len);
    float lob = 0.5 - 0.29 * len;
    float clp = 1.0 / lob;

    vec4 sum = vec4(0.0);
    add(sum, vec2( 0.0, -1.0) - s, dir, len2, lob, clp, b);
    add(sum, vec2( 1.0, -1.0) - s, dir, len2, lob, clp, c);
    add(sum, vec2(-1.0,  0.0) - s, dir, len2, lob, clp, e);
    add(sum, vec2( 0.0,  0.0) - s, dir, len2, lob, clp, f);
    add(sum, vec2( 1.0,  0.0) - s, dir, len2, lob, clp, g);
    add(sum, vec2( 2.0,  0.0) - s, dir, len2, lob, clp, h);
    add(sum, vec2(-1.0,  1.0) - s, dir, len2, lob, clp, i);
    add(sum, vec2( 0.0,  1.0) - s, dir, len2, lob, clp, j);
    add(sum, vec2( 1.0,  1.0) - s, dir, len2, lob, clp, k);
    add(sum, vec2( 2.0,  1.0) - s, dir, len2, lob, clp, l);
    add(sum, vec2( 0.0,  2.0) - s, dir, len2, lob, clp, n);
    add(sum, vec2( 1.0,  2.0) - s, dir, len2, lob, clp, o);

    vec3 lo = min(min(f, g), min(j, k));
    vec3 hi = max(max(f, g), max(j, k));
    vec3 col = sum.rgb / sum.a;
    vec3 soft = f * w.x + g * w.y + j * w.z + k * w.w;
    col += (col - soft) * sharpness;
    gl_FragColor = vec4(clamp(col, lo, hi), 1.0);
}
