CREATE TABLE benchmark_items (
    item_id integer PRIMARY KEY,
    category text NOT NULL,
    value integer NOT NULL
);

INSERT INTO benchmark_items (item_id, category, value)
SELECT item_id,
       'category-' || lpad((item_id % 10)::text, 2, '0'),
       item_id * 7
FROM generate_series(1, 10000) AS item_id;

CREATE INDEX benchmark_items_category_idx ON benchmark_items (category);

ANALYZE benchmark_items;
