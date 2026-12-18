-- Reference-data initialization only. Requires migration 022 and the database owner.
-- Repeated execution preserves administrator customizations and creates no business records.
BEGIN;
SELECT public.initialize_product_taxonomy();
COMMIT;
