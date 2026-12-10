"""Streamlit 앱 주요 화면 렌더링 스모크 테스트."""

from __future__ import annotations

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_app_renders_all_pages_without_exception() -> None:
    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
    at.run()
    assert not at.exception

    nav_keys = [
        "top_nav_메뉴 조회",
        "top_nav_메뉴 등록",
        "top_nav_메뉴 수정",
        "top_nav_메뉴 삭제",
        "top_nav_원재료 재고",
        "top_nav_주문 관리",
        "top_nav_소개",
        "top_nav_홈",
    ]
    for key in nav_keys:
        at.button(key=key).click().run()
        assert not at.exception, f"{key} 페이지 렌더링 중 예외 발생: {at.exception}"
