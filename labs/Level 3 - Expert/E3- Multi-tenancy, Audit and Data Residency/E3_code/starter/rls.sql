-- The second wall when all shops share one PostgreSQL database. ResolveDesk itself uses one SQLite file for each shop.
-- psql -v ON_ERROR_STOP=1 -f rls.sql YOUR_EMPTY_TEST_DATABASE

CREATE TABLE orders (
  tenant     text NOT NULL,
  id         text NOT NULL,
  amount_inr integer NOT NULL,
  PRIMARY KEY (tenant, id)          -- both shops may have an ord_0001
);
INSERT INTO orders VALUES ('demo_shop', 'ord_0001', 510), ('second_shop', 'ord_0001', 7010);

ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders FORCE ROW LEVEL SECURITY;      -- without it, the owner of the table sees everything
CREATE POLICY one_shop ON orders                  -- for reading and for writing
  USING (tenant = current_setting('app.tenant', true));

CREATE ROLE resolvedesk_app NOLOGIN;              -- the program must not be a superuser: a superuser sees everything
GRANT SELECT, INSERT, UPDATE ON orders TO resolvedesk_app;
SET ROLE resolvedesk_app;

\echo 'No shop is set: no rows'
SELECT * FROM orders;

BEGIN;
SELECT set_config('app.tenant', 'demo_shop', true);   -- true: only until the end of this transaction
\echo 'A query that forgets the shop'
SELECT * FROM orders WHERE id = 'ord_0001';
\echo 'Writing for another shop: 0 rows are found, and a new row is refused'
UPDATE orders SET amount_inr = 0 WHERE tenant = 'second_shop';
\set ON_ERROR_STOP off
INSERT INTO orders VALUES ('second_shop', 'ord_9999', 1);
ROLLBACK;
