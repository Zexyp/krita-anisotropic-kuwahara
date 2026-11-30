import moderngl
import numpy
from ..anisotropic_kuwahara import preserve_gl_context, log
from .saliency import saliency_gmbr, saliency_ft
from .kuwahara import anisotropic_kuwahara

class Filter():
    def __init__(self, data, width, height):
        self.ctx = None
        self.data = data
        self.width = width
        self.height = height

        self.show_sal            = False
        self.sal_method          = None
        self.sal_segments        = 200
        self.sal_compactness     = 10.0
        self.sal_propagation     = 0.99
        self.sal_color_influence = 0.1

        self.kuwa_early        = None
        self.kuwa_radius       = 6.0
        self.kuwa_alpha        = 1.0
        self.kuwa_q            = 8.0
        self.kuwa_n_sectors    = 2

        

    @preserve_gl_context
    def update(self, view_x, view_y, view_width, view_height):
        view_x = view_x or 0
        view_y = view_y or 0
        view_width = view_width or self.width
        view_height = view_height or self.height

        """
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
        """
        
        log(f"rendering {view_x} {view_y} {view_width} {view_height}")
        log(f"""
sal_method          = {self.sal_method}
sal_segments        = {self.sal_segments}
sal_compactness     = {self.sal_compactness}
sal_propagation     = {self.sal_propagation}
sal_color_influence = {self.sal_color_influence}

kuwa_early          = {self.kuwa_early}
kuwa_radius         = {self.kuwa_radius}
kuwa_alpha          = {self.kuwa_alpha}
kuwa_q              = {self.kuwa_q}
kuwa_n_sectors      = {self.kuwa_n_sectors}
""")

        cropped = self.crop_rgba(self.data, self.width, self.height, view_x, view_y, view_width, view_height)
        
        pixels = anisotropic_kuwahara(cropped, view_width, view_height, early=self.kuwa_early,
                                      radius=self.kuwa_radius,
                                      alpha=self.kuwa_alpha,
                                      q=self.kuwa_q,
                                      sectors=self.kuwa_n_sectors)

        return pixels

    def crop_rgba(self, data, width, height, view_x, view_y, view_width, view_height):
        """
        data:   bytes of an RGBA8 image, row-major, top row first.
        width, height: full image dimensions in pixels.
        view_x, view_y: top-left corner of the crop in pixels.
        view_width, view_height: size of the crop in pixels.
        returns: bytes of the cropped RGBA8 image.
        """
        assert view_x >= 0 and view_y >= 0 and view_x + view_width <= width and view_y + view_height <= height

        image = numpy.frombuffer(data, dtype=numpy.uint8).reshape(height, width, 4)
        cropped = image[view_y:view_y + view_height, view_x:view_x + view_width]
        return numpy.ascontiguousarray(cropped).tobytes()