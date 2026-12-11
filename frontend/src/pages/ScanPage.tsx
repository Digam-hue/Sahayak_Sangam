import { useNavigate } from "react-router-dom";
import { Eyebrow, MobileSubtitle, MobileTitle, SurfaceCard } from "../components/MobileUI";
import { QrScannerInput } from "../components/QrScannerInput";

export function ScanPage() {
  const navigate = useNavigate();

  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Eyebrow>WRISTBAND SCANNER</Eyebrow>
        <MobileTitle>Scan their wristband</MobileTitle>
        <MobileSubtitle>
          Scan the Sangam QR wristband or enter its reference code below.
        </MobileSubtitle>
      </div>

      <SurfaceCard>
        <QrScannerInput
          onDetected={(value) => navigate(`/tag/${encodeURIComponent(value)}`)}
          submitLabel="Open wristband"
        />
      </SurfaceCard>
    </div>
  );
}
