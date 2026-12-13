BEGIN IMMEDIATE;
INSERT INTO users (id, name, role) VALUES
    (1, 'Покупатель', 'buyer'),
    (2, 'Сотрудник', 'staff');

INSERT INTO products (id, sku, name, price_kopecks, stock) VALUES
    (1, 'NB-48', 'Тетрадь 48 листов', 6000, 24),
    (2, 'PN-05', 'Ручка синяя', 3500, 40),
    (3, 'PC-HB', 'Карандаш HB', 2500, 18),
    (4, 'ST-01', 'Стикеры для заметок', 9500, 12),
    (5, 'CL-12', 'Зажимы для бумаг', 8000, 15),
    (6, 'ER-01', 'Ластик', 4000, 9);
PRAGMA user_version = 1;
COMMIT;
