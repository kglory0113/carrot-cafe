-- ============================================================================
-- 당근 카페 (Carrot Cafe) 주문 및 재고 관리 시스템 데이터베이스 스키마
-- DBMS: Turso (libSQL / SQLite 호환 클라우드 DB) & SQLite3
-- 정규화: 1NF -> 2NF -> 3NF (이행적 종속 제거 및 파생 속성 total_amount 동적 집계)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ----------------------------------------------------------------------------
-- 1. Category (메뉴 카테고리) - 1:N -> MenuItem
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Category (
    category_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name TEXT    NOT NULL UNIQUE,
    description   TEXT    NOT NULL DEFAULT ''
);

-- ----------------------------------------------------------------------------
-- 2. Ingredient (원재료 및 재고) - 1:N -> MenuItem
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Ingredient (
    ingredient_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    ingredient_name TEXT    NOT NULL UNIQUE,
    storage_type    TEXT    NOT NULL CHECK (storage_type IN ('냉장', '냉동', '실온')),
    unit            TEXT    NOT NULL,
    stock_qty       REAL    NOT NULL CHECK (stock_qty >= 0),
    min_stock_qty   REAL    NOT NULL CHECK (min_stock_qty >= 0),
    supplier        TEXT    NOT NULL DEFAULT '',
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now', '+9 hours'))
);

-- ----------------------------------------------------------------------------
-- 3. MenuItem (카페 메뉴) - FK: Category(1:N), Ingredient(1:N)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS MenuItem (
    menu_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id        INTEGER NOT NULL,
    main_ingredient_id INTEGER NOT NULL,
    menu_name          TEXT    NOT NULL UNIQUE,
    price              INTEGER NOT NULL CHECK (price > 0),
    daily_stock        INTEGER NOT NULL CHECK (daily_stock >= 0),
    is_signature       INTEGER NOT NULL DEFAULT 0 CHECK (is_signature IN (0, 1)),
    is_available       INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1)),
    description        TEXT    NOT NULL DEFAULT '',
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', '+9 hours')),
    FOREIGN KEY (category_id) REFERENCES Category(category_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (main_ingredient_id) REFERENCES Ingredient(ingredient_id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ----------------------------------------------------------------------------
-- 4. Orders (고객 주문) - 1:N -> OrderItem
--    * total_amount는 OrderItem(quantity * unit_price)에서 동적 집계하여 3NF 준수
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Orders (
    order_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number  TEXT    NOT NULL UNIQUE,
    customer_name TEXT    NOT NULL,
    order_type    TEXT    NOT NULL CHECK (order_type IN ('매장', '포장')),
    status        TEXT    NOT NULL DEFAULT '접수' CHECK (status IN ('접수', '제조중', '완료', '취소')),
    memo          TEXT    NOT NULL DEFAULT '',
    ordered_at    TEXT    NOT NULL DEFAULT (datetime('now', '+9 hours'))
);

-- ----------------------------------------------------------------------------
-- 5. OrderItem (주문 상세) - FK: Orders(1:N), MenuItem(1:N)
--    * unit_price는 주문 시점의 단가 스냅샷으로, 메뉴 가격 변동 이력 보존
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS OrderItem (
    order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id      INTEGER NOT NULL,
    menu_id       INTEGER NOT NULL,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    unit_price    INTEGER NOT NULL CHECK (unit_price > 0),
    FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (menu_id)  REFERENCES MenuItem(menu_id) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- 검색 성능 향상을 위한 인덱스
CREATE INDEX IF NOT EXISTS idx_menuitem_category ON MenuItem(category_id);
CREATE INDEX IF NOT EXISTS idx_menuitem_ingredient ON MenuItem(main_ingredient_id);
CREATE INDEX IF NOT EXISTS idx_orderitem_order ON OrderItem(order_id);
CREATE INDEX IF NOT EXISTS idx_orderitem_menu ON OrderItem(menu_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON Orders(status);

-- ============================================================================
-- 초기 샘플 데이터 (주요 테이블 10건 이상)
-- ============================================================================

-- 1) Category (5건)
INSERT OR IGNORE INTO Category (category_id, category_name, description) VALUES
(1, '시그니처 당근 음료', '제주 구좌 햇당근을 활용한 당근 카페 대표 시그니처 음료'),
(2, '커피 & 에스프레소', '스페셜티 원두로 추출한 클래식 커피 및 라떼 메뉴'),
(3, '당근 베이커리', '매일 아침 매장에서 직접 굽는 수제 당근 케이크 및 구움과자'),
(4, '에이드 & 티', '상큼한 과일 에이드와 제주산 프리미엄 블렌딩 티'),
(5, '원두 & 굿즈', '집에서도 즐기는 당근 카페 시그니처 드립백 및 머그 굿즈');

-- 2) Ingredient (12건)
INSERT OR IGNORE INTO Ingredient (ingredient_id, ingredient_name, storage_type, unit, stock_qty, min_stock_qty, supplier, updated_at) VALUES
(1,  '제주 구좌 햇당근',     '냉장', 'kg',  28.5, 10.0, '구좌농협 직송',     '2026-12-08 09:00:00'),
(2,  '100% 당근 착즙 퓨레',  '냉장', 'L',   14.0,  5.0, '제주프레시팜',     '2026-12-09 08:30:00'),
(3,  '마스카포네 크림치즈',   '냉장', 'kg',   3.2,  4.0, '서울유업푸드',     '2026-12-09 10:15:00'),
(4,  '스페셜티 에스프레소 원두', '실온', 'kg', 18.0,  6.0, '한라로스터스',     '2026-12-07 14:00:00'),
(5,  '유기농 저지방 우유',   '냉장', 'L',   32.0, 12.0, '제주목장유업',     '2026-12-10 07:30:00'),
(6,  '오트(귀리) 밀크',      '실온', 'L',    4.5,  6.0, '그린플랜트',       '2026-12-09 11:00:00'),
(7,  '프랑스산 발효버터',    '냉동', 'kg',   7.5,  3.0, '베이킹코리아',     '2026-12-06 16:20:00'),
(8,  '실론 시나몬 파우더',   '실온', 'g',  950.0, 300.0, '스파이스마켓',     '2026-12-05 13:10:00'),
(9,  '캘리포니아 호두 분태', '냉동', 'kg',   2.1,  2.5, '너츠월드',         '2026-12-08 15:45:00'),
(10, '제주 유기농 말차 파우더', '냉장', 'g', 1200.0, 400.0, '서귀포다원',       '2026-12-07 12:00:00'),
(11, '청사과 & 레몬 착즙액', '냉장', 'L',    8.0,  3.0, '과수원상회',       '2026-12-09 09:40:00'),
(12, '마다가스카르 바닐라빈 시럽', '실온', 'L', 6.5, 2.0, '스위트아로마',   '2026-12-08 17:00:00');

-- 3) MenuItem (14건)
INSERT OR IGNORE INTO MenuItem (menu_id, category_id, main_ingredient_id, menu_name, price, daily_stock, is_signature, is_available, description, created_at) VALUES
(1,  1, 2, '당근 크림 라떼',           6200, 24, 1, 1, '달콤한 제주 당근 퓨레와 부드러운 크림치즈 폼이 어우러진 대표 음료', '2026-12-01 09:00:00'),
(2,  1, 1, '제주 당근 100% 착즙 주스', 6500, 18, 1, 1, '물과 설탕 없이 제주 구좌 햇당근만 그대로 착즙한 건강 주스', '2026-12-01 09:05:00'),
(3,  1, 8, '당근 시나몬 카푸치노',     5800, 15, 1, 1, '은은한 시나몬 향과 당근 스팀 밀크가 조화로운 겨울 시즌 메뉴', '2026-12-01 09:10:00'),
(4,  1, 3, '버니 아인슈페너',          6300,  0, 1, 0, '진한 에스프레소 위에 당근 마스카포네 크림을 올린 아인슈페너', '2026-12-01 09:15:00'),
(5,  2, 4, '당근 카페 아메리카노',     4500, 50, 0, 1, '견과류와 캐러멜 노트가 느껴지는 하우스 블렌드 아메리카노', '2026-12-01 09:20:00'),
(6,  2, 5, '플랫 화이트',              5000, 30, 0, 1, '고소한 스페셜티 리스트레토와 실키한 유기농 우유의 밸런스', '2026-12-01 09:25:00'),
(7,  2, 12, '바닐라 빈 오트 라떼',     5700, 20, 0, 1, '천연 바닐라빈과 고소한 오트 밀크로 만든 깔끔한 라떼', '2026-12-01 09:30:00'),
(8,  2, 6, '오트 흑당 콜드브루',       5900, 14, 0, 1, '12시간 저온 추출 콜드브루에 귀리 우유를 더한 부드러운 커피', '2026-12-01 09:35:00'),
(9,  3, 3, '제주 구좌 당근 케이크',    7200, 12, 1, 1, '촉촉한 당근 시트 사이에 진한 마스카포네 크림치즈를 샌드한 베스트셀러', '2026-12-01 09:40:00'),
(10, 3, 9, '호두 시나몬 당근 머핀',    4800, 16, 0, 1, '고소한 호두 분태와 당근 채가 듬뿍 들어간 수제 브런치 머핀', '2026-12-01 09:45:00'),
(11, 3, 7, '당근 버터 스콘',           4500, 20, 0, 1, '프랑스산 발효버터 풍미가 가득한 겉바속촉 당근 스콘', '2026-12-01 09:50:00'),
(12, 3, 10, '당근밭 말차 티라미수',    7500,  8, 1, 1, '당근 크림과 제주 유기농 말차 파우더를 층층이 쌓은 디저트', '2026-12-01 09:55:00'),
(13, 4, 11, '당근 청사과 스파클링 에이드', 6000, 22, 0, 1, '상큼한 청사과 착즙액과 당근 주스가 톡 쏘게 어우러진 에이드', '2026-12-01 10:00:00'),
(14, 5, 4, '당근 카페 시그니처 드립백(8개입)', 14000, 25, 0, 1, '당근 케이크와 가장 잘 어울리는 로스팅 원두 드립백 기프트 세트', '2026-12-01 10:05:00');

-- 4) Orders (12건)
INSERT OR IGNORE INTO Orders (order_id, order_number, customer_name, order_type, status, memo, ordered_at) VALUES
(1,  'CC-20261209-001', '김하늘', '매장', '완료',   '케이크 포크 2개 요청',         '2026-12-09 10:12:00'),
(2,  'CC-20261209-002', '이서준', '포장', '완료',   '아이스 음료 얼음 적게',        '2026-12-09 11:05:00'),
(3,  'CC-20261209-003', '박지민', '매장', '완료',   '',                             '2026-12-09 13:20:00'),
(4,  'CC-20261209-004', '최유진', '포장', '완료',   '선물용 쇼핑백 포장',           '2026-12-09 15:40:00'),
(5,  'CC-20261209-005', '정민수', '매장', '취소',   '고객 요청으로 주문 취소',      '2026-12-09 16:15:00'),
(6,  'CC-20261210-001', '강수빈', '매장', '완료',   '시나몬 파우더 별도 요청',      '2026-12-10 09:30:00'),
(7,  'CC-20261210-002', '윤도현', '포장', '완료',   '캐리어에 담아주세요',          '2026-12-10 10:45:00'),
(8,  'CC-20261210-003', '한소희', '매장', '제조중', '머핀 따뜻하게 데워주세요',     '2026-12-10 13:10:00'),
(9,  'CC-20261210-004', '오태양', '포장', '제조중', '빨대 2개 부탁드려요',          '2026-12-10 14:25:00'),
(10, 'CC-20261210-005', '서예진', '매장', '접수',   '창가 자리 픽업 대기',          '2026-12-10 15:50:00'),
(11, 'CC-20261210-006', '임재현', '포장', '접수',   '영수증 출력 요청',             '2026-12-10 16:40:00'),
(12, 'CC-20261210-007', '조은비', '매장', '접수',   '',                             '2026-12-10 17:15:00');

-- 5) OrderItem (18건)
INSERT OR IGNORE INTO OrderItem (order_item_id, order_id, menu_id, quantity, unit_price) VALUES
(1,  1,  1,  1, 6200),
(2,  1,  9,  1, 7200),
(3,  2,  2,  2, 6500),
(4,  3,  5,  2, 4500),
(5,  3,  11, 1, 4500),
(6,  4,  14, 1, 14000),
(7,  4,  9,  1, 7200),
(8,  5,  3,  1, 5800),
(9,  6,  1,  2, 6200),
(10, 6,  12, 1, 7500),
(11, 7,  7,  2, 5700),
(12, 7,  10, 2, 4800),
(13, 8,  6,  1, 5000),
(14, 8,  10, 1, 4800),
(15, 9,  13, 2, 6000),
(16, 10, 1,  1, 6200),
(17, 11, 9,  2, 7200),
(18, 12, 2,  1, 6500);
