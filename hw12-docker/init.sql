SET NAMES utf8mb4;
CREATE TABLE inventory (
    book_id BIGINT PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    stock INT NOT NULL,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO inventory (book_id, title, price, stock) VALUES
    (1, '百年孤独', 55.00, 100),
    (2, '人类简史：从动物到上帝', 68.00, 100),
    (3, '活着', 35.00, 100),
    (4, '三体（全集）', 168.00, 100),
    (5, '思考，快与慢', 69.00, 100);
