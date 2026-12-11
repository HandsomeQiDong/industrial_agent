BEGIN;

CREATE SEQUENCE IF NOT EXISTS public.order_number_seq AS BIGINT;
CREATE OR REPLACE FUNCTION public.next_order_number() RETURNS TEXT
LANGUAGE plpgsql VOLATILE SET search_path=public,pg_temp AS $$
DECLARE serial_number TEXT=nextval('public.order_number_seq'::regclass)::text;
BEGIN
  RETURN to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD') || '-'
    || lpad(serial_number,greatest(6,length(serial_number)),'0');
END $$;

ALTER TABLE public.orders ALTER COLUMN order_id SET DEFAULT public.next_order_number();
GRANT USAGE ON SEQUENCE public.order_number_seq TO mcp_writer;

COMMIT;
