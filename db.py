"""
당근 카페 (Carrot Cafe) 데이터베이스 접근 및 비즈니스 로직 계층.

- TURSO_DATABASE_URL / TURSO_AUTH_TOKEN이 설정된 경우 Turso HTTP v2 Pipeline API로 연결합니다.
- 설정되지 않은 경우 로컬 SQLite 파일(carrot_cafe.db)로 자동 폴백하여 즉시 테스트할 수 있습니다.
- 모든 연결에서 PRAGMA foreign_keys = ON 을 강제하여 FK 무결성을 보장합니다.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import requests

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"
DEFAULT_LOCAL_DB_PATH = BASE_DIR / "carrot_cafe.db"
KST = timezone(timedelta(hours=9))


class DatabaseError(Exception):
    """데이터베이스 제약조건 위반 또는 연결 오류."""


class ValidationError(ValueError):
    """사용자 입력값 유효성 검증 실패 오류."""


@dataclass(frozen=True)
class DBConfig:
    mode: str  # "turso" | "sqlite"
    turso_url: str | None = None
    turso_token: str | None = None
    sqlite_path: Path = DEFAULT_LOCAL_DB_PATH


def _now_kst_str() -> str:
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")


def _today_kst_compact() -> str:
    return datetime.now(KST).strftime("%Y%m%d")


def _read_secret_or_env(key: str) -> str | None:
    """환경변수 또는 Streamlit secrets에서 설정값을 안전하게 읽습니다."""
    env_val = os.getenv(key)
    if env_val and env_val.strip():
        return env_val.strip()

    try:
        import streamlit as st

        if key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val and not val.startswith("your-"):
                return val
    except Exception:
        pass
    return None


def normalize_turso_url(raw_url: str) -> str:
    """libsql:// 또는 https:// 형식의 Turso URL을 /v2/pipeline HTTP 엔드포인트로 정규화합니다."""
    url = raw_url.strip().rstrip("/")
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://") :]
    if not url.startswith("http://") and not url.startswith("https://"):
        url = "https://" + url
    if url.endswith("/v2/pipeline"):
        return url
    return f"{url}/v2/pipeline"


def get_db_config(sqlite_path: Path | None = None) -> DBConfig:
    """현재 활성 DB 설정을 반환합니다."""
    if sqlite_path is not None:
        return DBConfig(mode="sqlite", sqlite_path=sqlite_path)

    turso_url = _read_secret_or_env("TURSO_DATABASE_URL")
    turso_token = _read_secret_or_env("TURSO_AUTH_TOKEN")
    if turso_url and turso_token:
        return DBConfig(
            mode="turso",
            turso_url=normalize_turso_url(turso_url),
            turso_token=turso_token,
        )
    return DBConfig(mode="sqlite", sqlite_path=DEFAULT_LOCAL_DB_PATH)


def _encode_turso_arg(value: Any) -> dict[str, Any]:
    """Python 값을 Turso HTTP v2 pipeline 파라미터 포맷으로 직렬화합니다."""
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        # Turso JSON 프로토콜은 64비트 정밀도 유지를 위해 integer value를 문자열로 요구함
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


def _decode_turso_cell(cell: dict[str, Any]) -> Any:
    """Turso 응답 셀 값을 Python 네이티브 타입으로 변환합니다."""
    cell_type = cell.get("type")
    if cell_type == "null" or "value" not in cell:
        return None
    val = cell["value"]
    if cell_type == "integer":
        return int(val)
    if cell_type == "float":
        return float(val)
    return val


def _split_sql_statements(sql_text: str) -> list[str]:
    """주석을 제거하고 세미콜론(;) 기준으로 SQL 문장을 분리합니다."""
    cleaned_lines = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        cleaned_lines.append(line)
    joined = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in joined.split(";") if stmt.strip()]


class DBClient:
    """Turso HTTP API 및 로컬 SQLite를 동일 인터페이스로 추상화한 DB 클라이언트."""

    def __init__(self, config: DBConfig | None = None) -> None:
        self.config = config or get_db_config()

    @property
    def is_turso(self) -> bool:
        return self.config.mode == "turso"

    def _execute_turso_pipeline(
        self,
        statements: Sequence[tuple[str, Sequence[Any]]],
        use_transaction: bool = False,
    ) -> list[dict[str, Any]]:
        if not self.config.turso_url or not self.config.turso_token:
            raise DatabaseError("Turso 접속 정보가 올바르게 설정되지 않았습니다.")

        requests_payload: list[dict[str, Any]] = [
            {"type": "execute", "stmt": {"sql": "PRAGMA foreign_keys = ON;"}}
        ]
        if use_transaction:
            requests_payload.append({"type": "execute", "stmt": {"sql": "BEGIN;"}})

        stmt_indices: list[int] = []
        for sql, params in statements:
            stmt_obj: dict[str, Any] = {"sql": sql}
            if params:
                stmt_obj["args"] = [_encode_turso_arg(p) for p in params]
            stmt_indices.append(len(requests_payload))
            requests_payload.append({"type": "execute", "stmt": stmt_obj})

        if use_transaction:
            requests_payload.append({"type": "execute", "stmt": {"sql": "COMMIT;"}})
        requests_payload.append({"type": "close"})

        headers = {
            "Authorization": f"Bearer {self.config.turso_token}",
            "Content-Type": "application/json",
        }
        try:
            resp = requests.post(
                self.config.turso_url,
                json={"requests": requests_payload},
                headers=headers,
                timeout=15,
            )
        except requests.RequestException as exc:
            raise DatabaseError(f"Turso 서버 연결 실패: {exc}") from exc

        if resp.status_code != 200:
            raise DatabaseError(f"Turso HTTP 오류 ({resp.status_code}): {resp.text[:300]}")

        data = resp.json()
        results = data.get("results", [])

        for res in results:
            if res.get("type") == "error":
                err_msg = res.get("error", {}).get("message", "알 수 없는 SQL 오류")
                raise DatabaseError(f"DB 실행 오류: {err_msg}")

        parsed_outputs: list[dict[str, Any]] = []
        for idx in stmt_indices:
            exec_res = results[idx].get("response", {}).get("result", {})
            cols = [c["name"] for c in exec_res.get("cols", [])]
            raw_rows = exec_res.get("rows", [])
            rows = [
                {cols[i]: _decode_turso_cell(row[i]) for i in range(len(cols))}
                for row in raw_rows
            ]
            last_id = exec_res.get("last_insert_rowid")
            parsed_outputs.append(
                {
                    "rows": rows,
                    "affected_row_count": exec_res.get("affected_row_count", 0),
                    "last_insert_rowid": int(last_id) if last_id is not None else None,
                }
            )
        return parsed_outputs

    def _execute_sqlite_batch(
        self,
        statements: Sequence[tuple[str, Sequence[Any]]],
    ) -> list[dict[str, Any]]:
        self.config.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.config.sqlite_path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            outputs: list[dict[str, Any]] = []
            for sql, params in statements:
                cur = conn.execute(sql, tuple(params))
                if cur.description is not None:
                    rows = [dict(row) for row in cur.fetchall()]
                else:
                    rows = []
                outputs.append(
                    {
                        "rows": rows,
                        "affected_row_count": cur.rowcount if cur.rowcount >= 0 else 0,
                        "last_insert_rowid": cur.lastrowid,
                    }
                )
            conn.commit()
            return outputs
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise DatabaseError(f"데이터 무결성 제약조건 위반: {exc}") from exc
        except sqlite3.Error as exc:
            conn.rollback()
            raise DatabaseError(f"SQLite 실행 오류: {exc}") from exc
        finally:
            conn.close()

    def execute_batch(
        self,
        statements: Sequence[tuple[str, Sequence[Any]]],
        use_transaction: bool = True,
    ) -> list[dict[str, Any]]:
        if not statements:
            return []
        if self.is_turso:
            return self._execute_turso_pipeline(statements, use_transaction=use_transaction)
        return self._execute_sqlite_batch(statements)

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        res = self.execute_batch([(sql, params)], use_transaction=False)
        return res[0]["rows"]

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any]:
        res = self.execute_batch([(sql, params)], use_transaction=False)
        return res[0]


def init_database(client: DBClient, force_seed: bool = False) -> None:
    """테이블이 없으면 schema.sql을 실행하여 스키마와 초기 샘플 데이터를 생성합니다."""
    existing = client.query(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('Category', 'Ingredient', 'MenuItem', 'Orders', 'OrderItem')"
    )
    if len(existing) == 5 and not force_seed:
        return

    sql_text = SCHEMA_PATH.read_text(encoding="utf-8")
    statements = [
        (stmt, ())
        for stmt in _split_sql_statements(sql_text)
        if not stmt.upper().startswith("PRAGMA")
    ]
    client.execute_batch(statements, use_transaction=False)


# ============================================================================
# 공통 검증 헬퍼
# ============================================================================
def _require_non_empty(value: str, field_label: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValidationError(f"'{field_label}' 항목은 필수 입력입니다.")
    return cleaned


def _require_positive_int(value: Any, field_label: str) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"'{field_label}' 항목은 정수여야 합니다.") from exc
    if num <= 0:
        raise ValidationError(f"'{field_label}' 항목은 0보다 커야 합니다.")
    return num


def _require_non_negative_number(value: Any, field_label: str, as_int: bool = False) -> int | float:
    try:
        num = int(value) if as_int else float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"'{field_label}' 항목은 올바른 숫자여야 합니다.") from exc
    if num < 0:
        raise ValidationError(f"'{field_label}' 항목은 0 이상이어야 합니다.")
    return num


# ============================================================================
# 카테고리 (Category) 조회
# ============================================================================
def list_categories(client: DBClient) -> list[dict[str, Any]]:
    return client.query(
        """
        SELECT c.category_id, c.category_name, c.description,
               COUNT(m.menu_id) AS menu_count
        FROM Category c
        LEFT JOIN MenuItem m ON c.category_id = m.category_id
        GROUP BY c.category_id, c.category_name, c.description
        ORDER BY c.category_id ASC
        """
    )


# ============================================================================
# 메뉴 (MenuItem) CRUD
# ============================================================================
def search_menus(
    client: DBClient,
    keyword: str = "",
    search_field: str = "전체",
    category_id: int | None = None,
    availability: str = "전체",
    signature_only: bool = False,
) -> list[dict[str, Any]]:
    """조건에 따라 메뉴 목록을 검색합니다."""
    sql = """
        SELECT
            m.menu_id,
            m.menu_name,
            m.category_id,
            c.category_name,
            m.main_ingredient_id,
            i.ingredient_name AS main_ingredient_name,
            m.price,
            m.daily_stock,
            m.is_signature,
            m.is_available,
            m.description,
            m.created_at
        FROM MenuItem m
        JOIN Category c ON m.category_id = c.category_id
        JOIN Ingredient i ON m.main_ingredient_id = i.ingredient_id
        WHERE 1=1
    """
    params: list[Any] = []

    kw = (keyword or "").strip()
    if kw:
        like_kw = f"%{kw}%"
        if search_field == "메뉴명":
            sql += " AND m.menu_name LIKE ?"
            params.append(like_kw)
        elif search_field == "주재료":
            sql += " AND i.ingredient_name LIKE ?"
            params.append(like_kw)
        elif search_field == "설명":
            sql += " AND m.description LIKE ?"
            params.append(like_kw)
        else:
            sql += " AND (m.menu_name LIKE ? OR i.ingredient_name LIKE ? OR m.description LIKE ? OR c.category_name LIKE ?)"
            params.extend([like_kw, like_kw, like_kw, like_kw])

    if category_id is not None:
        sql += " AND m.category_id = ?"
        params.append(int(category_id))

    if availability == "판매가능":
        sql += " AND m.is_available = 1 AND m.daily_stock > 0"
    elif availability == "품절/중지":
        sql += " AND (m.is_available = 0 OR m.daily_stock = 0)"

    if signature_only:
        sql += " AND m.is_signature = 1"

    sql += " ORDER BY m.menu_id ASC"
    return client.query(sql, params)


def get_menu_by_id(client: DBClient, menu_id: int) -> dict[str, Any] | None:
    return client.query_one(
        """
        SELECT
            m.menu_id,
            m.menu_name,
            m.category_id,
            c.category_name,
            m.main_ingredient_id,
            i.ingredient_name AS main_ingredient_name,
            i.unit AS ingredient_unit,
            i.stock_qty AS ingredient_stock,
            m.price,
            m.daily_stock,
            m.is_signature,
            m.is_available,
            m.description,
            m.created_at
        FROM MenuItem m
        JOIN Category c ON m.category_id = c.category_id
        JOIN Ingredient i ON m.main_ingredient_id = i.ingredient_id
        WHERE m.menu_id = ?
        """,
        (int(menu_id),),
    )


def get_related_menus(client: DBClient, category_id: int, exclude_menu_id: int, limit: int = 4) -> list[dict[str, Any]]:
    return client.query(
        """
        SELECT menu_id, menu_name, price, daily_stock, is_available
        FROM MenuItem
        WHERE category_id = ? AND menu_id != ?
        ORDER BY is_signature DESC, menu_id ASC
        LIMIT ?
        """,
        (int(category_id), int(exclude_menu_id), int(limit)),
    )


def create_menu(
    client: DBClient,
    menu_name: str,
    category_id: int,
    main_ingredient_id: int,
    price: int,
    daily_stock: int,
    is_signature: bool = False,
    is_available: bool = True,
    description: str = "",
) -> int:
    name = _require_non_empty(menu_name, "메뉴명")
    valid_price = _require_positive_int(price, "판매가격(원)")
    valid_stock = int(_require_non_negative_number(daily_stock, "일일 재고수량", as_int=True))
    desc = (description or "").strip()

    dup = client.query_one("SELECT menu_id FROM MenuItem WHERE menu_name = ?", (name,))
    if dup:
        raise ValidationError(f"이미 동일한 메뉴명('{name}')이 등록되어 있습니다.")

    # 재고가 0이면 자동으로 품절 상태 안내 없이도 저장은 허용하되 일관성 유지
    avail_flag = 1 if is_available else 0
    sig_flag = 1 if is_signature else 0

    res = client.execute(
        """
        INSERT INTO MenuItem (
            category_id, main_ingredient_id, menu_name, price,
            daily_stock, is_signature, is_available, description, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(category_id),
            int(main_ingredient_id),
            name,
            valid_price,
            valid_stock,
            sig_flag,
            avail_flag,
            desc,
            _now_kst_str(),
        ),
    )
    return int(res["last_insert_rowid"] or 0)


def update_menu(
    client: DBClient,
    menu_id: int,
    menu_name: str,
    category_id: int,
    main_ingredient_id: int,
    price: int,
    daily_stock: int,
    is_signature: bool,
    is_available: bool,
    description: str,
) -> None:
    name = _require_non_empty(menu_name, "메뉴명")
    valid_price = _require_positive_int(price, "판매가격(원)")
    valid_stock = int(_require_non_negative_number(daily_stock, "일일 재고수량", as_int=True))
    desc = (description or "").strip()

    dup = client.query_one(
        "SELECT menu_id FROM MenuItem WHERE menu_name = ? AND menu_id != ?",
        (name, int(menu_id)),
    )
    if dup:
        raise ValidationError(f"이미 다른 메뉴에서 '{name}' 이름을 사용 중입니다.")

    client.execute(
        """
        UPDATE MenuItem
        SET category_id = ?,
            main_ingredient_id = ?,
            menu_name = ?,
            price = ?,
            daily_stock = ?,
            is_signature = ?,
            is_available = ?,
            description = ?
        WHERE menu_id = ?
        """,
        (
            int(category_id),
            int(main_ingredient_id),
            name,
            valid_price,
            valid_stock,
            1 if is_signature else 0,
            1 if is_available else 0,
            desc,
            int(menu_id),
        ),
    )


def check_menu_delete_references(client: DBClient, menu_id: int) -> int:
    """해당 메뉴를 참조하고 있는 주문상세(OrderItem) 건수를 반환합니다."""
    row = client.query_one(
        "SELECT COUNT(*) AS cnt FROM OrderItem WHERE menu_id = ?",
        (int(menu_id),),
    )
    return int(row["cnt"]) if row else 0


def delete_menu(client: DBClient, menu_id: int) -> None:
    ref_count = check_menu_delete_references(client, menu_id)
    if ref_count > 0:
        raise DatabaseError(
            f"이 메뉴는 기존 주문 내역 {ref_count}건에서 참조 중이므로 삭제할 수 없습니다. "
            "(참조 무결성 보호: 대신 '메뉴 수정'에서 판매중지 처리해 주세요.)"
        )
    client.execute("DELETE FROM MenuItem WHERE menu_id = ?", (int(menu_id),))


# ============================================================================
# 원재료/재고 (Ingredient) CRUD
# ============================================================================
def search_ingredients(
    client: DBClient,
    keyword: str = "",
    storage_type: str = "전체",
    low_stock_only: bool = False,
) -> list[dict[str, Any]]:
    sql = """
        SELECT
            i.ingredient_id,
            i.ingredient_name,
            i.storage_type,
            i.unit,
            i.stock_qty,
            i.min_stock_qty,
            i.supplier,
            i.updated_at,
            COUNT(m.menu_id) AS linked_menu_count
        FROM Ingredient i
        LEFT JOIN MenuItem m ON i.ingredient_id = m.main_ingredient_id
        WHERE 1=1
    """
    params: list[Any] = []

    kw = (keyword or "").strip()
    if kw:
        like_kw = f"%{kw}%"
        sql += " AND (i.ingredient_name LIKE ? OR i.supplier LIKE ?)"
        params.extend([like_kw, like_kw])

    if storage_type != "전체":
        sql += " AND i.storage_type = ?"
        params.append(storage_type)

    if low_stock_only:
        sql += " AND i.stock_qty < i.min_stock_qty"

    sql += """
        GROUP BY i.ingredient_id, i.ingredient_name, i.storage_type, i.unit,
                 i.stock_qty, i.min_stock_qty, i.supplier, i.updated_at
        ORDER BY (CASE WHEN i.stock_qty < i.min_stock_qty THEN 0 ELSE 1 END), i.ingredient_id ASC
    """
    return client.query(sql, params)


def create_ingredient(
    client: DBClient,
    ingredient_name: str,
    storage_type: str,
    unit: str,
    stock_qty: float,
    min_stock_qty: float,
    supplier: str = "",
) -> int:
    name = _require_non_empty(ingredient_name, "원재료명")
    valid_unit = _require_non_empty(unit, "단위")
    if storage_type not in ("냉장", "냉동", "실온"):
        raise ValidationError("보관방법은 '냉장', '냉동', '실온' 중 하나여야 합니다.")
    qty = float(_require_non_negative_number(stock_qty, "현재 재고량"))
    min_qty = float(_require_non_negative_number(min_stock_qty, "안전 재고량"))

    dup = client.query_one("SELECT ingredient_id FROM Ingredient WHERE ingredient_name = ?", (name,))
    if dup:
        raise ValidationError(f"이미 동일한 원재료명('{name}')이 등록되어 있습니다.")

    res = client.execute(
        """
        INSERT INTO Ingredient (
            ingredient_name, storage_type, unit, stock_qty, min_stock_qty, supplier, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (name, storage_type, valid_unit, round(qty, 2), round(min_qty, 2), (supplier or "").strip(), _now_kst_str()),
    )
    return int(res["last_insert_rowid"] or 0)


def update_ingredient(
    client: DBClient,
    ingredient_id: int,
    ingredient_name: str,
    storage_type: str,
    unit: str,
    stock_qty: float,
    min_stock_qty: float,
    supplier: str,
) -> None:
    name = _require_non_empty(ingredient_name, "원재료명")
    valid_unit = _require_non_empty(unit, "단위")
    if storage_type not in ("냉장", "냉동", "실온"):
        raise ValidationError("보관방법은 '냉장', '냉동', '실온' 중 하나여야 합니다.")
    qty = float(_require_non_negative_number(stock_qty, "현재 재고량"))
    min_qty = float(_require_non_negative_number(min_stock_qty, "안전 재고량"))

    dup = client.query_one(
        "SELECT ingredient_id FROM Ingredient WHERE ingredient_name = ? AND ingredient_id != ?",
        (name, int(ingredient_id)),
    )
    if dup:
        raise ValidationError(f"이미 다른 원재료에서 '{name}' 이름을 사용 중입니다.")

    client.execute(
        """
        UPDATE Ingredient
        SET ingredient_name = ?,
            storage_type = ?,
            unit = ?,
            stock_qty = ?,
            min_stock_qty = ?,
            supplier = ?,
            updated_at = ?
        WHERE ingredient_id = ?
        """,
        (name, storage_type, valid_unit, round(qty, 2), round(min_qty, 2), (supplier or "").strip(), _now_kst_str(), int(ingredient_id)),
    )


def check_ingredient_delete_references(client: DBClient, ingredient_id: int) -> int:
    row = client.query_one(
        "SELECT COUNT(*) AS cnt FROM MenuItem WHERE main_ingredient_id = ?",
        (int(ingredient_id),),
    )
    return int(row["cnt"]) if row else 0


def delete_ingredient(client: DBClient, ingredient_id: int) -> None:
    ref_count = check_ingredient_delete_references(client, ingredient_id)
    if ref_count > 0:
        raise DatabaseError(
            f"이 원재료는 현재 {ref_count}개 메뉴의 주재료로 등록되어 있어 삭제할 수 없습니다. "
            "(참조 무결성 보호: 연결된 메뉴의 주재료를 먼저 변경해 주세요.)"
        )
    client.execute("DELETE FROM Ingredient WHERE ingredient_id = ?", (int(ingredient_id),))


# ============================================================================
# 주문 및 주문상세 (Orders + OrderItem) 1:N CRUD
# ============================================================================
def search_orders(
    client: DBClient,
    keyword: str = "",
    status: str = "전체",
    order_type: str = "전체",
) -> list[dict[str, Any]]:
    sql = """
        SELECT
            o.order_id,
            o.order_number,
            o.customer_name,
            o.order_type,
            o.status,
            o.memo,
            o.ordered_at,
            COALESCE(SUM(oi.quantity), 0) AS total_qty,
            COALESCE(SUM(oi.quantity * oi.unit_price), 0) AS total_amount,
            COALESCE(GROUP_CONCAT(m.menu_name || ' x' || oi.quantity, ', '), '') AS items_summary
        FROM Orders o
        LEFT JOIN OrderItem oi ON o.order_id = oi.order_id
        LEFT JOIN MenuItem m ON oi.menu_id = m.menu_id
        WHERE 1=1
    """
    params: list[Any] = []

    kw = (keyword or "").strip()
    if kw:
        like_kw = f"%{kw}%"
        sql += " AND (o.order_number LIKE ? OR o.customer_name LIKE ? OR o.memo LIKE ?)"
        params.extend([like_kw, like_kw, like_kw])

    if status != "전체":
        sql += " AND o.status = ?"
        params.append(status)

    if order_type != "전체":
        sql += " AND o.order_type = ?"
        params.append(order_type)

    sql += """
        GROUP BY o.order_id, o.order_number, o.customer_name, o.order_type, o.status, o.memo, o.ordered_at
        ORDER BY o.order_id DESC
    """
    return client.query(sql, params)


def get_order_items(client: DBClient, order_id: int) -> list[dict[str, Any]]:
    return client.query(
        """
        SELECT
            oi.order_item_id,
            oi.order_id,
            oi.menu_id,
            m.menu_name,
            c.category_name,
            oi.quantity,
            oi.unit_price,
            (oi.quantity * oi.unit_price) AS subtotal
        FROM OrderItem oi
        JOIN MenuItem m ON oi.menu_id = m.menu_id
        JOIN Category c ON m.category_id = c.category_id
        WHERE oi.order_id = ?
        ORDER BY oi.order_item_id ASC
        """,
        (int(order_id),),
    )


def _generate_next_order_number(client: DBClient) -> str:
    today = _today_kst_compact()
    prefix = f"CC-{today}-"
    row = client.query_one(
        "SELECT COUNT(*) AS cnt FROM Orders WHERE order_number LIKE ?",
        (f"{prefix}%",),
    )
    seq = (int(row["cnt"]) if row else 0) + 1
    candidate = f"{prefix}{seq:03d}"
    # 동시성/삭제 후 중복 방지
    while client.query_one("SELECT order_id FROM Orders WHERE order_number = ?", (candidate,)):
        seq += 1
        candidate = f"{prefix}{seq:03d}"
    return candidate


def create_order(
    client: DBClient,
    customer_name: str,
    order_type: str,
    items: Sequence[tuple[int, int]],  # [(menu_id, quantity), ...]
    memo: str = "",
) -> tuple[int, str]:
    """새 주문을 등록하고 OrderItem 생성 및 MenuItem 일일 재고를 차감합니다."""
    cust = _require_non_empty(customer_name, "고객명")
    if order_type not in ("매장", "포장"):
        raise ValidationError("주문 유형은 '매장' 또는 '포장'이어야 합니다.")
    if not items:
        raise ValidationError("최소 1개 이상의 메뉴를 선택해야 합니다.")

    # 동일 메뉴 합산
    merged_items: dict[int, int] = {}
    for menu_id, qty in items:
        valid_qty = _require_positive_int(qty, "주문 수량")
        merged_items[int(menu_id)] = merged_items.get(int(menu_id), 0) + valid_qty

    menu_snapshots: list[tuple[int, int, int]] = []
    for mid, qty in merged_items.items():
        menu = client.query_one(
            "SELECT menu_id, menu_name, price, daily_stock, is_available FROM MenuItem WHERE menu_id = ?",
            (mid,),
        )
        if not menu:
            raise ValidationError(f"존재하지 않는 메뉴(ID={mid})입니다.")
        if int(menu["is_available"]) == 0:
            raise ValidationError(f"'{menu['menu_name']}' 메뉴는 현재 판매 중지 상태입니다.")
        if int(menu["daily_stock"]) < qty:
            raise ValidationError(
                f"'{menu['menu_name']}'의 재고({menu['daily_stock']}개)가 주문 수량({qty}개)보다 부족합니다."
            )
        menu_snapshots.append((mid, qty, int(menu["price"])))

    order_number = _generate_next_order_number(client)
    now_str = _now_kst_str()

    # 1) Orders 삽입
    order_res = client.execute(
        """
        INSERT INTO Orders (order_number, customer_name, order_type, status, memo, ordered_at)
        VALUES (?, ?, ?, '접수', ?, ?)
        """,
        (order_number, cust, order_type, (memo or "").strip(), now_str),
    )
    order_id = int(order_res["last_insert_rowid"] or 0)

    # 2) OrderItem 삽입 및 MenuItem 재고 차감 일괄 트랜잭션 처리
    batch_stmts: list[tuple[str, Sequence[Any]]] = []
    for mid, qty, unit_price in menu_snapshots:
        batch_stmts.append(
            (
                "INSERT INTO OrderItem (order_id, menu_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
                (order_id, mid, qty, unit_price),
            )
        )
        batch_stmts.append(
            (
                """
                UPDATE MenuItem
                SET daily_stock = daily_stock - ?,
                    is_available = CASE WHEN daily_stock - ? <= 0 THEN 0 ELSE is_available END
                WHERE menu_id = ?
                """,
                (qty, qty, mid),
            )
        )
    client.execute_batch(batch_stmts, use_transaction=True)
    return order_id, order_number


def update_order_status(
    client: DBClient,
    order_id: int,
    new_status: str,
    memo: str | None = None,
    restore_stock_on_cancel: bool = True,
) -> None:
    if new_status not in ("접수", "제조중", "완료", "취소"):
        raise ValidationError("주문 상태는 '접수', '제조중', '완료', '취소' 중 하나여야 합니다.")

    current = client.query_one("SELECT status, memo FROM Orders WHERE order_id = ?", (int(order_id),))
    if not current:
        raise ValidationError("해당 주문을 찾을 수 없습니다.")

    prev_status = current["status"]
    batch_stmts: list[tuple[str, Sequence[Any]]] = []

    if restore_stock_on_cancel and prev_status != "취소" and new_status == "취소":
        items = get_order_items(client, order_id)
        for item in items:
            batch_stmts.append(
                (
                    """
                    UPDATE MenuItem
                    SET daily_stock = daily_stock + ?,
                        is_available = 1
                    WHERE menu_id = ?
                    """,
                    (int(item["quantity"]), int(item["menu_id"])),
                )
            )

    updated_memo = current["memo"] if memo is None else memo.strip()
    batch_stmts.append(
        (
            "UPDATE Orders SET status = ?, memo = ? WHERE order_id = ?",
            (new_status, updated_memo, int(order_id)),
        )
    )
    client.execute_batch(batch_stmts, use_transaction=True)


def delete_order(client: DBClient, order_id: int) -> None:
    """주문을 삭제합니다. (OrderItem은 ON DELETE CASCADE로 함께 삭제됨)"""
    existing = client.query_one("SELECT order_id FROM Orders WHERE order_id = ?", (int(order_id),))
    if not existing:
        raise ValidationError("삭제할 주문을 찾을 수 없습니다.")
    client.execute("DELETE FROM Orders WHERE order_id = ?", (int(order_id),))


# ============================================================================
# 대시보드 통계 & 분석 쿼리
# ============================================================================
def get_dashboard_metrics(client: DBClient) -> dict[str, Any]:
    menu_stats = client.query_one(
        """
        SELECT
            COUNT(*) AS total_menus,
            SUM(CASE WHEN is_available = 1 AND daily_stock > 0 THEN 1 ELSE 0 END) AS available_menus,
            COALESCE(SUM(daily_stock), 0) AS total_menu_stock
        FROM MenuItem
        """
    ) or {}

    ing_stats = client.query_one(
        """
        SELECT
            COUNT(*) AS total_ingredients,
            SUM(CASE WHEN stock_qty < min_stock_qty THEN 1 ELSE 0 END) AS low_stock_count
        FROM Ingredient
        """
    ) or {}

    order_stats = client.query_one(
        """
        SELECT
            COUNT(DISTINCT o.order_id) AS total_orders,
            SUM(CASE WHEN o.status IN ('접수', '제조중') THEN 1 ELSE 0 END) AS active_orders
        FROM Orders o
        """
    ) or {}

    revenue_stats = client.query_one(
        """
        SELECT COALESCE(SUM(oi.quantity * oi.unit_price), 0) AS total_revenue
        FROM OrderItem oi
        JOIN Orders o ON oi.order_id = o.order_id
        WHERE o.status != '취소'
        """
    ) or {}

    return {
        "total_menus": int(menu_stats.get("total_menus") or 0),
        "available_menus": int(menu_stats.get("available_menus") or 0),
        "total_menu_stock": int(menu_stats.get("total_menu_stock") or 0),
        "total_ingredients": int(ing_stats.get("total_ingredients") or 0),
        "low_stock_count": int(ing_stats.get("low_stock_count") or 0),
        "total_orders": int(order_stats.get("total_orders") or 0),
        "active_orders": int(order_stats.get("active_orders") or 0),
        "total_revenue": int(revenue_stats.get("total_revenue") or 0),
    }


def get_top_selling_menus(client: DBClient, limit: int = 5) -> list[dict[str, Any]]:
    return client.query(
        """
        SELECT
            m.menu_name,
            c.category_name,
            COALESCE(SUM(oi.quantity), 0) AS sold_qty,
            COALESCE(SUM(oi.quantity * oi.unit_price), 0) AS revenue
        FROM OrderItem oi
        JOIN Orders o ON oi.order_id = o.order_id
        JOIN MenuItem m ON oi.menu_id = m.menu_id
        JOIN Category c ON m.category_id = c.category_id
        WHERE o.status != '취소'
        GROUP BY m.menu_id, m.menu_name, c.category_name
        ORDER BY sold_qty DESC, revenue DESC
        LIMIT ?
        """,
        (int(limit),),
    )


def get_category_distribution(client: DBClient) -> list[dict[str, Any]]:
    return client.query(
        """
        SELECT
            c.category_name,
            COUNT(m.menu_id) AS menu_count,
            COALESCE(SUM(m.daily_stock), 0) AS stock_sum
        FROM Category c
        LEFT JOIN MenuItem m ON c.category_id = m.category_id
        GROUP BY c.category_id, c.category_name
        ORDER BY c.category_id ASC
        """
    )
