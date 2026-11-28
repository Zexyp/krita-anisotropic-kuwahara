import moderngl
import numpy
from ..anisotropic_kuwahara import preserve_gl_context, log
from .saliency import saliency_gmbr, saliency_ft

class Filter():
    def __init__(self, data, width, height):
        self.ctx = None
        self.data = data
        self.width = width
        self.height = height

        self.show_sal            = False
        self.sal_method          = "GMBR"
        self.sal_segments        = 200
        self.sal_compactness     = 10.0
        self.sal_propagation     = 0.99
        self.sal_color_influence = 0.1

        self.kuwa_sigma_r = 3.0
        self.kuwa_g = .4
        self.kuwa_alpha = 1.0

        

    @preserve_gl_context
    def update(self, view_x, view_y, view_width, view_height):
        view_x = view_x or 0
        view_y = view_y or 0
        view_width = view_width or self.width
        view_height = view_height or self.height

        rgb_data = numpy.frombuffer(self.data, dtype=numpy.uint8).reshape(self.height, self.width, 4)[:, :, :3]

        match self.sal_method:
            case "GMBR":
                saliency = saliency_gmbr(rgb_data,
                                         n_segments = self.sal_segments,
                                         compactness = self.sal_compactness,
                                         propagation=self.sal_propagation,
                                         color_influence=self.sal_color_influence)
            case "FT":
                saliency = saliency_ft(rgb_data)
            case _:
                assert False
        
        cropped = saliency[view_y:view_y+view_height, view_x:view_x+view_width]

        if self.show_sal:
            salu8 = (numpy.clip(cropped, 0.0, 1.0) * 255).astype(numpy.uint8)
            alpha = numpy.full_like(salu8, 255)
            rgba_arr = numpy.stack((salu8, salu8, salu8, alpha), axis=-1)
            return rgba_arr.tobytes()

        log(f"rendering {view_x} {view_y} {view_width} {view_height}")

        u0 = view_x / self.width
        v0 = view_y / self.height
        u1 = (view_x + view_width) / self.width
        v1 = (view_y + view_height) / self.height

        vertices = [
            ((-1, -1), (u0, v0)),
            (( 1, -1), (u1, v0)),
            ((-1,  1), (u0, v1)),
            (( 1,  1), (u1, v1))
        ]
        vert_data = numpy.array([
            [*position, *uv]
            for position, uv in vertices
        ], dtype="f4")

        ctx = moderngl.create_standalone_context(require=330)

        log("ctx info\n" +
            f"  vendor:   {ctx.info["GL_VENDOR"]}\n" +
            f"  renderer: {ctx.info["GL_RENDERER"]}\n" +
            f"  version:  {ctx.info["GL_VERSION"]}")

        program = ctx.program(
            vertex_shader="""
                #version 330

                in vec2 in_position;
                in vec2 in_uv;

                out vec2 uv;

                void main() {
                    uv = in_uv;
                    gl_Position = vec4(in_position.xy, 0.0, 1.0);
                }
            """,
            fragment_shader="""
                #version 330

                in vec2 uv;
                
                out vec4 fragColor;

                uniform sampler2D src;

                void main() {
                    vec2 src_size = vec2(textureSize(src, 0));
                    //vec2 uv = gl_FragCoord.xy / src_size;
                    vec2 d = 1.0 / src_size;

                    vec3 u = (
                        -1.0 * texture(src, uv + vec2(-d.x, -d.y)).xyz +
                        -2.0 * texture(src, uv + vec2(-d.x,  0.0)).xyz +
                        -1.0 * texture(src, uv + vec2(-d.x,  d.y)).xyz +
                        +1.0 * texture(src, uv + vec2( d.x, -d.y)).xyz +
                        +2.0 * texture(src, uv + vec2( d.x,  0.0)).xyz +
                        +1.0 * texture(src, uv + vec2( d.x,  d.y)).xyz
                    ) / 4.0;

                    vec3 v = (
                        -1.0 * texture(src, uv + vec2(-d.x, -d.y)).xyz +
                        -2.0 * texture(src, uv + vec2( 0.0, -d.y)).xyz +
                        -1.0 * texture(src, uv + vec2( d.x, -d.y)).xyz +
                        +1.0 * texture(src, uv + vec2(-d.x,  d.y)).xyz +
                        +2.0 * texture(src, uv + vec2( 0.0,  d.y)).xyz +
                        +1.0 * texture(src, uv + vec2( d.x,  d.y)).xyz
                    ) / 4.0;

                    fragColor = vec4(dot(u, u), dot(v, v), dot(u, v), 1.0);
                }
            """,
        )

        tex = ctx.texture((self.width, self.height), 4, self.data)
        tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        vbo = ctx.buffer(vert_data.tobytes())
        vao = ctx.vertex_array(program, [(vbo, "2f 2f", "in_position", "in_uv")])

        program["src"].value = 0
        tex.use(0)

        color_texture = ctx.texture((view_width, view_height), 4)
        fbo = ctx.framebuffer([color_texture])
        fbo.use()
        ctx.clear(0.08, 0.09, 0.12, 1.0)
        vao.render(moderngl.TRIANGLE_STRIP)

        pixels = fbo.read(components=4, alignment=1)
        ctx.release()

        return pixels