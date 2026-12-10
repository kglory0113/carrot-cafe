# 🥕 당근 카페 (Carrot Cafe) 주문 및 재고 관리 시스템

> **Antigravity 2.0 + Turso (SQLite 호환 클라우드 DB) + Streamlit** 기반 웹 데이터베이스 응용시스템

제주 구좌 햇당근 테마의 감성 카페 **'당근 카페(Carrot Cafe)'** 를 위한 메뉴·원재료 재고·고객 주문 통합 관리 웹 애플리케이션입니다.

---

## 1. 프로젝트 개요 및 기술 스택

| 구분 | 사용 기술 / 도구 | 설명 |
|---|---|---|
| **AI 개발 도구** | Antigravity 2.0 | DB 설계(ERD·정규화·DDL), CRUD 로직, Streamlit UI 및 테스트 코드 작성 |
| **클라우드 DB** | Turso (`libSQL` / SQLite 호환) | `/v2/pipeline` HTTP API 연동 (로컬 개발 시 `sqlite3` 자동 폴백) |
| **웹 프레임워크** | Streamlit (Python) | 대시보드, 검색·등록·수정·삭제(CRUD), 2단계 삭제 확인 UI 구현 |
| **버전 관리** | GitHub | 소스 코드, 스키마, 보고서 문서 관리 |
| **클라우드 배포** | Streamlit Community Cloud | GitHub 저장소 연동을 통한 공개 웹 서비스 배포 |

---

## 2. 데이터베이스 설계 (총 5개 테이블, 3NF 정규화)

### 2.1 ERD (Entity-Relationship Diagram)

```mermaid
erDiagram
    Category ||--o{ MenuItem : "1:N (분류)"
    Ingredient ||--o{ MenuItem : "1:N (주재료)"
    MenuItem ||--o{ OrderItem : "1:N (주문포함)"
    Orders ||--o{ OrderItem : "1:N (주문상세)"

    Category {
        INTEGER category_id PK
        TEXT category_name UK
        TEXT description
    }
    Ingredient {
        INTEGER ingredient_id PK
        TEXT ingredient_name UK
        TEXT storage_type
        TEXT unit
        REAL stock_qty
        REAL min_stock_qty
        TEXT supplier
        TEXT updated_at
    }
    MenuItem {
        INTEGER menu_id PK
        INTEGER category_id FK
        INTEGER main_ingredient_id FK
        TEXT menu_name UK
        INTEGER price
        INTEGER daily_stock
        INTEGER is_signature
        INTEGER is_available
        TEXT description
        TEXT created_at
    }
    Orders {
        INTEGER order_id PK
        TEXT order_number UK
        TEXT customer_name
        TEXT order_type
        TEXT status
        TEXT memo
        TEXT ordered_at
    }
    OrderItem {
        INTEGER order_item_id PK
        INTEGER order_id FK
        INTEGER menu_id FK
        INTEGER quantity
        INTEGER unit_price
    }
```

### 2.2 정규화 검토 (1NF → 2NF → 3NF)
- **제1정규형(1NF)**: 모든 컬럼이 원자값을 가지며, 각 테이블에 기본키(`INTEGER PRIMARY KEY AUTOINCREMENT`)가 정의되어 있습니다.
- **제2정규형(2NF)**: 모든 테이블이 단일 컬럼 대리키(PK)를 사용하므로 부분 함수 종속이 존재하지 않습니다.
- **제3정규형(3NF)**:
  - 주문 총액(`total_amount`) 같은 파생 속성을 `Orders` 테이블에 중복 저장하지 않고, `OrderItem`의 `SUM(quantity * unit_price)`로 동적 집계하여 이행적 종속과 갱신 이상을 방지했습니다.
  - `OrderItem.unit_price`는 메뉴 가격이 추후 변경되더라도 과거 주문 당시 매출 단가를 정확히 보존하기 위한 시점 스냅샷 속성입니다.

### 2.3 참조 무결성 및 샘플 데이터
- `PRAGMA foreign_keys = ON`을 모든 SQLite 및 Turso 파이프라인 실행 시 강제합니다.
- `Category → MenuItem`, `Ingredient → MenuItem`, `MenuItem → OrderItem` 관계에 `ON DELETE RESTRICT`를 적용하여 참조 중인 데이터를 실수로 삭제하지 못하도록 보호합니다.
- 초기 샘플 데이터: `Category` 5건, `Ingredient` 12건, `MenuItem` 14건, `Orders` 12건, `OrderItem` 18건.

---

## 3. 주요 구현 기능 (CRUD)

1. **🏠 홈 대시보드**: 총 메뉴, 판매 가능 메뉴, 진행 중 주문, 누적 유효 매출, 안전재고 미만 원재료 알림 및 인기 메뉴 차트.
2. **🔍 메뉴 조회 (Read / Search)**: 키워드·검색 기준(전체/메뉴명/주재료/설명)·카테고리·판매상태·시그니처 조건 검색, 페이지네이션, 우측 상세 정보 및 관련 메뉴 표시, 빠른 작업 버튼.
3. **➕ 메뉴 등록 (Create)**: 중복 메뉴명/음수 가격/공백 등 입력값 유효성 검증 후 등록.
4. **✏️ 메뉴 수정 (Update)**: 기존 메뉴 선택 후 가격·재고·주재료·판매상태 수정.
5. **🗑️ 메뉴 삭제 (Delete)**: 외래키(`OrderItem`) 참조 여부 사전 검사 + 미참조 메뉴 2단계 삭제 확인 UI(참조 중이면 `판매중지` 전환 대안 제공).
6. **📦 원재료 재고 관리**: 검색/필터, 빠른 재고 입출고(`+/-`), 추가·수정·삭제(참조 무결성 보호).
7. **🧾 주문 관리 (1:N)**: 장바구니 기반 주문 생성 시 트랜잭션으로 `Orders`·`OrderItem` 동시 저장 및 `MenuItem` 일일 재고 자동 차감, 주문 취소 시 재고 복구 옵션 제공.

---

## 4. 로컬 실행 및 테스트 방법

```bash
# 1) 프로젝트 폴더로 이동 후 의존성 설치
pip install -r requirements.txt

# 2) 단위·통합 테스트 실행
python -m pytest -v

# 3) Streamlit 웹 앱 실행 (별도 Turso 설정 없이도 로컬 SQLite로 즉시 실행됨)
streamlit run app.py
```

---

## 5. Turso 클라우드 DB 연동 및 Streamlit Cloud 배포 방법

### 5.1 Turso 데이터베이스 생성 및 토큰 발급
1. [Turso](https://turso.tech/) 로그인 후 새 데이터베이스 생성 (예: `carrot-cafe`, 리전 선택).
2. Turso 대시보드 또는 CLI에서 **Database URL** (`libsql://...` 또는 `https://...`)과 **Auth Token** 발급.
   - CLI 예시:
     ```bash
     turso db create carrot-cafe
     turso db show carrot-cafe --url
     turso db tokens create carrot-cafe
     ```
3. (선택) 로컬에서 Turso에 바로 연결해 테스트하려면 `.streamlit/secrets.toml.example`을 `.streamlit/secrets.toml`로 복사한 뒤 URL과 토큰을 입력합니다. 앱 실행 시 테이블이 없으면 `schema.sql`이 자동으로 초기화됩니다.

### 5.2 GitHub 업로드 및 Streamlit Community Cloud 배포
1. 이 폴더(`carrot_cafe`)의 파일들을 GitHub 새 Repository에 업로드합니다. (`.gitignore`가 `.streamlit/secrets.toml` 및 `*.db` 파일을 자동 제외합니다.)
2. [Streamlit Community Cloud](https://share.streamlit.io/)에서 **Create app** 클릭 → GitHub 저장소 및 `app.py` 선택.
3. **Advanced settings → Secrets** 입력란에 아래 내용을 등록 후 **Deploy**:
   ```toml
   TURSO_DATABASE_URL = "https://your-db-name-your-org.turso.io"
   TURSO_AUTH_TOKEN = "your-turso-auth-token-here"
   ```
4. 배포 완료 후 발급된 공개 URL(`https://....streamlit.app`)을 `scripts/generate_qr.py`로 QR코드 생성해 보고서에 첨부합니다.
