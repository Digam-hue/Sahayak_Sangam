/**
 * Resize and encode an image File into a compact JPEG data URL for upload & embedding generation.
 */
export function compressImageFileToBase64(file: File, maxDim = 640): Promise<{ dataUrl: string; mimeType: string }> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read selected image file."));
    reader.onload = () => {
      const rawUrl = typeof reader.result === "string" ? reader.result : "";
      const img = new Image();
      img.onerror = () => resolve({ dataUrl: rawUrl, mimeType: file.type || "image/jpeg" });
      img.onload = () => {
        const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1));
        const w = Math.max(1, Math.round(img.width * scale));
        const h = Math.max(1, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve({ dataUrl: rawUrl, mimeType: file.type || "image/jpeg" });
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        resolve({ dataUrl: canvas.toDataURL("image/jpeg", 0.85), mimeType: "image/jpeg" });
      };
      img.src = rawUrl;
    };
    reader.readAsDataURL(file);
  });
}
