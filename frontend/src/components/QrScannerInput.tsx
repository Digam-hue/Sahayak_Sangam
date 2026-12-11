import { useEffect, useId, useRef, useState } from "react";
import { Html5Qrcode, Html5QrcodeSupportedFormats } from "html5-qrcode";
import { Camera, Image as ImageIcon, ImagePlus, Keyboard, StopCircle } from "lucide-react";
import { decodeCanvasWithJsQr, decodeQrFromImageFile } from "../utils/qrDecode";

interface QrScannerInputProps {
  onDetected: (value: string) => void;
  onValueChange?: (value: string) => void;
  submitLabel?: string;
  placeholder?: string;
  hideCameraScanner?: boolean;
}

export function extractTagTokenOrRef(raw: string): string {
  const trimmed = raw.trim().replace(/[\r\n]+/g, "");
  const match = trimmed.match(/\/tag\/([^/?#]+)/i);
  return match ? decodeURIComponent(match[1]) : trimmed;
}

export function QrScannerInput({
  onDetected,
  onValueChange,
  submitLabel = "Continue",
  placeholder = "Paste QR URL, token, or ref (e.g. IND-001)",
  hideCameraScanner = false,
}: QrScannerInputProps) {
  const rawId = useId().replace(/:/g, "");
  const scannerId = `qr-cam-${rawId}`;
  const fileFallbackId = `qr-file-${rawId}`;
  const cameraPhotoInputRef = useRef<HTMLInputElement | null>(null);
  const galleryInputRef = useRef<HTMLInputElement | null>(null);
  const scannerRef = useRef<Html5Qrcode | null>(null);
  const frameTimerRef = useRef<number | null>(null);
  const handlingHitRef = useRef(false);

  const [manualValue, setManualValue] = useState("");
  const [cameraActive, setCameraActive] = useState(false);
  const [decodingPhoto, setDecodingPhoto] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);

  const stopAuxFrameLoop = () => {
    if (frameTimerRef.current !== null) {
      window.clearInterval(frameTimerRef.current);
      frameTimerRef.current = null;
    }
  };

  const stopCamera = async () => {
    stopAuxFrameLoop();
    if (scannerRef.current?.isScanning) {
      await scannerRef.current.stop().catch(() => {});
    }
    try {
      scannerRef.current?.clear();
    } catch {
      // ignore
    }
    setCameraActive(false);
  };

  useEffect(() => {
    return () => {
      stopAuxFrameLoop();
      if (scannerRef.current?.isScanning) {
        scannerRef.current.stop().catch(() => {});
      }
    };
  }, []);

  const handleDecodedValue = async (rawText: string) => {
    if (handlingHitRef.current) return;
    handlingHitRef.current = true;
    const parsed = extractTagTokenOrRef(rawText);
    setManualValue(parsed);
    onValueChange?.(parsed);
    await stopCamera();
    handlingHitRef.current = false;
    onDetected(parsed);
  };

  const startAuxFrameDecoder = () => {
    stopAuxFrameLoop();
    const canvas = document.createElement("canvas");
    let tickCount = 0;
    frameTimerRef.current = window.setInterval(async () => {
      if (handlingHitRef.current) return;
      const container = document.getElementById(scannerId);
      const video = container?.querySelector("video");
      if (!video || video.readyState < 2 || video.videoWidth === 0) return;

      tickCount += 1;
      const vw = video.videoWidth;
      const vh = video.videoHeight;

      // Alternate between full frame and center crop so small glowing phone QRs match quickly
      const useCenterCrop = tickCount % 2 === 0;
      const sw = useCenterCrop ? Math.round(vw * 0.65) : vw;
      const sh = useCenterCrop ? Math.round(vh * 0.65) : vh;
      const sx = Math.round((vw - sw) / 2);
      const sy = Math.round((vh - sh) / 2);

      const scale = Math.min(1, 760 / Math.max(sw, sh));
      canvas.width = Math.max(1, Math.round(sw * scale));
      canvas.height = Math.max(1, Math.round(sh * scale));
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      if (!ctx) return;
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(video, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);

      // 1. Native BarcodeDetector if available
      if ("BarcodeDetector" in window && window.BarcodeDetector) {
        try {
          const detector = new window.BarcodeDetector({ formats: ["qr_code"] });
          const results = await detector.detect(canvas);
          const hit = results.find((r) => r.rawValue && r.rawValue.trim().length > 0);
          if (hit?.rawValue) {
            await handleDecodedValue(hit.rawValue);
            return;
          }
        } catch {
          // fall through to jsQR
        }
      }

      // 2. jsQR with local adaptive thresholding (handles screen-to-screen glare & moire)
      const jsqrHit = decodeCanvasWithJsQr(canvas, { fastOnly: tickCount % 3 !== 0 });
      if (jsqrHit) {
        await handleDecodedValue(jsqrHit);
      }
    }, 180);
  };

  const startCamera = async () => {
    setCameraError(null);
    handlingHitRef.current = false;
    if (typeof window !== "undefined" && !window.isSecureContext) {
      setCameraError(
        "Live video camera requires HTTPS on mobile browsers. Use 'Snap Photo' or 'Upload Gallery' below (works on HTTP), or open the https://...:5443 URL."
      );
      return;
    }
    try {
      const qr = new Html5Qrcode(scannerId, {
        verbose: false,
        formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
        experimentalFeatures: { useBarCodeDetectorIfSupported: true },
      });
      scannerRef.current = qr;
      setCameraActive(true);
      try {
        await qr.start(
          { facingMode: "environment" },
          {
            fps: 15,
            disableFlip: false,
            videoConstraints: {
              facingMode: "environment",
              width: { ideal: 1920 },
              height: { ideal: 1080 },
            },
          },
          (decodedText) => {
            void handleDecodedValue(decodedText);
          },
          () => {}
        );
      } catch {
        await qr.start(
          { facingMode: "environment" },
          {
            fps: 15,
            disableFlip: false,
          },
          (decodedText) => {
            void handleDecodedValue(decodedText);
          },
          () => {}
        );
      }

      // Request continuous autofocus on supported mobile cameras
      const video = document.getElementById(scannerId)?.querySelector("video");
      const stream = video?.srcObject as MediaStream | null;
      const track = stream?.getVideoTracks?.()[0];
      if (track?.applyConstraints) {
        track
          .applyConstraints({
            advanced: [{ focusMode: "continuous" } as MediaTrackConstraintSet],
          })
          .catch(() => {});
      }

      startAuxFrameDecoder();
    } catch {
      stopAuxFrameLoop();
      setCameraActive(false);
      setCameraError(
        "Live camera unavailable or permission denied. Tap 'Snap Photo' or 'Upload Gallery' below, or enter the reference (e.g. IND-001)."
      );
    }
  };

  const handleImageFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setCameraError(null);
    setDecodingPhoto(true);
    try {
      const decodedText = await decodeQrFromImageFile(file, fileFallbackId);
      const clean = extractTagTokenOrRef(decodedText);
      setManualValue(clean);
      onValueChange?.(clean);
      onDetected(clean);
    } catch {
      setCameraError(
        "Could not detect a QR code in that image. Try cropping closer to the QR square, reducing screen glare, or type the reference below (e.g. IND-001)."
      );
    } finally {
      setDecodingPhoto(false);
      e.target.value = "";
    }
  };

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualValue.trim()) return;
    onDetected(extractTagTokenOrRef(manualValue));
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-2.5">
        {!hideCameraScanner &&
          (!cameraActive ? (
            <button
              type="button"
              onClick={startCamera}
              className="w-full inline-flex items-center justify-center gap-2 px-4 min-h-[48px] bg-[#087F70] hover:bg-[#06695C] text-white rounded-[12px] text-[15px] font-semibold transition"
            >
              <Camera className="w-4 h-4" aria-hidden="true" />
              Open Camera Scanner
            </button>
          ) : (
            <button
              type="button"
              onClick={stopCamera}
              className="w-full inline-flex items-center justify-center gap-2 px-4 min-h-[48px] bg-[#A33327] hover:bg-[#8C2A20] text-white rounded-[12px] text-[15px] font-semibold transition"
            >
              <StopCircle className="w-4 h-4" aria-hidden="true" />
              Stop Camera
            </button>
          ))}

        <div className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            disabled={decodingPhoto}
            onClick={() => cameraPhotoInputRef.current?.click()}
            className="w-full inline-flex items-center justify-center gap-2 px-3 min-h-[48px] bg-white hover:bg-[#F1F5F2] disabled:opacity-60 border border-[#D3DBD7] text-[#132F3B] rounded-[12px] text-[14px] font-semibold transition"
          >
            <ImagePlus className="w-4 h-4 text-[#087F70] shrink-0" aria-hidden="true" />
            {decodingPhoto ? "Reading..." : "Snap Photo"}
          </button>

          <button
            type="button"
            disabled={decodingPhoto}
            onClick={() => galleryInputRef.current?.click()}
            className="w-full inline-flex items-center justify-center gap-2 px-3 min-h-[48px] bg-white hover:bg-[#F1F5F2] disabled:opacity-60 border border-[#D3DBD7] text-[#132F3B] rounded-[12px] text-[14px] font-semibold transition"
          >
            <ImageIcon className="w-4 h-4 text-[#087F70] shrink-0" aria-hidden="true" />
            {decodingPhoto ? "Reading..." : "Upload Gallery"}
          </button>
        </div>

        {/* Camera capture input */}
        <input
          ref={cameraPhotoInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          onChange={handleImageFile}
          className="hidden"
          aria-label="Take photo of QR image"
        />

        {/* Gallery / file picker input (no capture attribute so OS opens Gallery/Files) */}
        <input
          ref={galleryInputRef}
          type="file"
          accept="image/*"
          onChange={handleImageFile}
          className="hidden"
          aria-label="Upload QR image from gallery"
        />
      </div>

      {cameraError && (
        <div className="bg-[#FFF1D9] text-[#5C4110] text-[13px] rounded-[12px] p-3.5">
          {cameraError}
        </div>
      )}

      <div
        id={scannerId}
        className={
          cameraActive
            ? "w-full rounded-[12px] overflow-hidden border border-[#DDE3DF] bg-black"
            : "hidden"
        }
      />
      <div id={fileFallbackId} className="sr-only" aria-hidden="true" />

      <form onSubmit={handleManualSubmit} className="space-y-2 pt-1">
        <label className="text-[13px] font-medium text-[#132F3B] flex items-center gap-1.5">
          <Keyboard className="w-3.5 h-3.5 text-[#52646B]" aria-hidden="true" />
          Manual QR Token or Wristband Reference
        </label>
        <div className="flex gap-2">
          <input
            type="text"
            value={manualValue}
            onChange={(e) => {
              setManualValue(e.target.value);
              onValueChange?.(extractTagTokenOrRef(e.target.value));
            }}
            placeholder={placeholder}
            className="flex-1 h-12 px-3.5 bg-white border border-[#D3DBD7] rounded-[12px] text-[14px] text-[#132F3B]"
          />
          <button
            type="submit"
            className="px-4 min-h-[48px] bg-[#132F3B] hover:bg-[#0D222B] text-white rounded-[12px] text-[14px] font-semibold shrink-0 transition"
          >
            {submitLabel}
          </button>
        </div>
      </form>
    </div>
  );
}
