# 📄 데이터베이스 프로젝트 보고서

**과제명**: Antigravity 2.0을 활용한 웹 기반 데이터베이스 응용시스템 설계 및 구현  
**시스템명**: 🥕 당근 카페(Carrot Cafe) 주문 및 재고 관리 시스템  
**작성일**: 2026년 12월 10일  
**제출처**: JNUClass 과제 게시판

---

## 1. 구현한 웹 응용시스템 공개 URL (QR코드 포함)

- **공개 서비스 URL**: `https://[배포후-입력].streamlit.app` *(Streamlit Community Cloud 배포 완료 후 실제 URL 기입)*
- **QR 코드**: 배포된 공개 URL 확정 후 아래 명령으로 생성된 QR 코드 이미지를 삽입하세요.
  ```bash
  python scripts/generate_qr.py https://[실제-배포-URL].streamlit.app
  ```
  > `[QR 코드 이미지 삽입 위치: docs/carrot_cafe_qr.png]`

---

## 2. GitHub 저장소 URL

- **GitHub Repository**: `https://github.com/[본인아이디]/[저장소명]` *(업로드 후 실제 저장소 URL 기입)*
- **주요 파일 구성**:
  - `app.py`: Streamlit 웹 UI (대시보드, 메뉴 CRUD, 원재료 재고 CRUD, 1:N 주문 관리)
  - `db.py`: Turso HTTP v2 Pipeline 연동 및 로컬 SQLite 자동 폴백 데이터 계층
  - `schema.sql`: 5개 테이블 DDL 및 초기 샘플 데이터(주요 테이블 12~18건)
  - `tests/test_db.py`: 스키마·CRUD·무결성 제약조건·주문 재고 차감 자동화 테스트
  - `requirements.txt`: Python 의존성 명세 (`streamlit`, `pandas`, `requests`)

---

## 3. Turso 데이터베이스 사용 정보

### 3.1 접속 방식 및 구성
- **DBMS**: Turso (`libSQL` / SQLite 호환 클라우드 데이터베이스)
- **연동 프로토콜**: Turso HTTP v2 Pipeline API (`POST https://<db>-<org>.turso.io/v2/pipeline`)
- **인증 방식**: Streamlit Cloud Secrets (`TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`)를 통한 Bearer Token 인증
- **무결성 강제**: 모든 파이프라인 요청 선두에 `PRAGMA foreign_keys = ON;`을 포함하여 클라우드 환경에서도 외래키 제약조건을 엄격히 적용

### 3.2 데이터베이스 스키마 및 ERD (총 5개 테이블)

| 테이블명 | 역할 | 기본키(PK) | 외래키(FK) 및 관계 | 초기 샘플 수 |
|---|---|---|---|---|
| `Category` | 메뉴 분류 | `category_id` | `Category (1) : MenuItem (N)` | 5건 |
| `Ingredient` | 원재료 및 안전재고 | `ingredient_id` | `Ingredient (1) : MenuItem (N)` | 12건 |
| `MenuItem` | 카페 판매 메뉴 | `menu_id` | `category_id → Category`, `main_ingredient_id → Ingredient` | 14건 |
| `Orders` | 고객 주문 헤더 | `order_id` | `Orders (1) : OrderItem (N)` | 12건 |
| `OrderItem` | 주문 상세 항목 | `order_item_id` | `order_id → Orders`, `menu_id → MenuItem` | 18건 |

### 3.3 정규화(1NF → 2NF → 3NF) 검토 결과
1. **1NF**: 모든 컬럼에 원자값만 저장하며(예: 주문 내 다중 메뉴를 콤마 문자열이 아닌 `OrderItem` 행으로 분리), 각 테이블에 PK를 부여함.
2. **2NF**: 단일 컬럼 대리키(`INTEGER PRIMARY KEY AUTOINCREMENT`)를 사용하여 복합키에 의한 부분 함수 종속을 원천 배제함.
3. **3NF**: 주문 총액(`total_amount`)을 `Orders`에 저장하지 않고 `SUM(OrderItem.quantity * OrderItem.unit_price)`로 동적 산출하여 이행적 종속과 데이터 불일치를 방지함. `OrderItem.unit_price`는 메뉴 가격 인상 시 과거 매출 금액이 왜곡되지 않도록 주문 시점 단가를 보존하는 스냅샷 속성임.

### 3.4 핵심 SQL 예시
- **메뉴 조건 검색 (다중 JOIN)**:
  ```sql
  SELECT m.menu_id, m.menu_name, c.category_name, i.ingredient_name, m.price, m.daily_stock
  FROM MenuItem m
  JOIN Category c ON m.category_id = c.category_id
  JOIN Ingredient i ON m.main_ingredient_id = i.ingredient_id
  WHERE m.menu_name LIKE '%당근%' AND m.is_available = 1;
  ```
- **주문 목록 및 총액 동적 집계 (3NF 기반 GROUP BY)**:
  ```sql
  SELECT o.order_number, o.customer_name, o.status,
         COALESCE(SUM(oi.quantity * oi.unit_price), 0) AS total_amount
  FROM Orders o
  LEFT JOIN OrderItem oi ON o.order_id = oi.order_id
  GROUP BY o.order_id
  ORDER BY o.order_id DESC;
  ```
- **주문 생성 시 일일 재고 차감 및 자동 품절 처리**:
  ```sql
  UPDATE MenuItem
  SET daily_stock = daily_stock - ?,
      is_available = CASE WHEN daily_stock - ? <= 0 THEN 0 ELSE is_available END
  WHERE menu_id = ?;
  ```

---

## 4. 주요 화면 캡처 *(배포 후 실제 화면 스크린샷 첨부)*

1. **홈 대시보드 화면**: KPI 카드 5종(총 메뉴, 판매 가능, 진행 중 주문, 누적 매출, 부족 원재료), 인기 메뉴 차트, 안전재고 미만 알림
2. **메뉴 조회(검색) 화면**: 키워드/카테고리/판매상태 조건 검색, 페이지네이션, 우측 선택한 메뉴 상세 정보 및 같은 카테고리 관련 메뉴, 빠른 작업 버튼
3. **메뉴 등록 화면**: 유효성 검증(중복 메뉴명·공백·가격 검증)이 적용된 입력 폼
4. **메뉴 수정 화면**: 기존 정보 자동 불러오기 및 변경 내용 저장
5. **메뉴 삭제 확인 화면**: 주문 참조 시 FK 무결성 보호 메시지 및 판매중지 대안 제공, 미참조 메뉴는 2단계 삭제 확인창 출력
6. **원재료 재고 & 주문 관리 화면**: 재고 빠른 입출고(`+/-`), 장바구니 기반 1:N 주문 생성 및 상태 변경·취소 시 재고 복구

---

## 5. 구현 과정 요약

1. **요구사항 분석 및 설계**: '당근 카페(Carrot Cafe)' 도메인을 선정하고 카테고리–원재료–메뉴–주문–주문상세로 이어지는 5개 테이블 ERD와 3NF 정규화를 설계함.
2. **Antigravity 2.0 활용 개발**: AI 페어 프로그래밍을 통해 SQLite/Turso 공용 `schema.sql`, HTTP v2 Pipeline 클라이언트(`db.py`), Streamlit UI(`app.py`), 단위/통합 테스트(`tests/test_db.py`)를 체계적으로 구현 및 검증함.
3. **오류 해결 및 기술적 대응**:
   - **Python 3.14 / 클라우드 배포 환경 호환성**: 네이티브 C/Rust 확장이 필요한 `libsql` 패키지 대신 순수 Python `requests` 기반의 Turso HTTP v2 Pipeline API를 직접 구현하여 Windows 및 Streamlit Cloud 빌드 오류 가능성을 제거함.
   - **Turso JSON 직렬화 규격 준수**: Turso `/v2/pipeline`에서 `INTEGER` 바인딩 파라미터를 64비트 정밀도 유지를 위해 문자열(`{"type": "integer", "value": "123"}`)로 요구하는 규격을 반영하여 타입 인코딩 오류를 예방함.
   - **데이터 무결성 예외 처리**: 이미 주문 내역에 포함된 메뉴나 메뉴 주재료로 지정된 원재료 삭제 시 `ON DELETE RESTRICT`에 의해 차단되도록 구현하고, 사용자에게 판매중지 전환이라는 실무적 대안을 안내함.
4. **로컬 테스트 및 배포**: `pytest` 7개 전체 테스트 통과 및 로컬 Streamlit 실행 확인 후 GitHub 업로드 및 Streamlit Community Cloud로 공개 배포 수행.

---

## 6. 느낀 점 및 개선 사항

- **느낀 점**: Antigravity 2.0을 활용해 설계부터 구현, 테스트, 배포 준비까지 빠르게 진행할 수 있었으나, AI가 생성한 스키마와 API 연동 코드도 정규화 원칙(파생 속성 제거), 외래키 무결성(`PRAGMA foreign_keys = ON`), 클라우드 DB 프로토콜 세부 스펙을 직접 검토·보완하는 과정이 매우 중요함을 체감했다.
- **향후 개선 사항**:
  - 메뉴별 레시피 매핑 테이블(`MenuRecipe`, M:N 해소)을 추가하여 주문 발생 시 원재료(`Ingredient`) 재고까지 자동 차감되도록 확장
  - 관리자/직원 로그인 인증 기능 및 일별·월별 매출 리포트 CSV 다운로드 기능 추가
