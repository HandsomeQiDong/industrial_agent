-- Destructive maintenance, explicitly invoked by the operator. Never run as a migration.
-- Clear public business rows only. Keep schema, auth records and sequence values.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '120s';

DO $clear_public$
DECLARE
    target_tables TEXT;
    item RECORD;
    remaining BIGINT;
    table_count INTEGER;
BEGIN
    IF current_database() IN ('postgres', 'template0', 'template1')
       OR to_regclass('public.orders') IS NULL OR to_regclass('public.customers') IS NULL THEN
        RAISE EXCEPTION '目标数据库不符合当前平台业务库结构，拒绝清空：%', current_database();
    END IF;

    -- The deployed platform uses ordinary tables. Refuse unsupported structures
    -- rather than implicitly touching descendants or leaving cached/remote rows.
    IF EXISTS (
        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relkind IN ('p','f','m')
    ) OR EXISTS (
        SELECT 1 FROM pg_inherits i
        JOIN pg_class parent ON parent.oid=i.inhparent
        JOIN pg_class child ON child.oid=i.inhrelid
        JOIN pg_namespace pn ON pn.oid=parent.relnamespace
        JOIN pg_namespace cn ON cn.oid=child.relnamespace
        WHERE pn.nspname='public' OR cn.nspname='public'
    ) THEN
        RAISE EXCEPTION 'public 存在分区、继承、外部表或物化视图，请先人工核对范围；未清空数据';
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_constraint fk
        JOIN pg_class source ON source.oid=fk.conrelid
        JOIN pg_class target ON target.oid=fk.confrelid
        JOIN pg_namespace sn ON sn.oid=source.relnamespace
        JOIN pg_namespace tn ON tn.oid=target.relnamespace
        WHERE fk.contype='f' AND tn.nspname='public' AND sn.nspname<>'public'
    ) THEN
        RAISE EXCEPTION '其他 schema 的表引用 public，拒绝级联清理；未清空数据';
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND NOT t.tgisinternal AND (t.tgtype::INTEGER & 32)<>0
    ) THEN
        RAISE EXCEPTION 'public 存在自定义 TRUNCATE 触发器，请先核对副作用；未清空数据';
    END IF;

    SELECT string_agg(format('ONLY %I.%I', n.nspname, c.relname), ', ' ORDER BY c.relname), count(*)
      INTO target_tables, table_count
      FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relkind='r';

    RAISE NOTICE '目标数据库：%；仅清空 public 中的 % 张业务表', current_database(), table_count;
    EXECUTE 'TRUNCATE TABLE ' || target_tables || ' CONTINUE IDENTITY RESTRICT';

    FOR item IN SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relkind='r' ORDER BY c.relname
    LOOP
        EXECUTE format('SELECT count(*) FROM ONLY public.%I', item.relname) INTO remaining;
        IF remaining<>0 THEN
            RAISE EXCEPTION '核验失败：public.% 仍有 % 条记录，回滚全部清理', item.relname, remaining;
        END IF;
        RAISE NOTICE 'public.%：0 条记录', item.relname;
    END LOOP;
END;
$clear_public$;
COMMIT;
