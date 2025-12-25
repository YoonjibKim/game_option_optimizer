import cv2
import numpy as np
from PIL import Image
import pywt


class QualityAnalyzer:
    def __init__(self):
        pass

    def _to_numpy_rgb(self, img):
        """
        img: 경로(str) | PIL.Image | np.ndarray (RGB/BGR)
        """
        if isinstance(img, str):
            pil = Image.open(img).convert("RGB")
            return np.array(pil)
        if isinstance(img, Image.Image):
            return np.array(img.convert("RGB"))
        arr = np.asarray(img)
        if arr.ndim == 2:
            return np.stack([arr, arr, arr], axis=-1)
        return arr

    def _sharpness_metrics(self, img):
        rgb = self._to_numpy_rgb(img)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)

        lap = cv2.Laplacian(gray, ddepth=cv2.CV_32F, ksize=3)
        lap_var = float(lap.var())

        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy)
        tenengrad = float(np.sqrt(np.mean(mag**2)))

        return {
            "laplacian_variance": lap_var,
            "tenengrad_rms": tenengrad
        }

    def _colorfulness_metrics(self, img):
        rgb = self._to_numpy_rgb(img).astype(np.float32)
        R, G, B = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        rg = R - G
        yb = 0.5 * (R + G) - B

        mu_rg, mu_yb = rg.mean(), yb.mean()
        sig_rg, sig_yb = rg.std(), yb.std()
        colorfulness = np.sqrt(sig_rg**2 + sig_yb**2) + \
                       0.3 * np.sqrt(mu_rg**2 + mu_yb**2)

        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        sat = hsv[..., 1] / 255.0

        return {
            "colorfulness_hs": float(colorfulness),
            "saturation_mean": float(sat.mean()),
            "saturation_median": float(np.median(sat)),
            "saturation_p95": float(np.percentile(sat, 95)),
            "oversat_ratio_0_9": float((sat >= 0.9).mean())
        }

    def _noise_blockiness_metrics(self, img):
        rgb = self._to_numpy_rgb(img)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0

        coeffs2 = pywt.dwt2(gray, 'haar')
        _, (cH, cV, cD) = coeffs2
        high = np.concatenate([cH.ravel(), cV.ravel(), cD.ravel()])
        mad = np.median(np.abs(high - np.median(high)))
        noise_sigma = float(1.4826 * mad) # noqa

        pad = cv2.copyMakeBorder(
            gray,
            0, (8 - gray.shape[0] % 8) % 8,
            0, (8 - gray.shape[1] % 8) % 8,
            borderType=cv2.BORDER_REPLICATE
        )
        H, W = pad.shape
        diffs_v, diffs_h = [], []

        for x in range(8, W, 8):
            left = pad[:, x-1]
            right = pad[:, x]
            diffs_v.append(np.abs(right - left))

        for y in range(8, H, 8):
            top = pad[y-1, :]
            bottom = pad[y, :]
            diffs_h.append(np.abs(bottom - top))

        edges = []
        for arr in (diffs_v + diffs_h):
            a = np.asarray(arr, dtype=np.float32).ravel()
            if a.size:
                edges.append(a)
        if edges:
            all_edges = np.concatenate(edges)
            blockiness = float(all_edges.mean())
        else:
            blockiness = 0.0

        return {
            "noise_sigma_wavelet": noise_sigma,
            "blockiness_8x8": blockiness
        }

    def _exposure_contrast_metrics(self, img):
        rgb = self._to_numpy_rgb(img).astype(np.float32)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) / 255.0

        mean_l = float(gray.mean())
        std_l = float(gray.std())

        clip_low = float((gray <= 0.01).mean())
        clip_high = float((gray >= 0.99).mean())

        return {
            "luma_mean": mean_l,
            "luma_rms_contrast": std_l,
            "clip_low_ratio": clip_low,
            "clip_high_ratio": clip_high
        }

    def _banding_metric(self, img):
        rgb = self._to_numpy_rgb(img).astype(np.float32)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

        dx = np.diff(gray, axis=1)
        dy = np.diff(gray, axis=0)
        g = np.concatenate([dx.ravel(), dy.ravel()]).astype(np.float32)
        g = np.abs(g)

        eps = 1e-6
        score = float(np.median(g) / (g.std() + eps))
        return {"banding_ratio": score}

    def get_image_quality(self, img):
        """
        img: path | PIL.Image | np.ndarray
        """
        out = {}
        out.update(self._sharpness_metrics(img))
        out.update(self._colorfulness_metrics(img))
        out.update(self._noise_blockiness_metrics(img))
        out.update(self._exposure_contrast_metrics(img))
        out.update(self._banding_metric(img))
        return out