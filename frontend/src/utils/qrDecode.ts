import jsQR from "jsqr";
import { Html5Qrcode, Html5QrcodeSupportedFormats } from "html5-qrcode";

interface BarcodeDetectorResult {
  rawValue?: string;
}

interface BarcodeDetectorInstance {
  detect(source: ImageBitmapSource): Promise<BarcodeDetectorResult[]>;
}

declare global {
  interface Window {
    BarcodeDetector?: new (options?: { formats?: string[] }) => BarcodeDetectorInstance;
  }
}

async function tryNativeBarcodeDetector(source: ImageBitmapSource): Promise<string | null> {
  if (typeof window === "undefined" || !("BarcodeDetector" in window) || !window.BarcodeDetector) {
    return null;
  }
  try {
    const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
    const results = await detector.detect(source);
    const hit = results.find((r) => typeof r.rawValue === "string" && r.rawValue.trim().length > 0);
    return hit?.rawValue?.trim() || null;
  } catch {
    return null;
  }
}

function toLuminanceBuffer(data: Uint8ClampedArray, pixelCount: number): Uint8Array {
  const lum = new Uint8Array(pixelCount);
  for (let i = 0, p = 0; p < pixelCount; i += 4, p++) {
    lum[p] = (data[i] * 77 + data[i + 1] * 150 + data[i + 2] * 29) >> 8;
  }
  return lum;
}

/**
 * Local adaptive threshold using an integral image.
 * Solves uneven brightness, dark bezels, and bright glare when photographing another phone screen.
 */
function adaptiveThresholdRgba(
  data: Uint8ClampedArray,
  width: number,
  height: number,
  bias = 8
): Uint8ClampedArray {
  const pixelCount = width * height;
  const lum = toLuminanceBuffer(data, pixelCount);

  // Smooth slightly with 3x3 box pass to suppress LCD/OLED subpixel moire lines
  const smoothed = new Uint8Array(pixelCount);
  for (let y = 0; y < height; y++) {
    const y0 = y > 0 ? y - 1 : 0;
    const y1 = y + 1 < height ? y + 1 : height - 1;
    for (let x = 0; x < width; x++) {
      const x0 = x > 0 ? x - 1 : 0;
      const x1 = x + 1 < width ? x + 1 : width - 1;
      let sum = 0;
      let cnt = 0;
      for (let yy = y0; yy <= y1; yy++) {
        const row = yy * width;
        for (let xx = x0; xx <= x1; xx++) {
          sum += lum[row + xx];
          cnt++;
        }
      }
      smoothed[y * width + x] = Math.round(sum / cnt);
    }
  }

  // Build integral image (Float64/Int32 safe up to 4K)
  const stride = width + 1;
  const integral = new Int32Array((height + 1) * stride);
  for (let y = 1; y <= height; y++) {
    let rowSum = 0;
    const srcRow = (y - 1) * width;
    const curRow = y * stride;
    const prevRow = (y - 1) * stride;
    for (let x = 1; x <= width; x++) {
      rowSum += smoothed[srcRow + (x - 1)];
      integral[curRow + x] = integral[prevRow + x] + rowSum;
    }
  }

  const radius = Math.max(8, Math.floor(Math.min(width, height) / 14));
  const out = new Uint8ClampedArray(data.length);

  for (let y = 0; y < height; y++) {
    const y0 = Math.max(0, y - radius);
    const y1 = Math.min(height - 1, y + radius);
    for (let x = 0; x < width; x++) {
      const x0 = Math.max(0, x - radius);
      const x1 = Math.min(width - 1, x + radius);
      const count = (x1 - x0 + 1) * (y1 - y0 + 1);
      const boxSum =
        integral[(y1 + 1) * stride + (x1 + 1)] -
        integral[y0 * stride + (x1 + 1)] -
        integral[(y1 + 1) * stride + x0] +
        integral[y0 * stride + x0];
      const localMean = boxSum / count;
      const val = smoothed[y * width + x] < localMean - bias ? 0 : 255;
      const idx = (y * width + x) * 4;
      out[idx] = val;
      out[idx + 1] = val;
      out[idx + 2] = val;
      out[idx + 3] = 255;
    }
  }
  return out;
}

function boostContrast(data: Uint8ClampedArray): Uint8ClampedArray {
  let minL = 255;
  let maxL = 0;
  for (let i = 0; i < data.length; i += 4) {
    const lum = (data[i] * 77 + data[i + 1] * 150 + data[i + 2] * 29) >> 8;
    if (lum < minL) minL = lum;
    if (lum > maxL) maxL = lum;
  }
  const range = Math.max(1, maxL - minL);
  const out = new Uint8ClampedArray(data.length);
  for (let i = 0; i < data.length; i += 4) {
    const lum = (data[i] * 77 + data[i + 1] * 150 + data[i + 2] * 29) >> 8;
    const norm = Math.min(255, Math.max(0, Math.round(((lum - minL) * 255) / range)));
    const val = norm < 118 ? Math.max(0, norm - 25) : norm > 138 ? Math.min(255, norm + 25) : norm;
    out[i] = val;
    out[i + 1] = val;
    out[i + 2] = val;
    out[i + 3] = 255;
  }
  return out;
}

export function decodeCanvasWithJsQr(
  canvas: HTMLCanvasElement,
  options: { fastOnly?: boolean } = {}
): string | null {
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx || canvas.width === 0 || canvas.height === 0) return null;

  const imgData = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const direct = jsQR(imgData.data, imgData.width, imgData.height, {
    inversionAttempts: "attemptBoth",
  });
  if (direct?.data) return direct.data.trim();

  // Adaptive threshold excels on phone-screen-to-phone-camera glare & moire
  const adaptive = adaptiveThresholdRgba(imgData.data, imgData.width, imgData.height, 7);
  const adaptiveHit = jsQR(adaptive, imgData.width, imgData.height, {
    inversionAttempts: "attemptBoth",
  });
  if (adaptiveHit?.data) return adaptiveHit.data.trim();

  if (options.fastOnly) return null;

  const boosted = boostContrast(imgData.data);
  const enhanced = jsQR(boosted, imgData.width, imgData.height, {
    inversionAttempts: "attemptBoth",
  });
  if (enhanced?.data) return enhanced.data.trim();

  const adaptiveStrong = adaptiveThresholdRgba(imgData.data, imgData.width, imgData.height, 14);
  const adaptiveStrongHit = jsQR(adaptiveStrong, imgData.width, imgData.height, {
    inversionAttempts: "attemptBoth",
  });
  return adaptiveStrongHit?.data?.trim() || null;
}

async function loadImageSource(file: File): Promise<{
  source: ImageBitmap | HTMLImageElement;
  width: number;
  height: number;
  cleanup: () => void;
}> {
  if (typeof createImageBitmap === "function") {
    try {
      const bitmap = await createImageBitmap(file);
      return {
        source: bitmap,
        width: bitmap.width,
        height: bitmap.height,
        cleanup: () => bitmap.close(),
      };
    } catch {
      // Fallback to HTMLImageElement
    }
  }

  const url = URL.createObjectURL(file);
  const img = await new Promise<HTMLImageElement>((resolve, reject) => {
    const el = new Image();
    el.onload = () => resolve(el);
    el.onerror = () => reject(new Error("Could not load image"));
    el.src = url;
  });

  return {
    source: img,
    width: img.naturalWidth || img.width,
    height: img.naturalHeight || img.height,
    cleanup: () => URL.revokeObjectURL(url),
  };
}

function drawRegionToCanvas(
  source: CanvasImageSource,
  sx: number,
  sy: number,
  sw: number,
  sh: number,
  maxDim: number,
  softBlur = false
): HTMLCanvasElement {
  const scale = Math.min(1, maxDim / Math.max(sw, sh));
  const w = Math.max(1, Math.round(sw * scale));
  const h = Math.max(1, Math.round(sh * scale));
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (ctx) {
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    if (softBlur && "filter" in ctx) {
      ctx.filter = "blur(0.8px)";
    }
    ctx.drawImage(source, sx, sy, sw, sh, 0, 0, w, h);
    if ("filter" in ctx) {
      ctx.filter = "none";
    }
  }
  return canvas;
}

export async function decodeQrFromImageFile(
  file: File,
  fallbackContainerId: string
): Promise<string> {
  const loaded = await loadImageSource(file);
  try {
    const { source, width, height } = loaded;

    // 1. Native hardware BarcodeDetector on full image
    const nativeFull = await tryNativeBarcodeDetector(source);
    if (nativeFull) return nativeFull;

    // 2. Multi-scale, moire-smoothed, and overlapping region crop passes
    const passes: Array<{
      maxDim: number;
      rx: number;
      ry: number;
      rw: number;
      rh: number;
      blur?: boolean;
    }> = [
      { maxDim: 1200, rx: 0, ry: 0, rw: 1, rh: 1 },
      { maxDim: 800, rx: 0, ry: 0, rw: 1, rh: 1, blur: true },
      { maxDim: 550, rx: 0, ry: 0, rw: 1, rh: 1, blur: true },
      { maxDim: 900, rx: 0.15, ry: 0.15, rw: 0.7, rh: 0.7, blur: true },
      { maxDim: 700, rx: 0.22, ry: 0.22, rw: 0.56, rh: 0.56, blur: true },
      // Top & bottom region crops in case phone screen QR is off-center
      { maxDim: 800, rx: 0.1, ry: 0, rw: 0.8, rh: 0.65, blur: true },
      { maxDim: 800, rx: 0.1, ry: 0.35, rw: 0.8, rh: 0.65, blur: true },
    ];

    for (const pass of passes) {
      const sx = Math.round(width * pass.rx);
      const sy = Math.round(height * pass.ry);
      const sw = Math.max(1, Math.round(width * pass.rw));
      const sh = Math.max(1, Math.round(height * pass.rh));
      const canvas = drawRegionToCanvas(source, sx, sy, sw, sh, pass.maxDim, Boolean(pass.blur));

      const nativeCanvasHit = await tryNativeBarcodeDetector(canvas);
      if (nativeCanvasHit) return nativeCanvasHit;

      const jsqrHit = decodeCanvasWithJsQr(canvas);
      if (jsqrHit) return jsqrHit;
    }
  } finally {
    loaded.cleanup();
  }

  // 3. Fallback to Html5Qrcode ZXing file scanner
  const qr = new Html5Qrcode(fallbackContainerId, {
    verbose: false,
    formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
    experimentalFeatures: { useBarCodeDetectorIfSupported: true },
  });
  try {
    const decoded = await qr.scanFile(file, false);
    return decoded.trim();
  } finally {
    try {
      qr.clear();
    } catch {
      // ignore cleanup error
    }
  }
}
