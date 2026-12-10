"""
당근 카페 (Carrot Cafe) 웹 기반 주문 및 재고 관리 시스템 (Streamlit).
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd
import streamlit as st

from db import (
    DatabaseError,
    DBClient,
    ValidationError,
    check_ingredient_delete_references,
    check_menu_delete_references,
    create_ingredient,
    create_menu,
    create_order,
    delete_ingredient,
    delete_menu,
    delete_order,
    get_category_distribution,
    get_dashboard_metrics,
    get_db_config,
    get_menu_by_id,
    get_order_items,
    get_related_menus,
    get_top_selling_menus,
    init_database,
    list_categories,
    search_ingredients,
    search_menus,
    search_orders,
    update_ingredient,
    update_menu,
    update_order_status,
)

# ----------------------------------------------------------------------------
# 페이지 설정 & 커스텀 CSS (당근 카페 테마)
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="당근 카페 | 주문·재고 관리 시스템",
    page_icon="🥕",
    layout="wide",
    initial_sidebar_state="expanded",
)

CARROT_CSS = """
<style>
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2.5rem;
    }
    .carrot-header {
        background: linear-gradient(135deg, #FF6B2B 0%, #FF8E53 60%, #FFA94D 100%);
        padding: 1.1rem 1.5rem;
        border-radius: 14px;
        color: #FFFFFF;
        box-shadow: 0 4px 14px rgba(255, 107, 43, 0.22);
        margin-bottom: 1rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.75rem;
    }
    .carrot-header-title {
        font-size: 1.45rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        margin: 0;
    }
    .carrot-header-sub {
        font-size: 0.88rem;
        opacity: 0.94;
        margin-top: 0.2rem;
    }
    .db-badge {
        background: rgba(255, 255, 255, 0.2);
        border: 1px solid rgba(255, 255, 255, 0.45);
        padding: 0.35rem 0.8rem;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
        color: #FFFFFF;
    }
    .section-card {
        background: #FFFFFF;
        border: 1px solid #F1DFCE;
        border-radius: 12px;
        padding: 1rem 1.15rem;
        margin-bottom: 0.9rem;
        box-shadow: 0 2px 8px rgba(61, 43, 31, 0.04);
    }
    .section-title {
        font-size: 1.03rem;
        font-weight: 700;
        color: #D94E14;
        margin-bottom: 0.65rem;
        border-bottom: 2px solid #FFE8D6;
        padding-bottom: 0.35rem;
    }
    .kpi-box {
        background: #FFFFFF;
        border: 1px solid #F1DFCE;
        border-left: 5px solid #FF6B2B;
        border-radius: 10px;
        padding: 0.8rem 1rem;
        box-shadow: 0 2px 6px rgba(61, 43, 31, 0.04);
    }
    .kpi-box-green {
        border-left-color: #2E7D32;
    }
    .kpi-box-red {
        border-left-color: #D32F2F;
    }
    .kpi-box-amber {
        border-left-color: #F59E0B;
    }
    .kpi-label {
        font-size: 0.82rem;
        color: #7A5C48;
        font-weight: 600;
    }
    .kpi-value {
        font-size: 1.55rem;
        font-weight: 800;
        color: #3D2B1F;
        margin-top: 0.15rem;
    }
    .status-ok {
        display: inline-block;
        background: #E8F5E9;
        color: #2E7D32;
        padding: 0.15rem 0.55rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
    }
    .status-soldout {
        display: inline-block;
        background: #FFEBEE;
        color: #C62828;
        padding: 0.15rem 0.55rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
    }
    .confirm-danger-box {
        background: #FFF5F5;
        border: 2px solid #EF5350;
        border-radius: 12px;
        padding: 1rem 1.2rem;
        margin: 0.8rem 0;
        color: #B71C1C;
    }
    .detail-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.9rem;
    }
    .detail-table th {
        text-align: left;
        width: 34%;
        padding: 0.45rem 0.5rem;
        color: #7A5C48;
        border-bottom: 1px solid #F6E6D7;
        background: #FFF9F3;
    }
    .detail-table td {
        padding: 0.45rem 0.6rem;
        color: #3D2B1F;
        border-bottom: 1px solid #F6E6D7;
    }
</style>
"""
st.markdown(CARROT_CSS, unsafe_allow_html=True)

PAGES = [
    ("홈", "🏠 홈"),
    ("메뉴 조회", "🔍 메뉴 조회"),
    ("메뉴 등록", "➕ 메뉴 등록"),
    ("메뉴 수정", "✏️ 메뉴 수정"),
    ("메뉴 삭제", "🗑️ 메뉴 삭제"),
    ("원재료 재고", "📦 원재료 재고"),
    ("주문 관리", "🧾 주문 관리"),
    ("소개", "ℹ️ 시스템 소개"),
]
PAGE_KEYS = [p[0] for p in PAGES]
PAGE_LABELS = {k: lbl for k, lbl in PAGES}


@st.cache_resource
def get_client_and_init() -> DBClient:
    client = DBClient(get_db_config())
    init_database(client)
    return client


def init_session_state() -> None:
    defaults: dict[str, Any] = {
        "current_page": "홈",
        "selected_menu_id": 1,
        "menu_page_num": 1,
        "confirm_delete_menu_id": None,
        "confirm_delete_ing_id": None,
        "confirm_delete_order_id": None,
        "order_cart": [],
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def navigate_to(page: str, menu_id: int | None = None) -> None:
    st.session_state["current_page"] = page
    if menu_id is not None:
        st.session_state["selected_menu_id"] = int(menu_id)
    st.session_state["confirm_delete_menu_id"] = None


def render_header(client: DBClient) -> None:
    db_badge = (
        "☁️ Turso Cloud DB 연결됨"
        if client.is_turso
        else "💾 로컬 SQLite 모드 (테스트/개발)"
    )
    st.markdown(
        f"""
        <div class="carrot-header">
            <div>
                <div class="carrot-header-title">🥕 당근 카페 (Carrot Cafe) 주문·재고 관리 시스템</div>
                <div class="carrot-header-sub">제주 구좌 햇당근 컨셉 카페의 메뉴·원재료·주문을 통합 관리하는 데이터베이스 웹 응용시스템</div>
            </div>
            <div class="db-badge">{db_badge}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    nav_cols = st.columns(len(PAGES))
    for col, (key, label) in zip(nav_cols, PAGES):
        is_active = st.session_state["current_page"] == key
        if col.button(
            label,
            key=f"top_nav_{key}",
            type="primary" if is_active else "secondary",
            use_container_width=True,
        ):
            navigate_to(key)
            st.rerun()


def render_sidebar(client: DBClient) -> None:
    with st.sidebar:
        st.markdown("## 🥕 당근 카페 메뉴")
        st.caption("원하는 관리 기능을 선택하세요.")
        for key, label in PAGES:
            is_active = st.session_state["current_page"] == key
            if st.button(
                label,
                key=f"side_nav_{key}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                navigate_to(key)
                st.rerun()

        st.divider()
        metrics = get_dashboard_metrics(client)
        st.markdown("### 📊 실시간 요약")
        st.write(f"• 등록 메뉴: **{metrics['total_menus']}개** (판매중 {metrics['available_menus']}개)")
        st.write(f"• 진행중 주문: **{metrics['active_orders']}건**")
        if metrics["low_stock_count"] > 0:
            st.warning(f"⚠️ 안전재고 미만 원재료 **{metrics['low_stock_count']}건**")
        else:
            st.success("✅ 모든 원재료 재고 양호")


# ============================================================================
# 1. 홈 (대시보드)
# ============================================================================
def page_home(client: DBClient) -> None:
    metrics = get_dashboard_metrics(client)
    st.subheader("🏠 당근 카페 운영 대시보드")
    st.caption("메뉴 판매 현황, 원재료 안전재고 알림, 실시간 주문 및 매출 통계를 한눈에 확인합니다.")

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(
            f'<div class="kpi-box"><div class="kpi-label">총 등록 메뉴</div><div class="kpi-value">{metrics["total_menus"]}종</div></div>',
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f'<div class="kpi-box kpi-box-green"><div class="kpi-label">판매 가능 메뉴</div><div class="kpi-value">{metrics["available_menus"]}종</div></div>',
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f'<div class="kpi-box kpi-box-amber"><div class="kpi-label">진행 중 주문</div><div class="kpi-value">{metrics["active_orders"]}건</div></div>',
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f'<div class="kpi-box"><div class="kpi-label">누적 유효 매출</div><div class="kpi-value">{metrics["total_revenue"]:,}원</div></div>',
            unsafe_allow_html=True,
        )
    with c5:
        box_cls = "kpi-box kpi-box-red" if metrics["low_stock_count"] > 0 else "kpi-box kpi-box-green"
        st.markdown(
            f'<div class="{box_cls}"><div class="kpi-label">재고 부족 원재료</div><div class="kpi-value">{metrics["low_stock_count"]}건</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    left, right = st.columns([1.15, 1])

    with left:
        st.markdown('<div class="section-card"><div class="section-title">🏆 인기 판매 메뉴 TOP 5</div>', unsafe_allow_html=True)
        top_menus = get_top_selling_menus(client, limit=5)
        if top_menus:
            df_top = pd.DataFrame(top_menus)
            df_top_display = df_top.rename(
                columns={
                    "menu_name": "메뉴명",
                    "category_name": "카테고리",
                    "sold_qty": "판매수량",
                    "revenue": "매출액(원)",
                }
            )
            st.bar_chart(df_top_display.set_index("메뉴명")["판매수량"], color="#FF6B2B")
            st.dataframe(df_top_display, use_container_width=True, hide_index=True)
        else:
            st.info("집계된 주문 데이터가 없습니다.")
        st.markdown("</div>", unsafe_allow_html=True)

    with right:
        st.markdown('<div class="section-card"><div class="section-title">📂 카테고리별 메뉴 분포</div>', unsafe_allow_html=True)
        cat_dist = get_category_distribution(client)
        if cat_dist:
            df_cat = pd.DataFrame(cat_dist).rename(
                columns={
                    "category_name": "카테고리",
                    "menu_count": "메뉴 수",
                    "stock_sum": "총 일일재고",
                }
            )
            st.bar_chart(df_cat.set_index("카테고리")["메뉴 수"], color="#FFA94D")
            st.dataframe(df_cat, use_container_width=True, hide_index=True)
        st.markdown("</div>", unsafe_allow_html=True)

    # 안전재고 부족 원재료 알림 + 빠른 이동
    st.markdown('<div class="section-card"><div class="section-title">🚨 안전재고 미만 원재료 알림</div>', unsafe_allow_html=True)
    low_ings = search_ingredients(client, low_stock_only=True)
    if low_ings:
        df_low = pd.DataFrame(low_ings)[
            ["ingredient_id", "ingredient_name", "storage_type", "stock_qty", "min_stock_qty", "unit", "supplier"]
        ].rename(
            columns={
                "ingredient_id": "ID",
                "ingredient_name": "원재료명",
                "storage_type": "보관",
                "stock_qty": "현재고",
                "min_stock_qty": "안전재고",
                "unit": "단위",
                "supplier": "공급처",
            }
        )
        st.dataframe(df_low, use_container_width=True, hide_index=True)
        if st.button("📦 원재료 재고 관리로 이동하여 보충하기", type="primary"):
            navigate_to("원재료 재고")
            st.rerun()
    else:
        st.success("현재 안전재고 미만으로 떨어진 원재료가 없습니다.")
    st.markdown("</div>", unsafe_allow_html=True)


# ============================================================================
# 2. 메뉴 조회 (검색 + 페이지네이션 + 상세정보 + 관련메뉴 + 빠른작업)
# ============================================================================
def page_menu_search(client: DBClient) -> None:
    st.subheader("🔍 메뉴 조회")
    st.caption("등록된 당근 카페 메뉴를 조건별로 검색하고 상세 정보와 관련 메뉴를 조회할 수 있습니다.")

    categories = list_categories(client)
    cat_options: dict[str, int | None] = {"전체 카테고리": None}
    for c in categories:
        cat_options[c["category_name"]] = int(c["category_id"])

    col_left, col_right = st.columns([1.65, 1.0], gap="large")

    with col_left:
        # 검색 조건 박스
        st.markdown('<div class="section-card"><div class="section-title">🔍 검색 조건</div>', unsafe_allow_html=True)
        s1, s2, s3 = st.columns([2.2, 1.1, 1.1])
        with s1:
            keyword = st.text_input(
                "검색 키워드",
                placeholder="메뉴명, 주재료, 설명 등을 입력하세요...",
                key="menu_search_kw",
            )
        with s2:
            search_field = st.selectbox("검색 기준", ["전체", "메뉴명", "주재료", "설명"], key="menu_search_field")
        with s3:
            avail_filter = st.selectbox("판매 상태", ["전체", "판매가능", "품절/중지"], key="menu_avail_filter")

        f1, f2, f3 = st.columns([1.6, 1.2, 1.0])
        with f1:
            selected_cat_label = st.selectbox("카테고리", list(cat_options.keys()), key="menu_cat_filter")
        with f2:
            st.write("")
            sig_only = st.checkbox("⭐ 시그니처 메뉴만 보기", key="menu_sig_filter")
        with f3:
            st.write("")
            if st.button("🔍 검색", type="primary", use_container_width=True):
                st.session_state["menu_page_num"] = 1
        st.markdown("</div>", unsafe_allow_html=True)

        # 검색 실행
        results = search_menus(
            client,
            keyword=keyword,
            search_field=search_field,
            category_id=cat_options[selected_cat_label],
            availability=avail_filter,
            signature_only=sig_only,
        )
        total_count = len(results)

        st.markdown(f'<div class="section-card"><div class="section-title">📋 검색 결과 (총 {total_count}건)</div>', unsafe_allow_html=True)

        if total_count == 0:
            st.info("조건에 일치하는 메뉴가 없습니다. 검색 조건을 변경해 보세요.")
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            p_col1, p_col2 = st.columns([3, 1])
            with p_col2:
                page_size = st.selectbox("페이지당", [10, 5, 20], index=0, key="menu_page_size")

            total_pages = max(1, math.ceil(total_count / page_size))
            if st.session_state["menu_page_num"] > total_pages:
                st.session_state["menu_page_num"] = total_pages
            curr_page = st.session_state["menu_page_num"]
            start_idx = (curr_page - 1) * page_size
            page_rows = results[start_idx : start_idx + page_size]

            df_display = pd.DataFrame(
                [
                    {
                        "메뉴ID": r["menu_id"],
                        "메뉴명": ("⭐ " if r["is_signature"] else "") + r["menu_name"],
                        "카테고리": r["category_name"],
                        "주재료": r["main_ingredient_name"],
                        "가격": f"{r['price']:,}원",
                        "재고수량": r["daily_stock"],
                        "판매가능": "가능" if (r["is_available"] and r["daily_stock"] > 0) else "품절",
                    }
                    for r in page_rows
                ]
            )

            event = st.dataframe(
                df_display,
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="menu_result_table",
            )
            selected_rows = event.selection.rows if event and hasattr(event, "selection") else []
            if selected_rows:
                chosen_row = page_rows[selected_rows[0]]
                st.session_state["selected_menu_id"] = int(chosen_row["menu_id"])

            # 드롭다운으로도 메뉴 선택 가능하게 보조 제공
            menu_id_to_label = {r["menu_id"]: f"[{r['menu_id']}] {r['menu_name']}" for r in results}
            if st.session_state["selected_menu_id"] not in menu_id_to_label:
                st.session_state["selected_menu_id"] = results[0]["menu_id"]

            selected_from_box = st.selectbox(
                "상세 보기할 메뉴 선택 (표의 행을 클릭해도 바로 반영됩니다)",
                options=list(menu_id_to_label.keys()),
                format_func=lambda mid: menu_id_to_label[mid],
                index=list(menu_id_to_label.keys()).index(st.session_state["selected_menu_id"]),
                key="menu_detail_picker",
            )
            if selected_from_box != st.session_state["selected_menu_id"]:
                st.session_state["selected_menu_id"] = int(selected_from_box)
                st.rerun()

            # 페이지네이션 버튼
            pg1, pg2, pg3 = st.columns([1, 2, 1])
            with pg1:
                if st.button("◀ 이전", disabled=(curr_page <= 1), use_container_width=True):
                    st.session_state["menu_page_num"] = curr_page - 1
                    st.rerun()
            with pg2:
                st.markdown(
                    f"<div style='text-align:center; padding-top:0.35rem; font-weight:600;'>페이지 {curr_page} / {total_pages}</div>",
                    unsafe_allow_html=True,
                )
            with pg3:
                if st.button("다음 ▶", disabled=(curr_page >= total_pages), use_container_width=True):
                    st.session_state["menu_page_num"] = curr_page + 1
                    st.rerun()

            st.markdown("</div>", unsafe_allow_html=True)

        # 하단 통계 카드 (슬라이드 4 참고)
        metrics = get_dashboard_metrics(client)
        soldout_cnt = metrics["total_menus"] - metrics["available_menus"]
        st.markdown('<div class="section-card"><div class="section-title">📊 메뉴 통계</div>', unsafe_allow_html=True)
        m1, m2, m3 = st.columns(3)
        with m1:
            st.metric("총 메뉴 수", f"{metrics['total_menus']}개")
        with m2:
            st.metric("판매 가능 메뉴", f"{metrics['available_menus']}개")
        with m3:
            st.metric("품절 / 중지 메뉴", f"{soldout_cnt}개")
        st.markdown("</div>", unsafe_allow_html=True)

    # 우측 상세 정보 + 관련 메뉴 + 빠른 작업
    with col_right:
        detail = get_menu_by_id(client, st.session_state["selected_menu_id"])
        st.markdown('<div class="section-card"><div class="section-title">📄 선택한 메뉴 상세 정보</div>', unsafe_allow_html=True)
        if detail:
            is_sellable = bool(detail["is_available"]) and int(detail["daily_stock"]) > 0
            badge_html = (
                '<span class="status-ok">판매 가능</span>'
                if is_sellable
                else '<span class="status-soldout">품절 / 판매중지</span>'
            )
            sig_text = "⭐ 시그니처 메뉴" if detail["is_signature"] else "일반 메뉴"
            st.markdown(
                f"""
                <table class="detail-table">
                    <tr><th>메뉴ID</th><td>{detail['menu_id']}</td></tr>
                    <tr><th>메뉴명</th><td><strong>{detail['menu_name']}</strong></td></tr>
                    <tr><th>카테고리</th><td>{detail['category_name']}</td></tr>
                    <tr><th>판매가격</th><td><strong>{detail['price']:,}원</strong></td></tr>
                    <tr><th>주재료</th><td>{detail['main_ingredient_name']} (보유 {detail['ingredient_stock']} {detail['ingredient_unit']})</td></tr>
                    <tr><th>일일 재고수량</th><td>{detail['daily_stock']}개</td></tr>
                    <tr><th>판매 상태</th><td>{badge_html}</td></tr>
                    <tr><th>구분</th><td>{sig_text}</td></tr>
                    <tr><th>메뉴 소개</th><td>{detail['description'] or '-'}</td></tr>
                </table>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.info("좌측 목록에서 메뉴를 선택하세요.")
        st.markdown("</div>", unsafe_allow_html=True)

        # 관련 메뉴 (같은 카테고리)
        if detail:
            st.markdown('<div class="section-card"><div class="section-title">🔗 관련 메뉴 (같은 카테고리)</div>', unsafe_allow_html=True)
            related = get_related_menus(client, int(detail["category_id"]), int(detail["menu_id"]), limit=4)
            if related:
                df_rel = pd.DataFrame(
                    [
                        {
                            "ID": r["menu_id"],
                            "메뉴명": r["menu_name"],
                            "가격": f"{r['price']:,}원",
                            "재고": r["daily_stock"],
                        }
                        for r in related
                    ]
                )
                st.dataframe(df_rel, use_container_width=True, hide_index=True)
            else:
                st.caption("같은 카테고리의 다른 메뉴가 없습니다.")
            st.markdown("</div>", unsafe_allow_html=True)

        # 빠른 작업 버튼
        st.markdown('<div class="section-card"><div class="section-title">⚡ 빠른 작업</div>', unsafe_allow_html=True)
        q1, q2, q3 = st.columns(3)
        with q1:
            if st.button("➕ 새 메뉴 등록", use_container_width=True):
                navigate_to("메뉴 등록")
                st.rerun()
        with q2:
            if st.button("✏️ 선택 메뉴 수정", disabled=(detail is None), use_container_width=True):
                navigate_to("메뉴 수정", int(detail["menu_id"]))
                st.rerun()
        with q3:
            if st.button("🗑️ 선택 메뉴 삭제", disabled=(detail is None), use_container_width=True):
                navigate_to("메뉴 삭제", int(detail["menu_id"]))
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)


# ============================================================================
# 3. 메뉴 등록 (Create)
# ============================================================================
def page_menu_create(client: DBClient) -> None:
    st.subheader("➕ 새 메뉴 등록")
    st.caption("당근 카페에 새로운 음료 또는 베이커리 메뉴를 등록합니다. (입력값 유효성 검증 포함)")

    categories = list_categories(client)
    ingredients = search_ingredients(client)
    cat_map = {c["category_id"]: c["category_name"] for c in categories}
    ing_map = {i["ingredient_id"]: f"{i['ingredient_name']} ({i['storage_type']}, 잔여 {i['stock_qty']}{i['unit']})" for i in ingredients}

    with st.form("create_menu_form", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            menu_name = st.text_input("메뉴명 *", placeholder="예: 당근 허니 라떼")
            category_id = st.selectbox("카테고리 *", options=list(cat_map.keys()), format_func=lambda x: cat_map[x])
            main_ingredient_id = st.selectbox("핵심 주재료 *", options=list(ing_map.keys()), format_func=lambda x: ing_map[x])
        with c2:
            price = st.number_input("판매가격 (원) *", min_value=100, max_value=1000000, value=6000, step=100)
            daily_stock = st.number_input("초기 일일 재고수량 *", min_value=0, max_value=10000, value=20, step=1)
            chk1, chk2 = st.columns(2)
            with chk1:
                is_signature = st.checkbox("⭐ 시그니처 메뉴")
            with chk2:
                is_available = st.checkbox("✅ 즉시 판매 가능", value=True)

        description = st.text_area("메뉴 소개", placeholder="메뉴의 맛과 특징을 입력하세요.")
        submitted = st.form_submit_button("🥕 메뉴 등록하기", type="primary", use_container_width=True)

        if submitted:
            try:
                new_id = create_menu(
                    client=client,
                    menu_name=menu_name,
                    category_id=int(category_id),
                    main_ingredient_id=int(main_ingredient_id),
                    price=int(price),
                    daily_stock=int(daily_stock),
                    is_signature=is_signature,
                    is_available=is_available,
                    description=description,
                )
                st.session_state["selected_menu_id"] = new_id
                st.success(f"✅ 새 메뉴 '{menu_name.strip()}' (ID: {new_id})가 성공적으로 등록되었습니다!")
            except (ValidationError, DatabaseError) as exc:
                st.error(f"❌ 등록 실패: {exc}")


# ============================================================================
# 4. 메뉴 수정 (Update)
# ============================================================================
def page_menu_update(client: DBClient) -> None:
    st.subheader("✏️ 메뉴 정보 수정")
    st.caption("등록된 메뉴의 가격, 재고, 주재료, 판매 상태를 수정합니다.")

    all_menus = search_menus(client)
    if not all_menus:
        st.warning("수정할 메뉴가 없습니다. 먼저 메뉴를 등록해 주세요.")
        return

    menu_map = {m["menu_id"]: f"[{m['menu_id']}] {m['menu_name']} ({m['price']:,}원)" for m in all_menus}
    default_id = st.session_state.get("selected_menu_id")
    if default_id not in menu_map:
        default_id = all_menus[0]["menu_id"]

    target_id = st.selectbox(
        "수정할 메뉴 선택",
        options=list(menu_map.keys()),
        format_func=lambda x: menu_map[x],
        index=list(menu_map.keys()).index(default_id),
        key="update_menu_selector",
    )
    st.session_state["selected_menu_id"] = int(target_id)
    current = get_menu_by_id(client, int(target_id))
    if not current:
        st.error("선택한 메뉴 정보를 불러올 수 없습니다.")
        return

    categories = list_categories(client)
    ingredients = search_ingredients(client)
    cat_ids = [c["category_id"] for c in categories]
    cat_names = {c["category_id"]: c["category_name"] for c in categories}
    ing_ids = [i["ingredient_id"] for i in ingredients]
    ing_names = {i["ingredient_id"]: f"{i['ingredient_name']} ({i['storage_type']})" for i in ingredients}

    with st.form(f"update_menu_form_{target_id}"):
        c1, c2 = st.columns(2)
        with c1:
            menu_name = st.text_input("메뉴명 *", value=current["menu_name"])
            category_id = st.selectbox(
                "카테고리 *",
                options=cat_ids,
                format_func=lambda x: cat_names[x],
                index=cat_ids.index(current["category_id"]),
            )
            main_ingredient_id = st.selectbox(
                "핵심 주재료 *",
                options=ing_ids,
                format_func=lambda x: ing_names[x],
                index=ing_ids.index(current["main_ingredient_id"]),
            )
        with c2:
            price = st.number_input("판매가격 (원) *", min_value=100, max_value=1000000, value=int(current["price"]), step=100)
            daily_stock = st.number_input("일일 재고수량 *", min_value=0, max_value=10000, value=int(current["daily_stock"]), step=1)
            chk1, chk2 = st.columns(2)
            with chk1:
                is_signature = st.checkbox("⭐ 시그니처 메뉴", value=bool(current["is_signature"]))
            with chk2:
                is_available = st.checkbox("✅ 판매 가능", value=bool(current["is_available"]))

        description = st.text_area("메뉴 소개", value=current["description"])
        submitted = st.form_submit_button("💾 수정 내용 저장하기", type="primary", use_container_width=True)

        if submitted:
            try:
                update_menu(
                    client=client,
                    menu_id=int(target_id),
                    menu_name=menu_name,
                    category_id=int(category_id),
                    main_ingredient_id=int(main_ingredient_id),
                    price=int(price),
                    daily_stock=int(daily_stock),
                    is_signature=is_signature,
                    is_available=is_available,
                    description=description,
                )
                st.success(f"✅ '{menu_name.strip()}' 메뉴 정보가 수정되었습니다.")
            except (ValidationError, DatabaseError) as exc:
                st.error(f"❌ 수정 실패: {exc}")


# ============================================================================
# 5. 메뉴 삭제 (Delete + 무결성 검사 + 2단계 삭제 확인)
# ============================================================================
def page_menu_delete(client: DBClient) -> None:
    st.subheader("🗑️ 메뉴 삭제")
    st.caption("기존 메뉴를 삭제합니다. 주문 내역에서 참조 중인 메뉴는 데이터 무결성을 위해 삭제가 제한됩니다.")

    all_menus = search_menus(client)
    if not all_menus:
        st.info("삭제할 메뉴가 없습니다.")
        return

    menu_map = {m["menu_id"]: f"[{m['menu_id']}] {m['menu_name']} ({m['category_name']}, {m['price']:,}원)" for m in all_menus}
    default_id = st.session_state.get("selected_menu_id")
    if default_id not in menu_map:
        default_id = all_menus[0]["menu_id"]

    target_id = st.selectbox(
        "삭제할 메뉴 선택",
        options=list(menu_map.keys()),
        format_func=lambda x: menu_map[x],
        index=list(menu_map.keys()).index(default_id),
        key="delete_menu_selector",
    )
    current = get_menu_by_id(client, int(target_id))
    if not current:
        return

    ref_count = check_menu_delete_references(client, int(target_id))

    st.markdown(
        f"""
        <div class="section-card">
            <div class="section-title">선택한 메뉴 정보 및 참조 무결성 확인</div>
            <p><strong>메뉴명:</strong> {current['menu_name']} | <strong>카테고리:</strong> {current['category_name']} | <strong>가격:</strong> {current['price']:,}원 | <strong>재고:</strong> {current['daily_stock']}개</p>
            <p><strong>주문상세(OrderItem) 참조 건수:</strong> {ref_count}건</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if ref_count > 0:
        st.error(
            f"🔒 데이터 무결성 보호: '{current['menu_name']}' 메뉴는 기존 주문 상세 내역 **{ref_count}건**에서 외래키(FK)로 참조 중이므로 물리 삭제할 수 없습니다."
        )
        if current["is_available"]:
            if st.button("🚫 대신 '판매 중지(품절)' 상태로 전환하기", type="primary"):
                update_menu(
                    client,
                    menu_id=int(current["menu_id"]),
                    menu_name=current["menu_name"],
                    category_id=int(current["category_id"]),
                    main_ingredient_id=int(current["main_ingredient_id"]),
                    price=int(current["price"]),
                    daily_stock=int(current["daily_stock"]),
                    is_signature=bool(current["is_signature"]),
                    is_available=False,
                    description=current["description"],
                )
                st.success(f"✅ '{current['menu_name']}' 메뉴가 판매 중지 상태로 변경되었습니다.")
                st.rerun()
        else:
            st.info("이미 판매 중지(품절) 상태로 안전하게 비활성화되어 있습니다.")
    else:
        if st.session_state.get("confirm_delete_menu_id") != int(target_id):
            if st.button("🗑️ 삭제 요청하기", type="primary"):
                st.session_state["confirm_delete_menu_id"] = int(target_id)
                st.rerun()
        else:
            st.markdown(
                f"""
                <div class="confirm-danger-box">
                    <strong>⚠️ 선택한 메뉴를 삭제하시겠습니까?</strong><br>
                    메뉴 <strong>[{current['menu_id']}] {current['menu_name']}</strong>을(를) 삭제하면 복구할 수 없습니다.
                </div>
                """,
                unsafe_allow_html=True,
            )
            b1, b2 = st.columns(2)
            with b1:
                if st.button("취소", use_container_width=True):
                    st.session_state["confirm_delete_menu_id"] = None
                    st.rerun()
            with b2:
                if st.button("삭제하기 (최종 확인)", type="primary", use_container_width=True):
                    try:
                        delete_menu(client, int(target_id))
                        st.session_state["confirm_delete_menu_id"] = None
                        remaining = search_menus(client)
                        st.session_state["selected_menu_id"] = remaining[0]["menu_id"] if remaining else 0
                        st.success(f"✅ '{current['menu_name']}' 메뉴가 완전히 삭제되었습니다.")
                        st.rerun()
                    except DatabaseError as exc:
                        st.error(f"❌ 삭제 실패: {exc}")


# ============================================================================
# 6. 원재료 재고 관리 (CRUD)
# ============================================================================
def page_ingredients(client: DBClient) -> None:
    st.subheader("📦 당근 카페 원재료 재고 관리")
    st.caption("제주 구좌 햇당근, 크림치즈, 원두 등 원재료의 재고 수량을 검색·입고·수정·삭제합니다.")

    tab_list, tab_add, tab_edit, tab_del = st.tabs(["📋 재고 검색 & 현황", "➕ 원재료 추가", "✏️ 재고/정보 수정", "🗑️ 원재료 삭제"])

    with tab_list:
        c1, c2, c3 = st.columns([2, 1.2, 1.2])
        with c1:
            ing_kw = st.text_input("원재료명 / 공급처 검색", placeholder="예: 당근, 구좌, 우유...", key="ing_kw")
        with c2:
            storage_filter = st.selectbox("보관방법", ["전체", "냉장", "냉동", "실온"], key="ing_storage")
        with c3:
            st.write("")
            low_only = st.checkbox("🚨 부족 재고만 보기", key="ing_low_only")

        ings = search_ingredients(client, keyword=ing_kw, storage_type=storage_filter, low_stock_only=low_only)
        st.write(f"총 **{len(ings)}건** 조회됨")
        if ings:
            df_ing = pd.DataFrame(
                [
                    {
                        "ID": r["ingredient_id"],
                        "원재료명": r["ingredient_name"],
                        "보관": r["storage_type"],
                        "현재고": r["stock_qty"],
                        "안전재고": r["min_stock_qty"],
                        "단위": r["unit"],
                        "상태": "⚠️ 부족" if r["stock_qty"] < r["min_stock_qty"] else "✅ 정상",
                        "연결메뉴수": r["linked_menu_count"],
                        "공급처": r["supplier"],
                        "최근갱신": r["updated_at"],
                    }
                    for r in ings
                ]
            )
            st.dataframe(df_ing, use_container_width=True, hide_index=True)

            # 빠른 재고 입출고 조정
            st.markdown("#### ⚡ 빠른 재고 입고/소진 반영")
            q1, q2, q3 = st.columns([2, 1, 1])
            ing_opts = {r["ingredient_id"]: f"[{r['ingredient_id']}] {r['ingredient_name']} (현재 {r['stock_qty']}{r['unit']})" for r in ings}
            with q1:
                quick_id = st.selectbox("대상 원재료", list(ing_opts.keys()), format_func=lambda x: ing_opts[x], key="quick_ing_id")
            with q2:
                delta_qty = st.number_input("변동 수량 (+/-)", value=5.0, step=0.5, key="quick_ing_delta")
            with q3:
                st.write("")
                if st.button("재고 반영하기", type="primary", use_container_width=True):
                    target = next(r for r in ings if r["ingredient_id"] == quick_id)
                    new_qty = round(float(target["stock_qty"]) + float(delta_qty), 2)
                    try:
                        update_ingredient(
                            client,
                            ingredient_id=int(target["ingredient_id"]),
                            ingredient_name=target["ingredient_name"],
                            storage_type=target["storage_type"],
                            unit=target["unit"],
                            stock_qty=new_qty,
                            min_stock_qty=float(target["min_stock_qty"]),
                            supplier=target["supplier"],
                        )
                        st.success(f"✅ '{target['ingredient_name']}' 재고가 {new_qty}{target['unit']}로 반영되었습니다.")
                        st.rerun()
                    except (ValidationError, DatabaseError) as exc:
                        st.error(f"❌ 반영 실패: {exc}")
        else:
            st.info("조건에 해당하는 원재료가 없습니다.")

    with tab_add:
        with st.form("add_ingredient_form"):
            a1, a2 = st.columns(2)
            with a1:
                name = st.text_input("원재료명 *", placeholder="예: 제주 한라봉 청")
                storage = st.selectbox("보관방법 *", ["냉장", "냉동", "실온"])
                unit = st.text_input("단위 *", value="kg", placeholder="예: kg, L, g, 개")
            with a2:
                stock = st.number_input("현재 재고량 *", min_value=0.0, value=10.0, step=0.5)
                min_stock = st.number_input("안전 재고량 *", min_value=0.0, value=3.0, step=0.5)
                supplier = st.text_input("공급처", placeholder="예: 서귀포감귤농협")
            if st.form_submit_button("➕ 원재료 등록하기", type="primary", use_container_width=True):
                try:
                    new_id = create_ingredient(client, name, storage, unit, stock, min_stock, supplier)
                    st.success(f"✅ 새 원재료 '{name.strip()}' (ID: {new_id})가 등록되었습니다.")
                except (ValidationError, DatabaseError) as exc:
                    st.error(f"❌ 등록 실패: {exc}")

    with tab_edit:
        all_ings = search_ingredients(client)
        if all_ings:
            ing_map = {i["ingredient_id"]: f"[{i['ingredient_id']}] {i['ingredient_name']}" for i in all_ings}
            edit_id = st.selectbox("수정할 원재료", list(ing_map.keys()), format_func=lambda x: ing_map[x], key="edit_ing_pick")
            cur_ing = next(i for i in all_ings if i["ingredient_id"] == edit_id)
            with st.form(f"edit_ing_form_{edit_id}"):
                e1, e2 = st.columns(2)
                with e1:
                    u_name = st.text_input("원재료명 *", value=cur_ing["ingredient_name"])
                    storage_choices = ["냉장", "냉동", "실온"]
                    u_storage = st.selectbox("보관방법 *", storage_choices, index=storage_choices.index(cur_ing["storage_type"]))
                    u_unit = st.text_input("단위 *", value=cur_ing["unit"])
                with e2:
                    u_stock = st.number_input("현재 재고량 *", min_value=0.0, value=float(cur_ing["stock_qty"]), step=0.5)
                    u_min = st.number_input("안전 재고량 *", min_value=0.0, value=float(cur_ing["min_stock_qty"]), step=0.5)
                    u_sup = st.text_input("공급처", value=cur_ing["supplier"])
                if st.form_submit_button("💾 원재료 수정 저장", type="primary", use_container_width=True):
                    try:
                        update_ingredient(client, int(edit_id), u_name, u_storage, u_unit, u_stock, u_min, u_sup)
                        st.success(f"✅ '{u_name.strip()}' 정보가 수정되었습니다.")
                    except (ValidationError, DatabaseError) as exc:
                        st.error(f"❌ 수정 실패: {exc}")

    with tab_del:
        all_ings = search_ingredients(client)
        if all_ings:
            ing_map = {i["ingredient_id"]: f"[{i['ingredient_id']}] {i['ingredient_name']}" for i in all_ings}
            del_id = st.selectbox("삭제할 원재료", list(ing_map.keys()), format_func=lambda x: ing_map[x], key="del_ing_pick")
            cur_ing = next(i for i in all_ings if i["ingredient_id"] == del_id)
            ref_cnt = check_ingredient_delete_references(client, int(del_id))
            if ref_cnt > 0:
                st.error(f"🔒 '{cur_ing['ingredient_name']}'은(는) 현재 **{ref_cnt}개 메뉴**의 주재료로 참조 중이어서 삭제할 수 없습니다.")
            else:
                if st.session_state.get("confirm_delete_ing_id") != int(del_id):
                    if st.button("🗑️ 원재료 삭제 요청", type="primary", key="req_del_ing"):
                        st.session_state["confirm_delete_ing_id"] = int(del_id)
                        st.rerun()
                else:
                    st.warning(f"⚠️ 정말 원재료 '{cur_ing['ingredient_name']}'을(를) 삭제하시겠습니까?")
                    d1, d2 = st.columns(2)
                    with d1:
                        if st.button("취소", key="cancel_del_ing", use_container_width=True):
                            st.session_state["confirm_delete_ing_id"] = None
                            st.rerun()
                    with d2:
                        if st.button("삭제하기", type="primary", key="do_del_ing", use_container_width=True):
                            try:
                                delete_ingredient(client, int(del_id))
                                st.session_state["confirm_delete_ing_id"] = None
                                st.success("✅ 원재료가 삭제되었습니다.")
                                st.rerun()
                            except DatabaseError as exc:
                                st.error(f"❌ 삭제 실패: {exc}")


# ============================================================================
# 7. 주문 관리 (Orders + OrderItem 1:N CRUD)
# ============================================================================
def page_orders(client: DBClient) -> None:
    st.subheader("🧾 카페 주문 관리 (1:N 주문·주문상세)")
    st.caption("신규 주문을 등록하면 메뉴의 일일 재고가 자동 차감되며, 주문 상태 변경 및 취소를 관리할 수 있습니다.")

    tab_list, tab_new = st.tabs(["📋 주문 목록 & 상태 수정 / 삭제", "➕ 새 주문 등록"])

    with tab_list:
        f1, f2, f3 = st.columns([2, 1, 1])
        with f1:
            ord_kw = st.text_input("주문번호 / 고객명 / 메모 검색", placeholder="예: CC-20261210, 김하늘...", key="ord_kw")
        with f2:
            ord_status = st.selectbox("주문 상태", ["전체", "접수", "제조중", "완료", "취소"], key="ord_status_filter")
        with f3:
            ord_type = st.selectbox("주문 유형", ["전체", "매장", "포장"], key="ord_type_filter")

        orders = search_orders(client, keyword=ord_kw, status=ord_status, order_type=ord_type)
        st.write(f"총 **{len(orders)}건** 조회됨")

        if orders:
            df_orders = pd.DataFrame(
                [
                    {
                        "주문ID": o["order_id"],
                        "주문번호": o["order_number"],
                        "고객명": o["customer_name"],
                        "유형": o["order_type"],
                        "상태": o["status"],
                        "주문내역": o["items_summary"],
                        "총수량": o["total_qty"],
                        "결제금액": f"{o['total_amount']:,}원",
                        "주문시각": o["ordered_at"],
                    }
                    for o in orders
                ]
            )
            st.dataframe(df_orders, use_container_width=True, hide_index=True)

            st.divider()
            order_map = {o["order_id"]: f"[{o['order_number']}] {o['customer_name']} ({o['status']}, {o['total_amount']:,}원)" for o in orders}
            sel_oid = st.selectbox("상세 조회 및 관리할 주문 선택", list(order_map.keys()), format_func=lambda x: order_map[x], key="sel_order_id")
            sel_order = next(o for o in orders if o["order_id"] == sel_oid)
            items = get_order_items(client, int(sel_oid))

            d_left, d_right = st.columns([1.3, 1])
            with d_left:
                st.markdown(f"#### 🧾 주문 상세 항목 ({sel_order['order_number']})")
                if items:
                    df_items = pd.DataFrame(
                        [
                            {
                                "메뉴명": it["menu_name"],
                                "카테고리": it["category_name"],
                                "수량": it["quantity"],
                                "단가": f"{it['unit_price']:,}원",
                                "소계": f"{it['subtotal']:,}원",
                            }
                            for it in items
                        ]
                    )
                    st.dataframe(df_items, use_container_width=True, hide_index=True)
                st.info(f"📝 고객 메모: {sel_order['memo'] or '없음'} | 합계 금액: **{sel_order['total_amount']:,}원**")

            with d_right:
                st.markdown("#### ✏️ 주문 상태 변경 / 삭제")
                status_choices = ["접수", "제조중", "완료", "취소"]
                new_status = st.selectbox(
                    "변경할 상태",
                    status_choices,
                    index=status_choices.index(sel_order["status"]),
                    key=f"ord_st_{sel_oid}",
                )
                new_memo = st.text_input("메모 수정", value=sel_order["memo"], key=f"ord_memo_{sel_oid}")
                restore_chk = st.checkbox("취소 상태로 변경 시 차감된 메뉴 재고 복구", value=True, key=f"ord_restore_{sel_oid}")

                if st.button("💾 주문 상태 저장", type="primary", use_container_width=True):
                    try:
                        update_order_status(client, int(sel_oid), new_status, new_memo, restore_stock_on_cancel=restore_chk)
                        st.success("✅ 주문 상태가 업데이트되었습니다.")
                        st.rerun()
                    except (ValidationError, DatabaseError) as exc:
                        st.error(f"❌ 변경 실패: {exc}")

                st.write("")
                if st.session_state.get("confirm_delete_order_id") != int(sel_oid):
                    if st.button("🗑️ 주문 삭제 요청", use_container_width=True):
                        st.session_state["confirm_delete_order_id"] = int(sel_oid)
                        st.rerun()
                else:
                    st.warning(f"⚠️ 주문 '{sel_order['order_number']}' 및 연결된 주문상세 내역을 삭제하시겠습니까?")
                    oc1, oc2 = st.columns(2)
                    with oc1:
                        if st.button("취소", key="cancel_del_ord", use_container_width=True):
                            st.session_state["confirm_delete_order_id"] = None
                            st.rerun()
                    with oc2:
                        if st.button("삭제하기", type="primary", key="do_del_ord", use_container_width=True):
                            try:
                                delete_order(client, int(sel_oid))
                                st.session_state["confirm_delete_order_id"] = None
                                st.success("✅ 주문이 삭제되었습니다.")
                                st.rerun()
                            except (ValidationError, DatabaseError) as exc:
                                st.error(f"❌ 삭제 실패: {exc}")
        else:
            st.info("조건에 일치하는 주문 내역이 없습니다.")

    with tab_new:
        sellable_menus = search_menus(client, availability="판매가능")
        if not sellable_menus:
            st.warning("현재 판매 가능한 메뉴가 없습니다. 메뉴 관리에서 재고 및 판매 상태를 확인하세요.")
            return

        c_left, c_right = st.columns([1.1, 1.1])
        with c_left:
            st.markdown("#### 1️⃣ 장바구니에 메뉴 담기")
            menu_opts = {
                m["menu_id"]: f"{m['menu_name']} ({m['price']:,}원 | 재고 {m['daily_stock']}개)"
                for m in sellable_menus
            }
            pick_mid = st.selectbox("메뉴 선택", list(menu_opts.keys()), format_func=lambda x: menu_opts[x], key="cart_pick_mid")
            pick_menu = next(m for m in sellable_menus if m["menu_id"] == pick_mid)
            max_qty = max(1, int(pick_menu["daily_stock"]))
            pick_qty = st.number_input("수량", min_value=1, max_value=max_qty, value=1, step=1, key="cart_pick_qty")

            b1, b2 = st.columns(2)
            with b1:
                if st.button("➕ 장바구니 추가", type="primary", use_container_width=True):
                    cart = list(st.session_state["order_cart"])
                    found = False
                    for item in cart:
                        if item["menu_id"] == pick_mid:
                            item["quantity"] += int(pick_qty)
                            found = True
                            break
                    if not found:
                        cart.append(
                            {
                                "menu_id": int(pick_mid),
                                "menu_name": pick_menu["menu_name"],
                                "unit_price": int(pick_menu["price"]),
                                "quantity": int(pick_qty),
                            }
                        )
                    st.session_state["order_cart"] = cart
                    st.rerun()
            with b2:
                if st.button("🧹 장바구니 비우기", use_container_width=True):
                    st.session_state["order_cart"] = []
                    st.rerun()

        with c_right:
            st.markdown("#### 2️⃣ 주문자 정보 & 접수")
            cart = st.session_state["order_cart"]
            if cart:
                df_cart = pd.DataFrame(
                    [
                        {
                            "메뉴명": c["menu_name"],
                            "단가": f"{c['unit_price']:,}원",
                            "수량": c["quantity"],
                            "소계": f"{c['unit_price'] * c['quantity']:,}원",
                        }
                        for c in cart
                    ]
                )
                st.dataframe(df_cart, use_container_width=True, hide_index=True)
                total_amt = sum(c["unit_price"] * c["quantity"] for c in cart)
                st.markdown(f"**총 결제 예정 금액: `{total_amt:,}원`**")
            else:
                st.info("좌측에서 주문할 메뉴를 장바구니에 추가해 주세요.")

            with st.form("create_order_form"):
                cust_name = st.text_input("고객명 *", placeholder="예: 김당근")
                order_type = st.radio("주문 유형 *", ["매장", "포장"], horizontal=True)
                memo = st.text_input("요청 메모", placeholder="예: 얼음 적게, 포크 1개")
                if st.form_submit_button("🧾 주문 접수하기", type="primary", use_container_width=True):
                    try:
                        item_tuples = [(c["menu_id"], c["quantity"]) for c in cart]
                        oid, onum = create_order(client, cust_name, order_type, item_tuples, memo)
                        st.session_state["order_cart"] = []
                        st.success(f"✅ 주문이 접수되었습니다! 주문번호: **{onum}** (ID: {oid})")
                    except (ValidationError, DatabaseError) as exc:
                        st.error(f"❌ 주문 접수 실패: {exc}")


# ============================================================================
# 8. 시스템 소개 & 데이터베이스 설계 구조
# ============================================================================
def page_about(client: DBClient) -> None:
    st.subheader("ℹ️ 시스템 소개 및 데이터베이스 설계")
    st.markdown(
        """
        **당근 카페(Carrot Cafe) 주문·재고 관리 시스템**은 Antigravity 2.0 AI 개발 환경과
        **Turso(SQLite 호환 클라우드 DB)**, **Streamlit**을 활용하여 설계·구현·배포된 웹 기반 데이터베이스 응용시스템입니다.
        """
    )

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            """
            ### 📐 테이블 및 1:N 관계 설계 (총 5개 테이블)
            1. **`Category` (카테고리)** — `PK: category_id`
               - `Category (1) : MenuItem (N)`
            2. **`Ingredient` (원재료/재고)** — `PK: ingredient_id`
               - `Ingredient (1) : MenuItem (N)`
            3. **`MenuItem` (카페 메뉴)** — `PK: menu_id`, `FK: category_id, main_ingredient_id`
               - `MenuItem (1) : OrderItem (N)`
            4. **`Orders` (고객 주문)** — `PK: order_id`
               - `Orders (1) : OrderItem (N)`
            5. **`OrderItem` (주문 상세)** — `PK: order_item_id`, `FK: order_id, menu_id`
            """
        )
    with c2:
        st.markdown(
            """
            ### 🧩 정규화(3NF) 및 무결성 검토
            - **1NF**: 모든 속성이 원자값(Atomic Value)을 가지며 기본키(PK)를 통해 행을 유일하게 식별합니다.
            - **2NF**: 단일 컬럼 대리키(PK)를 채택하여 부분 함수 종속이 존재하지 않습니다.
            - **3NF**: 주문 총액(`total_amount`)을 `Orders` 테이블에 중복 저장하지 않고 `OrderItem`에서 동적 집계하여 이행적 종속과 갱신 이상을 방지합니다. 단, `OrderItem.unit_price`는 메뉴 가격 인상 후에도 과거 매출 이력을 보존하기 위한 스냅샷 속성입니다.
            - **무결성**: `PRAGMA foreign_keys = ON` 및 `ON DELETE RESTRICT`로 주문·메뉴·원재료 간 참조 무결성을 엄격히 보호합니다.
            """
        )

    st.markdown("### 🗺️ ERD 관계 구조")
    st.code(
        """
[Category] 1 ───────< N [MenuItem] N >─────── 1 [Ingredient]
                            │
                            │ 1
                            │
                            ▼ N
[Orders]   1 ───────< N [OrderItem]
        """.strip(),
        language="text",
    )

    st.info(
        f"현재 데이터베이스 연결 모드: **{'Turso Cloud HTTP v2 Pipeline' if client.is_turso else '로컬 SQLite (carrot_cafe.db)'}**"
    )


def main() -> None:
    init_session_state()
    client = get_client_and_init()

    render_header(client)
    render_sidebar(client)

    page = st.session_state["current_page"]
    if page == "홈":
        page_home(client)
    elif page == "메뉴 조회":
        page_menu_search(client)
    elif page == "메뉴 등록":
        page_menu_create(client)
    elif page == "메뉴 수정":
        page_menu_update(client)
    elif page == "메뉴 삭제":
        page_menu_delete(client)
    elif page == "원재료 재고":
        page_ingredients(client)
    elif page == "주문 관리":
        page_orders(client)
    elif page == "소개":
        page_about(client)


if __name__ == "__main__":
    main()
