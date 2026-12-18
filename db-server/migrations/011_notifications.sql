BEGIN;
-- Authentication-owned records: excluded from generic business MCP/HTTP CRUD.
CREATE TABLE auth.notifications (
    notification_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    notice_key VARCHAR(200) NOT NULL UNIQUE,
    category VARCHAR(20) NOT NULL CHECK(category IN ('product','system','business')),
    title VARCHAR(120) NOT NULL CHECK(btrim(title)<>''),
    body TEXT NOT NULL CHECK(btrim(body)<>'' AND length(body)<=20000),
    recipient_id UUID REFERENCES auth.users(user_id) ON DELETE CASCADE,
    page_name VARCHAR(50),
    record_id VARCHAR(100),
    published_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK(category<>'business' OR recipient_id IS NOT NULL),
    CHECK((page_name IS NULL AND record_id IS NULL) OR
      (page_name IN ('sales.orders','sales.quotes','events.feed','process.bom') AND record_id IS NOT NULL))
);
CREATE INDEX notifications_delivery ON auth.notifications(category,published_at DESC,notification_id);
CREATE INDEX notifications_recipient ON auth.notifications(recipient_id);
CREATE TABLE auth.notification_reads (
    user_id UUID NOT NULL REFERENCES auth.users(user_id) ON DELETE CASCADE,
    notification_id UUID NOT NULL REFERENCES auth.notifications(notification_id) ON DELETE CASCADE,
    read_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY(user_id,notification_id)
);
CREATE INDEX notification_reads_notice ON auth.notification_reads(notification_id);
GRANT SELECT,INSERT ON auth.notifications,auth.notification_reads TO mcp_writer;
COMMIT;
