import math
import numpy as np
import moderngl

from ..anisotropic_kuwahara import log

N_SECTORS = 8
BLUR_HALF = 6
TENSOR_BLUR_SIGMA = 2.0
KERNEL_SIZE = 32

VERTEX = """
#version 330 core

in vec2 in_position;

void main() {
    gl_Position = vec4(in_position, 0.0, 1.0);
}
"""

STRUCTURE_FRAG = """
#version 330 core

uniform sampler2D src;

out vec4 fragColor;

vec3 px(vec2 uv, vec2 scale, vec2 o) {
    return texture(src, uv + o * scale).rgb;
}

void main() {
    vec2 size = vec2(textureSize(src, 0));
    vec2 scale = 1.0 / size;
    vec2 current = gl_FragCoord.xy / size;

    // sobel x
    vec3 u =       - px(current, scale, vec2(-1.0, -1.0))
             - 2.0 * px(current, scale, vec2(-1.0,  0.0))
                   - px(current, scale, vec2(-1.0,  1.0))
                   + px(current, scale, vec2( 1.0, -1.0))
             + 2.0 * px(current, scale, vec2( 1.0,  0.0))
                   + px(current, scale, vec2( 1.0, 1.0));

    u = u / 4.0;

    // sobel y
    vec3 v =       - px(current, scale, vec2(-1.0, -1.0)) 
             - 2.0 * px(current, scale, vec2( 0.0, -1.0))
                   - px(current, scale, vec2( 1.0, -1.0))
                   + px(current, scale, vec2(-1.0,  1.0))
             + 2.0 * px(current, scale, vec2( 0.0,  1.0))
                   + px(current, scale, vec2( 1.0,  1.0));
    v = v / 4.0;

    // mag x, mag y
    fragColor = vec4(dot(u, u), dot(v, v), dot(u, v), 1.0);
}
"""

BLUR_FRAG = """
#version 330 core

%defines%

uniform sampler2D src;
uniform vec2 dir;
uniform float weights[N_WEIGHTS]; // ntaps

out vec4 fragColor;

void main() {
    vec2 size = vec2(textureSize(src, 0));
    vec2 uv = gl_FragCoord.xy / size;
    vec2 step = dir / size;
    vec4 result = vec4(0.0);
    for (int i = -RADIUS; i <= RADIUS; ++i) {
        result += weights[i + RADIUS] * texture(src, uv + float(i) * step);
    }
    fragColor = result;
}
"""

ORIENTATION_FRAG = """
#version 330 core

uniform sampler2D blurred;

out vec4 fragColor;

void main() {
    vec2 size = vec2(textureSize(blurred, 0));
    vec2 uv = gl_FragCoord.xy / size;
    vec3 b = texture(blurred, uv).xyz;

    float disc = sqrt((b.y - b.x) * (b.y - b.x) + 4.0 * b.z * b.z);
    float l1 = 0.5 * (b.y + b.x + disc);
    float l2 = 0.5 * (b.y + b.x - disc);

    vec2 t = vec2(l1 - b.x, -b.z);
    vec2 dir = (length(t) > 1e-8) ? normalize(t) : vec2(0.0, 1.0);
    float angle = atan(dir.y, dir.x);
    float aniso = (l1 + l2 > 1e-8) ? (l1 - l2) / (l1 + l2) : 0.0;

    fragColor = vec4(dir, angle, aniso);
}
"""

# TODO
KUWAHARA_FRAG = """
#version 330 core

%defines%

const float PI = 3.14159265358979;

uniform sampler2D src;
uniform sampler2D orient;
uniform sampler2D kernel;
uniform float radius;
uniform float alpha;
uniform float q;
out vec4 fragColor;

// Mathematical rotation by theta (column-major GLSL constructor)
mat2 rot(float t) {
    return mat2(cos(t), sin(t), -sin(t), cos(t));
}

void main() {
    vec2 size = vec2(textureSize(src, 0));
    vec2 uv = gl_FragCoord.xy / size;

    vec4 t = texture(orient, uv);
    float phi = t.z;
    float A = t.w;

    float a = radius * (alpha + A) / alpha;
    float b = radius * alpha / (alpha + A);

    float cp = cos(phi);
    float sp = sin(phi);

    // Maps the ellipse onto a disc of radius 0.5: S * R(-phi)
    mat2 SR = mat2(0.5 / a, 0.0, 0.0, 0.5 / b) * rot(-phi);
    mat2 Rstep = rot(-2.0 * PI / float(N_SECTORS));

    int max_x = int(sqrt(a * a * cp * cp + b * b * sp * sp)) + 1;
    int max_y = int(sqrt(a * a * sp * sp + b * b * cp * cp)) + 1;

    vec4 m[N_SECTORS];   // rgb: sum(c * w), a: sum(w)
    vec3 s[N_SECTORS];   // sum(c * c * w)
    for (int k = 0; k < N_SECTORS; ++k) {
        m[k] = vec4(0.0);
        s[k] = vec3(0.0);
    }

    for (int j = -max_y; j <= max_y; ++j) {
        for (int i = -max_x; i <= max_x; ++i) {
            vec2 p = vec2(float(i), float(j));
            vec2 v = SR * p;
            if (dot(v, v) <= 0.25) {
                vec3 c = texture(src, uv + p / size).rgb;
                vec3 cc = c * c;
                for (int k = 0; k < N_SECTORS; ++k) {
                    // w_k = kernel(0.5 + R(-2*pi*k/N_SECTORS) * S * R(-phi) * x)
                    float w = texture(kernel, vec2(0.5) + v).x;
                    m[k] += vec4(c * w, w);
                    s[k] += cc * w;
                    v = Rstep * v;
                }
            }
        }
    }

    vec3 sum_c = vec3(0.0);
    float sum_w = 0.0;
    for (int k = 0; k < N_SECTORS; ++k) {
        float W = max(m[k].w, 1e-6);
        vec3 mean = m[k].rgb / W;
        vec3 var = max(s[k] / W - mean * mean, vec3(0.0));
        float sigma2 = var.r + var.g + var.b;
        float ak = 1.0 / (1.0 + pow(255.0 * sigma2, q * 0.5));
        sum_c += ak * mean;
        sum_w += ak;
    }

    fragColor = vec4(sum_c / max(sum_w, 1e-12), 1.0);
}
"""


def gaussian_kernel_1d(sigma):
    r = int(math.ceil(3.0 * sigma))
    x = np.arange(-r, r + 1, dtype=np.float64)
    k = np.exp(-(x * x) / (2.0 * sigma * sigma))
    return k / k.sum()


def blur_separable_np(img, sigma):
    k = gaussian_kernel_1d(sigma)
    pad = len(k) // 2
    h, w = img.shape
    tmp = np.pad(img, ((0, 0), (pad, pad)), mode="constant")
    tmp = sum(k[i] * tmp[:, i:i + w] for i in range(len(k)))
    tmp = np.pad(tmp, ((pad, pad), (0, 0)), mode="constant")
    return sum(k[i] * tmp[i:i + h, :] for i in range(len(k)))


def build_kernel(size=KERNEL_SIZE, n=N_SECTORS):
    """Precompute w0 = (chi0 * G_ss) * G_sr on a size x size grid (Section 1.3)."""
    sigma_r = 0.5 * (size - 1) / 2.0          # 7.75 for size 32
    sigma_s = 0.33 * sigma_r

    c = np.arange(size) + 0.5 - size / 2.0    # texel-centred coordinates, origin in the middle
    X, Y = np.meshgrid(c, c)                  # row index = Y, column index = X

    theta = np.arctan2(Y, X)
    radius = np.hypot(X, Y)
    chi0 = ((np.abs(theta) <= np.pi / n) & (radius <= size / 2.0)).astype(np.float64)

    blurred = blur_separable_np(chi0, sigma_s)
    w0 = blurred * np.exp(-(X * X + Y * Y) / (2.0 * sigma_r * sigma_r))
    return (w0 / w0.max()).astype("f4")


def make_pass(ctx, quad, fragment_src):
    assert "%defines%" not in fragment_src
    prog = ctx.program(vertex_shader=VERTEX, fragment_shader=fragment_src)
    vao = ctx.vertex_array(prog, [(quad, "2f", "in_position")])
    return prog, vao


def run_pass(fbo, vao):
    fbo.use()
    fbo.clear()
    vao.render(moderngl.TRIANGLES)


def assemble_shader(src, **kwargs):
    defines = "\n".join(f"#define {k} {v}" for k, v in kwargs.items())
    return src.replace("%defines%", defines)


def anisotropic_kuwahara(data, w, h, radius=6.0, alpha=1.0, q=8.0, early=None):
    image = np.frombuffer(data, dtype=np.uint8)
    assert image.size == w * h * 4
    image = image.reshape(h, w, 4)

    ctx = moderngl.create_standalone_context()
    log("ctx info\n" +
        f"  vendor:   {ctx.info["GL_VENDOR"]}\n" +
        f"  renderer: {ctx.info["GL_RENDERER"]}\n" +
        f"  version:  {ctx.info["GL_VERSION"]}")
    
    try:
        quad = ctx.buffer(np.array([
            -1.0, -1.0,
             3.0, -1.0,
            -1.0,  3.0
        ], dtype="f4")) # let the clipping do some work

        # GL textures start at the bottom row, so flip the image on upload
        tex_src = ctx.texture((w, h), 4, np.ascontiguousarray(np.flipud(image)).tobytes())
        tex_src.filter = (moderngl.NEAREST, moderngl.NEAREST)
        tex_src.repeat_x = False
        tex_src.repeat_y = False

        def float_target():
            tex = ctx.texture((w, h), 4, dtype="f4")
            tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
            tex.repeat_x = False
            tex.repeat_y = False
            return tex, ctx.framebuffer(color_attachments=[tex])
        
        def convert_result(framebuf):
            # rgba float readback
            result = np.frombuffer(framebuf.read(components=4, dtype="f4"), dtype=np.float32)
            result = result.reshape(h, w, 4)
            # convert to rgba8
            result = (np.clip(result, 0, 1) * 255 + 0.5).astype(np.uint8)
            return np.ascontiguousarray(np.flipud(result)).tobytes()

        tex_structure, fbo_structure = float_target()
        tex_blur_x, fbo_blur_x = float_target()
        tex_blur_y, fbo_blur_y = float_target()
        tex_orientation, fbo_orientation = float_target()
        _, fbo_output = float_target()

        kernel = build_kernel()
        tex_kernel = ctx.texture((KERNEL_SIZE, KERNEL_SIZE), 1, kernel.tobytes(), dtype="f4")
        tex_kernel.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex_kernel.repeat_x = False
        tex_kernel.repeat_y = False

        # structure pass
        prog, vao = make_pass(ctx, quad, STRUCTURE_FRAG)
        prog["src"].value = 0
        tex_src.use(0)
        run_pass(fbo_structure, vao)
        if early == "structure":
            return convert_result(fbo_structure)

        # blur pass
        num_weights = 2 * BLUR_HALF + 1
        blur_src = assemble_shader(BLUR_FRAG, N_WEIGHTS = num_weights, RADIUS = BLUR_HALF)
        prog, vao = make_pass(ctx, quad, blur_src)
        prog["src"].value = 0
        prog["weights"].write(gaussian_kernel_1d(TENSOR_BLUR_SIGMA).astype("f4").tobytes())

        # blur x
        prog["dir"].value = (1.0, 0.0)
        tex_structure.use(0)
        run_pass(fbo_blur_x, vao)

        # blur y
        prog["dir"].value = (0.0, 1.0)
        tex_blur_x.use(0)
        run_pass(fbo_blur_y, vao)

        if early == "blur":
            return convert_result(fbo_blur_y)

        # create orientation map
        prog, vao = make_pass(ctx, quad, ORIENTATION_FRAG)
        prog["blurred"].value = 0
        tex_blur_y.use(0)
        run_pass(fbo_orientation, vao)

        if early == "orientation":
            return convert_result(fbo_orientation)

        # finally anisotropic kuwahara
        kuwahara_src = assemble_shader(KUWAHARA_FRAG, N_SECTORS = N_SECTORS)
        prog, vao = make_pass(ctx, quad, kuwahara_src)
        prog["src"].value = 0
        prog["orient"].value = 1
        prog["kernel"].value = 2
        prog["radius"].value = float(radius)
        prog["alpha"].value = float(alpha)
        prog["q"].value = float(q)
        tex_src.use(0)
        tex_orientation.use(1)
        tex_kernel.use(2)
        run_pass(fbo_output, vao)

        return convert_result(fbo_output)
        
    finally:
        ctx.release()
