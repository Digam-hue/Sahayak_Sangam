import argparse
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw
import qrcode
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db.session import SessionLocal  # noqa: E402
from app.models.auth import User, UserRole  # noqa: E402
from app.models.event import Event  # noqa: E402
from app.services.qr_service import generate_qr_batch  # noqa: E402


def render_labeled_qr_png(qr_url: str, label_line1: str, label_line2: str, out_path: Path) -> None:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(qr_url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#0F2744", back_color="white").convert("RGB")

    w, h = qr_img.size
    canvas = Image.new("RGB", (w, h + 46), "white")
    canvas.paste(qr_img, (0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.text((10, h + 4), label_line1, fill="#0F2744")
    draw.text((10, h + 22), label_line2, fill="#0F766E")
    canvas.save(out_path, format="PNG")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pre-generate independent QR codes into a flat folder")
    parser.add_argument("--batch-code", default="IND", help="Batch code prefix")
    parser.add_argument("--count", type=int, default=15, help="Number of independent QR codes")
    parser.add_argument("--pack-size", type=int, default=1, help="Tags per pack (1 = completely independent)")
    parser.add_argument("--base-url", default="http://192.168.27.30:5173", help="Frontend base URL (LAN or localhost)")
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parents[1] / "generated_qr_packs"),
        help="Output root folder",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        event = db.execute(select(Event).where(Event.is_active.is_(True)).limit(1)).scalar_one_or_none()
        if event is None:
            raise RuntimeError("No active event found. Run scripts/seed_demo.py first.")
        admin = db.execute(
            select(User).where(User.role == UserRole.SUPER_ADMIN, User.is_active.is_(True)).limit(1)
        ).scalar_one_or_none()
        if admin is None:
            raise RuntimeError("No active SUPER_ADMIN found. Run scripts/seed_demo.py first.")

        batch = generate_qr_batch(
            db,
            event_id=event.id,
            batch_code=args.batch_code,
            pack_count=args.count,
            pack_size=args.pack_size,
            base_url=args.base_url,
            created_by=admin,
        )

    batch_dir = Path(args.out_dir) / batch.batch_code
    batch_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "batch_code": batch.batch_code,
        "event_id": str(batch.event_id),
        "total_qr_codes": batch.tag_count,
        "independent": args.pack_size == 1,
        "qr_codes": [],
    }

    cards_html: list[str] = []

    for pack in batch.packs:
        for tag in pack.tags:
            img_name = f"{tag.printable_ref}.png"
            if args.pack_size == 1:
                img_path = batch_dir / img_name
                rel_path = img_name
            else:
                pack_dir = batch_dir / pack.pack_code
                pack_dir.mkdir(parents=True, exist_ok=True)
                img_path = pack_dir / img_name
                rel_path = f"{pack.pack_code}/{img_name}"

            render_labeled_qr_png(
                tag.qr_url,
                f"REF: {tag.printable_ref}",
                "SANGAM SAHAYAK",
                img_path,
            )
            manifest["qr_codes"].append(
                {
                    "printable_ref": tag.printable_ref,
                    "raw_token": tag.raw_token,
                    "qr_url": tag.qr_url,
                    "png_file": rel_path,
                }
            )
            cards_html.append(
                f'<div class="card"><img src="{rel_path}" alt="{tag.printable_ref}"/>'
                f'<div class="ref">{tag.printable_ref}</div>'
                f'<div class="url"><a href="{tag.qr_url}">Open Tag</a></div></div>'
            )

    manifest_path = batch_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    html_path = batch_dir / "printable_sheet.html"
    html_path.write_text(
        f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Sangam Independent QR Tags ({batch.batch_code})</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; color: #0f2744; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 14px; }}
  .card {{ border: 1px dashed #94a3b8; border-radius: 8px; padding: 12px; text-align: center; page-break-inside: avoid; }}
  .card img {{ width: 160px; height: auto; }}
  .ref {{ font-family: monospace; font-weight: bold; font-size: 14px; margin-top: 4px; }}
  .code {{ font-size: 12px; margin-top: 4px; }}
  .url {{ font-size: 12px; margin-top: 4px; }}
  code {{ background: #fef3c7; padding: 2px 6px; border-radius: 4px; }}
</style>
</head>
<body>
  <h1>Sangam Sahayak — Independent Pre-Generated QR Codes ({batch.batch_code})</h1>
  <p>Total Independent QR Codes: {batch.tag_count}. Each QR is unassigned until a parent activates it and links family members under one Family ID.</p>
  <div class="grid">{"".join(cards_html)}</div>
</body>
</html>
""",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "output_folder": str(batch_dir),
                "manifest_file": str(manifest_path),
                "printable_html": str(html_path),
                "independent_qr_count": batch.tag_count,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
