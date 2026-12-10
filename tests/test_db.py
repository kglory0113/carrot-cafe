"""당근 카페 데이터베이스 계층 단위 및 통합 테스트."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import (
    DatabaseError,
    DBClient,
    DBConfig,
    ValidationError,
    _decode_turso_cell,
    _encode_turso_arg,
    create_ingredient,
    create_menu,
    create_order,
    delete_ingredient,
    delete_menu,
    delete_order,
    get_dashboard_metrics,
    get_menu_by_id,
    get_order_items,
    init_database,
    list_categories,
    normalize_turso_url,
    search_ingredients,
    search_menus,
    search_orders,
    update_ingredient,
    update_menu,
    update_order_status,
)


@pytest.fixture()
def client(tmp_path: Path) -> DBClient:
    db_file = tmp_path / "test_carrot_cafe.db"
    c = DBClient(DBConfig(mode="sqlite", sqlite_path=db_file))
    init_database(c)
    return c


def test_seed_data_counts_meet_requirements(client: DBClient) -> None:
    categories = list_categories(client)
    ingredients = search_ingredients(client)
    menus = search_menus(client)
    orders = search_orders(client)

    assert len(categories) == 5
    assert len(ingredients) >= 10
    assert len(menus) >= 10
    assert len(orders) >= 10


def test_menu_crud_and_validation(client: DBClient) -> None:
    # Create
    new_id = create_menu(
        client,
        menu_name="당근 슈페너 스페셜",
        category_id=1,
        main_ingredient_id=2,
        price=6800,
        daily_stock=15,
        is_signature=True,
        is_available=True,
        description="테스트용 당근 메뉴",
    )
    assert new_id > 0

    # Read / Search
    found = search_menus(client, keyword="슈페너 스페셜", search_field="메뉴명")
    assert len(found) == 1
    assert found[0]["price"] == 6800

    # Validation checks
    with pytest.raises(ValidationError):
        create_menu(client, "   ", 1, 1, 5000, 10)
    with pytest.raises(ValidationError):
        create_menu(client, "당근 슈페너 스페셜", 1, 1, 5000, 10)  # duplicate
    with pytest.raises(ValidationError):
        create_menu(client, "음수가격메뉴", 1, 1, -100, 10)

    # Update
    update_menu(
        client,
        menu_id=new_id,
        menu_name="당근 슈페너 스페셜 v2",
        category_id=1,
        main_ingredient_id=2,
        price=7000,
        daily_stock=10,
        is_signature=True,
        is_available=True,
        description="수정됨",
    )
    updated = get_menu_by_id(client, new_id)
    assert updated is not None
    assert updated["menu_name"] == "당근 슈페너 스페셜 v2"
    assert updated["price"] == 7000

    # Delete (unreferenced menu succeeds)
    delete_menu(client, new_id)
    assert get_menu_by_id(client, new_id) is None


def test_menu_fk_integrity_prevents_delete_when_ordered(client: DBClient) -> None:
    # menu_id=1 ('당근 크림 라떼') is referenced in seed OrderItem
    with pytest.raises(DatabaseError):
        delete_menu(client, 1)


def test_ingredient_crud_and_fk_integrity(client: DBClient) -> None:
    # Referenced ingredient cannot be deleted
    with pytest.raises(DatabaseError):
        delete_ingredient(client, 1)

    ing_id = create_ingredient(client, "제주 유자청", "냉장", "kg", 5.0, 2.0, "서귀포농장")
    assert ing_id > 0

    update_ingredient(client, ing_id, "제주 유자청 프리미엄", "냉장", "kg", 8.5, 2.0, "서귀포농장")
    rows = search_ingredients(client, keyword="유자청 프리미엄")
    assert len(rows) == 1
    assert rows[0]["stock_qty"] == 8.5

    delete_ingredient(client, ing_id)
    assert search_ingredients(client, keyword="유자청 프리미엄") == []


def test_order_creation_stock_deduction_cancel_and_delete(client: DBClient) -> None:
    before_menu = get_menu_by_id(client, 5)  # 아메리카노 (daily_stock=50)
    assert before_menu is not None
    initial_stock = int(before_menu["daily_stock"])

    oid, onum = create_order(
        client,
        customer_name="테스트고객",
        order_type="포장",
        items=[(5, 3)],
        memo="테스트 주문",
    )
    assert oid > 0
    assert onum.startswith("CC-")

    after_order_menu = get_menu_by_id(client, 5)
    assert after_order_menu is not None
    assert int(after_order_menu["daily_stock"]) == initial_stock - 3

    items = get_order_items(client, oid)
    assert len(items) == 1
    assert items[0]["quantity"] == 3

    # Cancel restores stock
    update_order_status(client, oid, "취소", memo="취소 테스트", restore_stock_on_cancel=True)
    restored_menu = get_menu_by_id(client, 5)
    assert restored_menu is not None
    assert int(restored_menu["daily_stock"]) == initial_stock

    # Delete order cascades to OrderItem
    delete_order(client, oid)
    assert get_order_items(client, oid) == []


def test_dashboard_metrics(client: DBClient) -> None:
    m = get_dashboard_metrics(client)
    assert m["total_menus"] == 14
    assert m["total_ingredients"] == 12
    assert m["total_orders"] == 12
    assert m["total_revenue"] > 0
    assert m["low_stock_count"] >= 1


def test_turso_protocol_helpers() -> None:
    assert normalize_turso_url("libsql://carrot-cafe-user.turso.io") == "https://carrot-cafe-user.turso.io/v2/pipeline"
    assert normalize_turso_url("https://carrot-cafe-user.turso.io/v2/pipeline") == "https://carrot-cafe-user.turso.io/v2/pipeline"

    assert _encode_turso_arg(None) == {"type": "null"}
    assert _encode_turso_arg(True) == {"type": "integer", "value": "1"}
    assert _encode_turso_arg(42) == {"type": "integer", "value": "42"}
    assert _encode_turso_arg(3.5) == {"type": "float", "value": 3.5}
    assert _encode_turso_arg("당근") == {"type": "text", "value": "당근"}

    assert _decode_turso_cell({"type": "null"}) is None
    assert _decode_turso_cell({"type": "integer", "value": "123"}) == 123
    assert _decode_turso_cell({"type": "float", "value": 2.5}) == 2.5
    assert _decode_turso_cell({"type": "text", "value": "카페"}) == "카페"
