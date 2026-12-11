import { useEffect, useRef, useState } from "react";
import { Camera, ImageIcon, X } from "lucide-react";
import { compressImageFileToBase64 } from "../utils/imageResize";
import {
  Eyebrow,
  MobileSubtitle,
  MobileTitle,
  SurfaceCard,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
} from "./MobileUI";

interface PhotoConsentCaptureViewProps {
  onCaptured: (dataUrl: string, fileLabel: string) => void;
  onSkip: () => void;
}

export function PhotoConsentCaptureView({ onCaptured, onSkip }: PhotoConsentCaptureViewProps) {
  const nativeCameraRef = useRef<HTMLInputElement | null>(null);
  const galleryRef = useRef<HTMLInputElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraBusy, setCameraBusy] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);

  const stopStream = () => {
    if (streamRef.current) {
      for (const t of streamRef.current.getTracks()) {
        t.stop();
      }
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraOpen(false);
  };

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        for (const t of streamRef.current.getTracks()) {
          t.stop();
        }
        streamRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (cameraOpen && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      void videoRef.current.play().catch(() => {});
    }
  }, [cameraOpen]);

  async function openDirectCamera() {
    setCameraError(null);
    if (
      typeof window !== "undefined" &&
      window.isSecureContext &&
      typeof navigator !== "undefined" &&
      navigator.mediaDevices?.getUserMedia
    ) {
      setCameraBusy(true);
      try {
        let stream: MediaStream;
        try {
          stream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
            audio: false,
          });
        } catch {
          stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        }
        streamRef.current = stream;
        setCameraOpen(true);
        setCameraBusy(false);
        return;
      } catch {
        setCameraBusy(false);
        // Fall through to native <input capture="environment"> below
      }
    }

    // Mobile HTTP or fallback: trigger native OS camera directly
    nativeCameraRef.current?.click();
  }

  function handleSnapFromVideo() {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) {
      setCameraError("Camera feed is still starting. Please try again in a moment.");
      return;
    }
    const maxDim = 640;
    const scale = Math.min(1, maxDim / Math.max(video.videoWidth, video.videoHeight));
    const w = Math.max(1, Math.round(video.videoWidth * scale));
    const h = Math.max(1, Math.round(video.videoHeight * scale));
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, w, h);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.85);
    stopStream();
    onCaptured(dataUrl, "Camera photo");
  }

  async function handleFileSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setCameraError(null);
    try {
      const { dataUrl } = await compressImageFileToBase64(file, 640);
      stopStream();
      onCaptured(dataUrl, file.name);
    } catch {
      setCameraError("Could not process that image file. Please try another photo.");
    } finally {
      e.target.value = "";
    }
  }

  return (
    <div className="space-y-6">
      <div className="space-y-2.5">
        <Eyebrow>OPTIONAL IDENTIFICATION</Eyebrow>
        <MobileTitle>
          A photo can help
          <br />
          if you get separated.
        </MobileTitle>
        <MobileSubtitle>
          You decide whether to enable face-assisted identification.
        </MobileSubtitle>
      </div>

      <SurfaceCard className="space-y-3">
        <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
          Used only for reunification
        </h2>
        <p className="text-[14px] leading-[1.55] text-[#4B5E65]">
          Authorised staff can compare a consented photo with registration records. A suggested match always needs human verification.
        </p>
        <p className="text-[14px] leading-[1.55] text-[#4B5E65]">
          Your photo and face template are not public. You can ask staff to withdraw consent and remove them under the event retention policy.
        </p>
      </SurfaceCard>

      <input
        ref={nativeCameraRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={handleFileSelected}
      />
      <input
        ref={galleryRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={handleFileSelected}
      />

      {cameraError && (
        <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
          {cameraError}
        </div>
      )}

      {cameraOpen ? (
        <SurfaceCard className="space-y-3.5">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
              LIVE CAMERA ACTIVE
            </span>
            <button
              type="button"
              onClick={stopStream}
              className="text-[12px] font-semibold text-[#52646B] inline-flex items-center gap-1"
            >
              <X className="w-4 h-4" />
              Close
            </button>
          </div>
          <div className="rounded-[12px] overflow-hidden bg-black">
            <video
              ref={videoRef}
              playsInline
              muted
              autoPlay
              className="w-full max-h-72 object-cover"
            />
          </div>
          <button type="button" onClick={handleSnapFromVideo} className={primaryTealBtnClass}>
            <Camera className="w-4 h-4 mr-2" />
            Capture &amp; upload photo
          </button>
          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={() => nativeCameraRef.current?.click()}
              className={secondaryWhiteBtnClass}
            >
              Phone camera
            </button>
            <button
              type="button"
              onClick={() => galleryRef.current?.click()}
              className={secondaryWhiteBtnClass}
            >
              Gallery
            </button>
          </div>
        </SurfaceCard>
      ) : (
        <div className="space-y-3">
          <button
            type="button"
            disabled={cameraBusy}
            onClick={() => void openDirectCamera()}
            className={primaryTealBtnClass}
          >
            <Camera className="w-4 h-4 mr-2" />
            {cameraBusy ? "Opening camera..." : "I consent · continue to photo"}
          </button>
          <button
            type="button"
            onClick={() => galleryRef.current?.click()}
            className={secondaryWhiteBtnClass}
          >
            <ImageIcon className="w-4 h-4 mr-2 text-[#087F70]" />
            I consent · choose from gallery
          </button>
          <button type="button" onClick={onSkip} className={secondaryWhiteBtnClass}>
            Continue without a photo
          </button>
        </div>
      )}

      <p className="text-[12px] text-[#52646B]">
        A guardian must provide consent for a child.
      </p>
    </div>
  );
}
