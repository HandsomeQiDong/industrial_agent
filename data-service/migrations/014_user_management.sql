BEGIN;
ALTER TABLE auth.users
 ADD COLUMN display_name VARCHAR(100) NOT NULL DEFAULT '',
 ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'operator' CHECK(role IN ('admin','operator','viewer')),
 ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT TRUE,
 ADD COLUMN last_login_at TIMESTAMPTZ,
 ADD COLUMN management_version BIGINT NOT NULL DEFAULT 1,
 ADD COLUMN updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
-- Existing accounts keep their password and become internal operators. No name implies authority.
UPDATE auth.users SET display_name=username,must_change_password=FALSE;
CREATE INDEX users_username_lower ON auth.users(lower(username));
CREATE INDEX sessions_user_id ON auth.sessions(user_id);
CREATE TABLE auth.user_admin_guard (id INTEGER PRIMARY KEY CHECK(id=1), revision BIGINT NOT NULL DEFAULT 0);
INSERT INTO auth.user_admin_guard(id) VALUES(1);
CREATE TABLE auth.user_audit (
 audit_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 user_id UUID NOT NULL REFERENCES auth.users(user_id),
 actor_id UUID REFERENCES auth.users(user_id),
 actor_name VARCHAR(100) NOT NULL,
 action VARCHAR(100) NOT NULL,
 reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 2000),
 before_data JSONB, after_data JSONB NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX user_audit_user_time ON auth.user_audit(user_id,created_at DESC,audit_id);
CREATE FUNCTION auth.protect_user() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE other_count INTEGER;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='账号不可删除，请停用以保留业务与审计历史'; END IF;
 IF TG_OP='UPDATE' AND NEW.username IS DISTINCT FROM OLD.username THEN
  RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='登录账号创建后不可修改';
 END IF;
 IF TG_OP='INSERT' OR (NEW.role,NEW.is_active) IS DISTINCT FROM (OLD.role,OLD.is_active) THEN
  -- Writing this singleton also defeats stale repeatable-read snapshots.
  UPDATE auth.user_admin_guard SET revision=revision+1 WHERE id=1;
  IF TG_OP='INSERT' AND EXISTS(SELECT 1 FROM auth.users WHERE lower(username)=lower(NEW.username)) THEN
   RAISE EXCEPTION USING ERRCODE='23505',MESSAGE='登录账号已存在';
  END IF;
  IF TG_OP='UPDATE' AND OLD.role='admin' AND OLD.is_active AND (NEW.role<>'admin' OR NOT NEW.is_active) THEN
   SELECT count(*) INTO other_count FROM auth.users WHERE role='admin' AND is_active AND user_id<>OLD.user_id;
   IF other_count=0 THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='至少保留一名启用的系统管理员'; END IF;
  END IF;
 END IF;
 IF btrim(NEW.display_name)='' THEN NEW.display_name=NEW.username; END IF;
 IF btrim(NEW.username)='' THEN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='登录账号不能为空'; END IF;
 IF TG_OP='UPDATE' AND (NEW.password_hash,NEW.role,NEW.is_active,NEW.must_change_password)
       IS DISTINCT FROM (OLD.password_hash,OLD.role,OLD.is_active,OLD.must_change_password) THEN
  DELETE FROM auth.sessions WHERE user_id=OLD.user_id;
 END IF;
 IF TG_OP='UPDATE' THEN
  NEW.updated_at=OLD.updated_at;
  NEW.management_version=OLD.management_version;
  IF (NEW.display_name,NEW.role,NEW.is_active,NEW.password_hash,NEW.must_change_password)
     IS DISTINCT FROM (OLD.display_name,OLD.role,OLD.is_active,OLD.password_hash,OLD.must_change_password) THEN
   NEW.updated_at=clock_timestamp();NEW.management_version=OLD.management_version+1;
  END IF;
 ELSE NEW.management_version=1;NEW.updated_at=clock_timestamp();END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER protect_user BEFORE INSERT OR UPDATE OR DELETE ON auth.users FOR EACH ROW EXECUTE FUNCTION auth.protect_user();
CREATE FUNCTION auth.audit_user() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE previous JSONB; next_data JSONB; action_name TEXT; actor UUID;
BEGIN
 next_data=jsonb_build_object('username',NEW.username,'display_name',NEW.display_name,'role',NEW.role,
  'is_active',NEW.is_active,'must_change_password',NEW.must_change_password);
 IF TG_OP='UPDATE' THEN
  previous=jsonb_build_object('username',OLD.username,'display_name',OLD.display_name,'role',OLD.role,
   'is_active',OLD.is_active,'must_change_password',OLD.must_change_password);
  IF previous=next_data AND NEW.password_hash=OLD.password_hash THEN RETURN NEW; END IF;
 END IF;
 actor=NULLIF(current_setting('app.user_actor_id',TRUE),'')::uuid;
 action_name=COALESCE(NULLIF(current_setting('app.user_action',TRUE),''),CASE WHEN TG_OP='INSERT' THEN '创建账号' ELSE '维护账号' END);
 INSERT INTO auth.user_audit(user_id,actor_id,actor_name,action,reason,before_data,after_data)
 VALUES(NEW.user_id,actor,COALESCE(NULLIF(current_setting('app.actor',TRUE),''),'运维命令/数据库'),action_name,
  COALESCE(NULLIF(btrim(current_setting('app.user_reason',TRUE)),''),'账号维护'),previous,next_data);
 RETURN NEW;
END $$;
CREATE TRIGGER audit_user AFTER INSERT OR UPDATE ON auth.users FOR EACH ROW EXECUTE FUNCTION auth.audit_user();
CREATE FUNCTION auth.protect_user_audit() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION USING ERRCODE='23514',MESSAGE='账号操作记录不可修改或删除'; END $$;
CREATE TRIGGER protect_user_audit BEFORE UPDATE OR DELETE ON auth.user_audit FOR EACH ROW EXECUTE FUNCTION auth.protect_user_audit();
GRANT SELECT,UPDATE ON auth.user_admin_guard TO mcp_writer;
GRANT SELECT,INSERT ON auth.user_audit TO mcp_writer;
COMMIT;
