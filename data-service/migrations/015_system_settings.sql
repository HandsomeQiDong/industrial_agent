BEGIN;
CREATE TABLE auth.platform_settings (
 id INTEGER PRIMARY KEY CHECK(id=1),
 company_name VARCHAR(200) NOT NULL CHECK(length(btrim(company_name))>0),
 short_name VARCHAR(40) NOT NULL DEFAULT '',
 platform_name VARCHAR(100) NOT NULL CHECK(length(btrim(platform_name))>0),
 logo BYTEA CHECK(logo IS NULL OR octet_length(logo)<=65536),
 version BIGINT NOT NULL DEFAULT 1,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 updated_by VARCHAR(100) NOT NULL DEFAULT '系统初始配置'
);
INSERT INTO auth.platform_settings(id,company_name,platform_name) VALUES(1,'华钛阀门集团','智能制造运营平台');
CREATE TABLE auth.settings_audit (
 audit_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),actor_id UUID REFERENCES auth.users(user_id),
 actor_name VARCHAR(100) NOT NULL,reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 2000),
 before_data JSONB NOT NULL,after_data JSONB NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX settings_audit_time ON auth.settings_audit(created_at DESC,audit_id);
CREATE INDEX settings_audit_actor ON auth.settings_audit(actor_id);
CREATE FUNCTION auth.settings_snapshot(row_data auth.platform_settings) RETURNS JSONB LANGUAGE sql IMMUTABLE AS $$
 SELECT jsonb_build_object('company_name',row_data.company_name,'short_name',row_data.short_name,
  'platform_name',row_data.platform_name,'logo',CASE WHEN row_data.logo IS NULL THEN NULL ELSE md5(row_data.logo) END)
$$;
CREATE FUNCTION auth.protect_platform_settings() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='企业配置不可删除'; END IF;
 NEW.version=OLD.version+1;NEW.updated_at=clock_timestamp();
 NEW.updated_by=COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'运维/数据库');
 RETURN NEW;
END $$;
CREATE TRIGGER protect_platform_settings BEFORE UPDATE OR DELETE ON auth.platform_settings
 FOR EACH ROW EXECUTE FUNCTION auth.protect_platform_settings();
CREATE FUNCTION auth.audit_platform_settings() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF auth.settings_snapshot(OLD) IS DISTINCT FROM auth.settings_snapshot(NEW) THEN
  INSERT INTO auth.settings_audit(actor_id,actor_name,reason,before_data,after_data)
  VALUES(NULLIF(current_setting('app.user_actor_id',TRUE),'')::uuid,NEW.updated_by,
   COALESCE(NULLIF(btrim(current_setting('app.user_reason',TRUE)),''),'数据库维护'),
   auth.settings_snapshot(OLD),auth.settings_snapshot(NEW));
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER audit_platform_settings AFTER UPDATE ON auth.platform_settings FOR EACH ROW EXECUTE FUNCTION auth.audit_platform_settings();
CREATE FUNCTION auth.protect_settings_audit() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='配置变更记录不可修改或删除'; END $$;
CREATE TRIGGER protect_settings_audit BEFORE UPDATE OR DELETE ON auth.settings_audit FOR EACH ROW EXECUTE FUNCTION auth.protect_settings_audit();
CREATE FUNCTION auth.valid_preference_nav(value JSONB) RETURNS BOOLEAN LANGUAGE sql IMMUTABLE AS $$
 SELECT CASE WHEN jsonb_typeof(value)<>'array' THEN FALSE ELSE
  jsonb_array_length(value)<=13 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(value) e WHERE jsonb_typeof(e)<>'string')
  AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements_text(value) e WHERE e NOT IN
   ('overview','sales','planning','production','procurement','inventory','quality','process','equipment','events','algorithms','agent','system'))
  AND (SELECT count(*)=count(DISTINCT e) FROM jsonb_array_elements_text(value) e) END
$$;
CREATE TABLE auth.user_preferences (
 user_id UUID PRIMARY KEY REFERENCES auth.users(user_id),
 theme VARCHAR(10) NOT NULL DEFAULT 'light' CHECK(theme IN ('light','dark')),
 compact_nav BOOLEAN,
 agent_width INTEGER NOT NULL DEFAULT 560 CHECK(agent_width BETWEEN 360 AND 840),
 home_page VARCHAR(60) NOT NULL DEFAULT 'overview.cockpit' CHECK(home_page IN
  ('overview.cockpit','sales.customers','sales.quotes','sales.orders','process.bom','planning.plans','planning.work-orders',
   'production.tasks','production.progress','production.reporting','events.feed','events.timeline','system.connections','system.configuration','system.users')),
 nav_expanded JSONB CHECK(nav_expanded IS NULL OR auth.valid_preference_nav(nav_expanded)),
 version BIGINT NOT NULL DEFAULT 1,updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE FUNCTION auth.version_preferences() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='UPDATE' AND NEW.user_id IS DISTINCT FROM OLD.user_id THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='个人偏好不可转移账号';
 END IF;
 NEW.version=CASE WHEN TG_OP='INSERT' THEN 1 ELSE OLD.version+1 END;NEW.updated_at=clock_timestamp();RETURN NEW;
END $$;
CREATE TRIGGER version_preferences BEFORE INSERT OR UPDATE ON auth.user_preferences FOR EACH ROW EXECUTE FUNCTION auth.version_preferences();
GRANT SELECT,UPDATE ON auth.platform_settings TO mcp_writer;
GRANT SELECT,INSERT ON auth.settings_audit TO mcp_writer;
GRANT SELECT,INSERT,UPDATE ON auth.user_preferences TO mcp_writer;
COMMIT;
