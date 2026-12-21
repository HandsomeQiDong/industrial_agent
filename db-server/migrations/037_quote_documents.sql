BEGIN;
-- Independent documents. Legacy quotations and their order references remain unchanged.
CREATE TABLE auth.quote_numbers (
 quote_no text PRIMARY KEY CHECK (quote_no ~ '^QUO-[0-9]{8}-[0-9]{4}$'),
 actor_id uuid NOT NULL, issued_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE auth.quotes (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 quote_no text UNIQUE NOT NULL REFERENCES auth.quote_numbers,
 title varchar(100) NOT NULL, quote_company_name varchar(200) NOT NULL,
 customer_name varchar(100) NOT NULL, customer_id uuid, contact_name varchar(50) NOT NULL,
 contact_phone varchar(30) NOT NULL, quote_date date NOT NULL, valid_until date NOT NULL CHECK(valid_until>=quote_date),
 sales_owner_id uuid NOT NULL, sales_owner text NOT NULL, currency text NOT NULL CHECK(currency='CNY'),
 status text NOT NULL CHECK(status IN ('DRAFT','FINALIZED','VOID')),
 freight_amount numeric(18,2) NOT NULL CHECK(freight_amount>=0),
 net_total numeric(18,2) NOT NULL, tax_total numeric(18,2) NOT NULL, gross_total numeric(18,2) NOT NULL,
 amount_in_words text NOT NULL, payment_terms text NOT NULL, delivery_place text NOT NULL, delivery_period text NOT NULL,
 warranty text NOT NULL, quote_note text NOT NULL, internal_remark text NOT NULL,
 source_quote_id uuid REFERENCES auth.quotes, converted_order_id text, approval_instance_id uuid, last_send_log_id uuid,
 version int NOT NULL DEFAULT 1, created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(), void_reason text,
 CHECK(gross_total=net_total+tax_total+freight_amount)
);
CREATE INDEX quotes_creator_updated ON auth.quotes(created_by,updated_at DESC);
CREATE INDEX quotes_updated ON auth.quotes(updated_at DESC);
CREATE TABLE auth.quote_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), quote_id uuid NOT NULL REFERENCES auth.quotes,
 line_no int NOT NULL, product_name varchar(100) NOT NULL, product_id uuid, model_spec varchar(500) NOT NULL,
 unit varchar(20) NOT NULL, quantity numeric(18,4) CHECK(quantity>0), unit_price numeric(18,4) CHECK(unit_price>=0),
 discount_rate numeric(5,2) NOT NULL CHECK(discount_rate BETWEEN 0 AND 100),
 tax_rate numeric(5,2) NOT NULL CHECK(tax_rate BETWEEN 0 AND 100),
 net_amount numeric(18,2) NOT NULL, tax_amount numeric(18,2) NOT NULL, gross_amount numeric(18,2) NOT NULL,
 line_remark varchar(200) NOT NULL, UNIQUE(quote_id,line_no),
 CHECK(gross_amount=net_amount+tax_amount)
);
CREATE TABLE auth.quote_events (
 event_id uuid PRIMARY KEY, quote_id uuid NOT NULL REFERENCES auth.quotes,
 event_type text NOT NULL, occurred_at timestamptz NOT NULL, payload jsonb NOT NULL
);
CREATE INDEX quote_event_history ON auth.quote_events(quote_id,occurred_at);
GRANT SELECT,INSERT ON auth.quote_numbers,auth.quotes,auth.quote_items,auth.quote_events TO mcp_writer;
GRANT UPDATE ON auth.quotes TO mcp_writer;
GRANT DELETE ON auth.quote_items TO mcp_writer;
COMMIT;
