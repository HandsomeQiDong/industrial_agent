-- 仅授予服务角色对项目现有三张业务表的行权限。
GRANT SELECT, INSERT, UPDATE, DELETE
    ON public.orders, public.production_events, public.production_event_files
    TO mcp_writer;
