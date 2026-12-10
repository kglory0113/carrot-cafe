"""보고서 첨부용 공개 URL QR코드 생성 스크립트.

사용 예시:
    python scripts/generate_qr.py https://your-app-name.streamlit.app
"""

from __future__ import annotations

import sys
from pathlib import Path

import qrcode


def main() -> None:
    if len(sys.argv) < 2:
        print("사용법: python scripts/generate_qr.py <공개_URL> [출력_파일경로]")
        sys.exit(1)

    url = sys.argv[1].strip()
    out_path = Path(sys.argv[2]) if len(sys.argv) >= 3 else Path("docs/carrot_cafe_qr.png")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#3D2B1F", back_color="#FFFDF9")
    img.save(out_path)
    print(f"QR 코드가 생성되었습니다: {out_path.resolve()} (URL: {url})")


if __name__ == "__main__":
    main()
