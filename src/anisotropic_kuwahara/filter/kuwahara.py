import math
import numpy as np
import moderngl

from ..anisotropic_kuwahara import log

N_SECTORS = 8
BLUR_HALF = 6
BLUR_SIGMA = 2.0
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

vec3 px(vec2 uv, vec2 scale, vec2 offset) {
    return texture(src, uv + offset * scale).rgb;
}

void main() {
    vec2 size = vec2(textureSize(src, 0));
    vec2 uv = gl_FragCoord.xy / size;
    
    vec2 scale = 1.0 / size;

    // sobel x
    vec3 u =       - px(uv, scale, vec2(-1.0, -1.0))
             - 2.0 * px(uv, scale, vec2(-1.0,  0.0))
                   - px(uv, scale, vec2(-1.0,  1.0))
                   + px(uv, scale, vec2( 1.0, -1.0))
             + 2.0 * px(uv, scale, vec2( 1.0,  0.0))
                   + px(uv, scale, vec2( 1.0, 1.0));

    u /= 4.0;

    // sobel y
    vec3 v =       - px(uv, scale, vec2(-1.0, -1.0)) 
             - 2.0 * px(uv, scale, vec2( 0.0, -1.0))
                   - px(uv, scale, vec2( 1.0, -1.0))
                   + px(uv, scale, vec2(-1.0,  1.0))
             + 2.0 * px(uv, scale, vec2( 0.0,  1.0))
                   + px(uv, scale, vec2( 1.0,  1.0));
    v /= 4.0;

    // mag x, mag y
    fragColor = vec4(dot(u, u), dot(v, v), dot(u, v), 1.0);
}
"""

BLUR_FRAG = """
#version 330 core

%defines%

uniform sampler2D src;
uniform vec2 dir;
uniform float weights[N_WEIGHTS];

out vec4 fragColor;

void main() {
    vec2 size = vec2(textureSize(src, 0));
    vec2 uv = gl_FragCoord.xy / size;

    vec2 step = dir / size;

    // use precomputed weights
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

// rotation mat
mat2 rot(float t) {
    return mat2(cos(t), sin(t), -sin(t), cos(t));
}

void main() {
    vec2 size = vec2(textureSize(src, 0));
    vec2 uv = gl_FragCoord.xy / size;

    vec4 o = texture(orient, uv);
    float angle = o.z;
    float aniso = o.w; // stretch

    float major = radius * (alpha + aniso) / alpha;
    float minor = radius * alpha / (alpha + aniso);

    // inverse transform
    mat2 pixelTransfor = mat2(0.5 / major, 0.0,
                              0.0,         0.5 / minor) * rot(-angle);

    mat2 stepRotationTransform = rot(-2.0 * PI / float(N_SECTORS));

    mat2 bboxMatRows = transpose(rot(angle) * mat2(major, 0.0,
                                                   0.0,       minor));

    int bboxMaxX = int(length(bboxMatRows[0])) + 1;
    int bboxMaxY = int(length(bboxMatRows[1])) + 1;

    // one pass variance
    vec4 means[N_SECTORS];
    vec3 sums[N_SECTORS];
    for (int i = 0; i < N_SECTORS; ++i) {
        means[i] = vec4(0.0);
        sums[i] = vec3(0.0);
    }

    // go over box
    for (int j = -bboxMaxY; j <= bboxMaxY; ++j) {
        for (int i = -bboxMaxX; i <= bboxMaxX; ++i) {

            vec2 p = vec2(float(i), float(j));
            vec2 px = p / size;
            vec2 kernelPos = pixelTransfor * p;
            if (dot(kernelPos, kernelPos) <= 0.25) {
                vec3 color = texture(src, uv + px).rgb;

                vec3 colSqaured = color * color;

                // go over sectors
                for (int k = 0; k < N_SECTORS; ++k) {
                    float weight = texture(kernel, kernelPos + vec2(0.5)).x;
                    
                    means[k] += vec4(color * weight, weight);
                    sums[k] += colSqaured * weight;

                    kernelPos = stepRotationTransform * kernelPos;
                }
            }
        }
    }

    vec3 colorSum = vec3(0.0);
    float colorWeight = 0.0;
    for (int k = 0; k < N_SECTORS; ++k) {
        float weight = max(means[k].w, 1e-6);

        vec3 mean = means[k].rgb / weight;

        vec3 variance = max(sums[k] / weight - mean * mean, vec3(0.0));

        float sigma2 = weight.r + weight.g + weight.b;

        float ak = 1.0 / (1.0 + pow(255.0 * sigma2, q * 0.5));
        colorSum += ak * mean;
        colorWeight += ak;
    }

    vec3 norm = colorSum / max(colorWeight, 1e-12); // safe bormalize
    // why does bormalize sound like boybortion
    fragColor = vec4(norm, 1.0);
}
"""


def gaussian_kernel_1d(sigma, radius=None):
    # fixed size or dynamic
    radius = radius or int(math.ceil(3.0 * sigma))

    arr = np.arange(-radius, radius + 1, dtype=np.float64)

    kernel = np.exp(-(arr * arr) / (2.0 * sigma * sigma))

    return kernel / kernel.sum() # normalize


def guassian_blur(img, sigma, radius=None):
    kernel = gaussian_kernel_1d(sigma, radius=radius)
    padding = len(kernel) // 2
    h, w = img.shape

    result = img

    # pass x
    result = np.pad(result, ((0, 0), (padding, padding)), mode="constant")
    result = sum(kernel[i] * result[:, i:i + w] for i in range(len(kernel)))

    # pass y
    result = np.pad(result, ((padding, padding), (0, 0)), mode="constant")
    result = sum(kernel[i] * result[i:i + h, :] for i in range(len(kernel)))

    return result


def build_kernel(size=KERNEL_SIZE, sectors=N_SECTORS):
    sigma_r = 0.5 * (size - 1) / 2.0
    sigma_s = 0.33 * sigma_r

    center = np.arange(size) + 0.5 - size / 2.0
    xv, yv = np.meshgrid(center, center) # indexes

    angle = np.arctan2(yv, xv)
    radius = np.hypot(xv, yv)
    #         isolate sector                       isolate radius
    kernel = ((np.abs(angle) <= np.pi / sectors) & (radius <= size / 2.0)).astype(np.float64)

    blurred = guassian_blur(kernel, sigma_s)

    weighted = blurred * np.exp(-(xv * xv + yv * yv) / (2.0 * sigma_r * sigma_r)) # give falloff
    return (weighted / weighted.max()).astype("f4") # normalize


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


def anisotropic_kuwahara(data, w, h, radius=6.0, alpha=1.0, q=8.0, early=None, sectors=N_SECTORS):
    assert sectors > 0, "please be reasonable"

    image = np.frombuffer(data, dtype=np.uint8)
    assert image.size == w * h * 4
    image = image.reshape(h, w, 4)

    ctx = moderngl.create_standalone_context()
    log("ctx info\n" +
        f"  vendor:   {ctx.info["GL_VENDOR"]}\n" +
        f"  renderer: {ctx.info["GL_RENDERER"]}\n" +
        f"  version:  {ctx.info["GL_VERSION"]}")

    assert ctx.max_texture_units > 4, "potato detected"
    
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

        sector_kernel = build_kernel(sectors=sectors)
        tex_kernel = ctx.texture((KERNEL_SIZE, KERNEL_SIZE), 1, sector_kernel.tobytes(), dtype="f4")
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
        num_weights = 2 * BLUR_HALF + 1 # ntaps
        blur_src = assemble_shader(BLUR_FRAG, N_WEIGHTS = num_weights, RADIUS = BLUR_HALF)
        prog, vao = make_pass(ctx, quad, blur_src)
        prog["src"].value = 0
        prog["weights"].write(gaussian_kernel_1d(BLUR_SIGMA, radius=BLUR_HALF).astype("f4").tobytes())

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
        kuwahara_src = assemble_shader(KUWAHARA_FRAG, N_SECTORS = sectors)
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
