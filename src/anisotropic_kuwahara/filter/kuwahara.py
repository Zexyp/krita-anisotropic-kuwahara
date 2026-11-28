import numpy as np
import numba as nb

def structure_tensor_field(rgb, sigma_grad=1.0, sigma_tensor=2.0):
    """Edge tangent angle phi and anisotropy A from the structure tensor (Sec. IV-A)."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray = cv2.GaussianBlur(gray, (0, 0), sigma_grad)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)

    Jxx = cv2.GaussianBlur(gx * gx, (0, 0), sigma_tensor)
    Jyy = cv2.GaussianBlur(gy * gy, (0, 0), sigma_tensor)
    Jxy = cv2.GaussianBlur(gx * gy, (0, 0), sigma_tensor)

    tmp = np.sqrt((Jxx - Jyy) ** 2 + 4 * Jxy ** 2)
    l1 = 0.5 * (Jxx + Jyy + tmp)   # lambda_1 >= lambda_2
    l2 = 0.5 * (Jxx + Jyy - tmp)

    theta = 0.5 * np.arctan2(2 * Jxy, Jxx - Jyy)  # dominant gradient direction
    phi = theta + np.pi / 2                        # edge tangent = gradient rotated 90 deg
    A = (l1 - l2) / (l1 + l2 + 1e-8)
    return phi.astype(np.float32), A.astype(np.float32)

@nb.njit(parallel=True, cache=True)
def _kuwahara_pixels(padded, cphi, sphi, a, b, ys, xs, out, R, k, h, sigma_r,
                     N, soft, q):
    C = padded.shape[2]
    sector_w = 2.0 * np.pi / N
    sw = soft * sector_w
    for t in nb.prange(ys.shape[0]):
        y = ys[t]
        x = xs[t]
        ca = cphi[y, x]
        sa = sphi[y, x]
        aa = a[y, x]
        bb = b[y, x]

        num = np.zeros((N, C), np.float32)
        num2 = np.zeros((N, C), np.float32)
        den = np.zeros(N, np.float32)

        for dy in range(-R, R + 1):
            for dx in range(-R, R + 1):
                r0 = ca * dx + sa * dy
                r1 = -sa * dx + ca * dy
                u0 = k * aa * r0
                u1 = k * bb * r1
                rad = np.sqrt(u0 * u0 + u1 * u1)
                if rad > h:
                    continue
                psi = np.arctan2(u1, u0)
                radial = np.exp(-rad * rad / (2.0 * sigma_r * sigma_r))
                py = y + R + dy
                px = x + R + dx
                for i in range(N):
                    dd = psi - i * sector_w
                    dd = np.arctan2(np.sin(dd), np.cos(dd))   # wrap to (-pi, pi]
                    w = np.float32(np.exp(-dd * dd / (2.0 * sw * sw)) * radial)
                    for c in range(C):
                        s = padded[py, px, c]
                        num[i, c] += w * s
                        num2[i, c] += w * s * s
                    den[i] += w

        logw = np.empty(N, np.float64)
        means = np.zeros((N, C), np.float64)
        for i in range(N):
            cnt = den[i] + 1e-8
            vs = 0.0
            for c in range(C):
                m = num[i, c] / cnt
                means[i, c] = m
                vs += num2[i, c] / cnt - m * m
            var = max(vs, 0.0)
            if den[i] <= 1e-6:
                var = 1e6
            logw[i] = -q * np.log(var + 1e-3)

        mx = logw[0]
        for i in range(1, N):
            if logw[i] > mx:
                mx = logw[i]

        tot = 0.0
        acc = np.zeros(C, np.float64)
        for i in range(N):
            ws = np.exp(logw[i] - mx)
            if den[i] <= 1e-6:
                ws = 0.0
            tot += ws
            for c in range(C):
                acc[c] += ws * means[i, c]
        for c in range(C):
            out[y, x, c] = acc[c] / (tot + 1e-8)

def multiscale_kuwahara(img, phi, A, saliency, sigma_r=3.0, g=0.4,
                        levels=(0.0, 0.5, 1.0), iters=2, alpha=1.0,
                        N=8, soft=0.5, q=8.0):
    h = 2.0 * sigma_r
    a = (alpha / (alpha + A)).astype(np.float32)
    b = ((alpha + A) / alpha).astype(np.float32)
    cphi = np.ascontiguousarray(np.cos(phi), dtype=np.float32)
    sphi = np.ascontiguousarray(np.sin(phi), dtype=np.float32)

    # Assign each pixel to its nearest saliency level (unchanged from before)
    lv = np.asarray(levels, np.float32)
    idx = np.argmin(np.abs(saliency[..., None] - lv[None, None, :]), axis=-1)
    level_pixels = []
    for j in range(len(levels)):
        ys, xs = np.nonzero(idx == j)
        level_pixels.append((ys.astype(np.int64), xs.astype(np.int64)))

    # Per-level scale and radius, computed over the whole image as in the reference
    level_params = []
    for p in levels:
        k = (g + p) / (1.0 + g)
        R = int(np.ceil(h / (k * np.minimum(a, b).min())))
        level_params.append((k, R))

    out = np.ascontiguousarray(img, dtype=np.float32)
    for _ in range(iters):
        result = np.zeros_like(out)
        for j in range(len(levels)):
            ys, xs = level_pixels[j]
            if ys.size == 0:
                continue
            k, R = level_params[j]
            padded = np.ascontiguousarray(
                np.pad(out, pad_width=((R, R), (R, R), (0, 0)), mode='symmetric'))
            _kuwahara_pixels(padded, cphi, sphi, a, b, ys, xs, result,
                             R, k, h, sigma_r, N, soft, q)
        out = result
    return out