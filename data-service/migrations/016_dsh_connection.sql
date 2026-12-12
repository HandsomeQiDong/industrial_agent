BEGIN;
ALTER TABLE auth.platform_settings ADD COLUMN dsh_web_url VARCHAR(2000);
ALTER TABLE auth.platform_settings ADD CONSTRAINT platform_dsh_url CHECK (
 dsh_web_url IS NULL OR (
  dsh_web_url ~ '^https?://[^/?#[:space:]@]+(/[^?#[:space:]]*)?$'
  AND dsh_web_url !~ '[[:cntrl:]]'
  AND position(chr(92) in dsh_web_url)=0
 )
);
CREATE OR REPLACE FUNCTION auth.settings_snapshot(row_data auth.platform_settings) RETURNS JSONB LANGUAGE sql IMMUTABLE AS $$
 SELECT jsonb_build_object('company_name',row_data.company_name,'short_name',row_data.short_name,
  'platform_name',row_data.platform_name,'logo',CASE WHEN row_data.logo IS NULL THEN NULL ELSE md5(row_data.logo) END,
  'dsh_web_url',row_data.dsh_web_url)
$$;
COMMIT;
