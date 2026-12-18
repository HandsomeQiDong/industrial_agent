"""Platform equipment registry. Professional valve assets remain independent."""
import csv
import io
from datetime import date
from typing import Literal
from uuid import UUID, uuid5

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError, model_validator
from pydantic_core import to_jsonable_python
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response


class Fields(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class Parameter(Fields):
    key: str = Field(pattern=r'^[a-z][a-z0-9_]{0,39}$')
    label: str = Field(min_length=1, max_length=100)
    type: Literal['text', 'number'] = 'text'
    unit: str = Field(default='', max_length=20)
    required: StrictBool = False


class Category(Fields):
    name: str = Field(min_length=1, max_length=100)
    attribute_schema: list[Parameter] = Field(default_factory=list, max_length=40)
    is_active: StrictBool = True


class Location(Fields):
    workshop_id: UUID | None = None
    name: str = Field(min_length=1, max_length=100)
    parent_id: UUID | None = None
    kind: Literal['工厂', '车间', '产线/工作中心', '工位']
    is_active: StrictBool = True


class Capability(Fields):
    process: str = Field(min_length=1, max_length=100)
    scope: str = Field(default='', max_length=500)
    tooling: str = Field(default='', max_length=500)
    restriction: str = Field(default='', max_length=500)


class Profile(Fields):
    model: str = Field(default='', max_length=100)
    manufacturer: str = Field(default='', max_length=100)
    serial_number: str = Field(default='', max_length=100)
    ownership: Literal['自有', '租赁', '借用'] = '自有'
    asset_code: str = Field(default='', max_length=100)
    installed_at: str = Field(default='', max_length=200)
    purpose: str = Field(default='', max_length=2000)
    manufactured_on: date | None = None
    arrived_on: date | None = None
    accepted_on: date | None = None
    commissioned_on: date | None = None
    warranty_until: date | None = None
    legacy_tag: str = Field(default='', max_length=100)
    source_name: str = Field(default='', max_length=100)
    external_id: str = Field(default='', max_length=100)
    remark: str = Field(default='', max_length=10000)
    capabilities: list[Capability] = Field(default_factory=list, max_length=50)

    @model_validator(mode='after')
    def chronology(self):
        dates = [getattr(self, key) for key in ('manufactured_on', 'arrived_on', 'accepted_on', 'commissioned_on')]
        supplied = [d for d in dates if d]
        if supplied != sorted(supplied):
            raise ValueError('出厂、到厂、验收及投用日期应按时间顺序填写')
        if self.warranty_until and self.commissioned_on and self.warranty_until < self.commissioned_on:
            raise ValueError('质保截止日期不能早于投用日期')
        return self


class Equipment(Fields):
    request_id: UUID | None = None
    name: str = Field(min_length=1, max_length=100)
    category_id: UUID
    location_id: UUID
    department: str = Field(min_length=1, max_length=100)
    owner_id: UUID | None = None
    parent_id: UUID | None = None
    criticality: Literal['一般', '重要', '关键'] = '一般'
    profile: Profile = Field(default_factory=Profile)
    attributes: dict[str, str] = Field(default_factory=dict, max_length=100)

    @model_validator(mode='after')
    def attribute_lengths(self):
        if any(len(k) > 40 or len(v) > 2000 for k, v in self.attributes.items()):
            raise ValueError('参数长度超限')
        return self


class Transfer(Fields):
    location_id: UUID
    department: str = Field(min_length=1, max_length=100)
    owner_id: UUID | None = None


class Status(Fields):
    management_status: Literal['草稿', '待验收', '在用', '封存', '待报废', '已报废']


class Entry(Fields):
    kind: Literal['点检', '保养', '维修', '故障', '文档', '备件', '生产任务']
    title: str = Field(min_length=1, max_length=200)
    details: str = Field(default='', max_length=10000)
    occurred_on: date
    status: Literal['待处理', '已完成', '已取消'] = Field(
        default_factory=lambda data: '待处理' if data.get('kind') in ('故障', '维修') else '已完成'
    )
    url: str = Field(default='', max_length=2000)
    item_id: UUID | None = None
    work_order_id: UUID | None = None

    @model_validator(mode='after')
    def links(self):
        from urllib.parse import urlsplit
        if self.url:
            parsed = urlsplit(self.url)
            if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError('文档地址必须是有效的 HTTP/HTTPS 地址')
        if (self.kind == '备件') != bool(self.item_id) or (self.kind == '生产任务') != bool(self.work_order_id):
            raise ValueError('请关联对应的真实备件或生产工单')
        if self.kind in ('文档', '备件', '生产任务') and self.status != '已完成':
            raise ValueError('关联记录不使用运维处理状态')
        return self


class CloseEntry(Fields):
    entry_id: UUID
    status: Literal['已完成', '已取消']


class Write(Fields):
    action: Literal['create', 'edit', 'category', 'location', 'transfer', 'status', 'entry', 'close-entry']
    identifier: UUID | None = None
    version: str | None = Field(default=None, pattern=r'^[0-9]+$')
    reason: str = Field(min_length=1, max_length=2000)
    payload: dict


MODELS = {'create': Equipment, 'edit': Equipment, 'category': Category, 'location': Location,
          'transfer': Transfer, 'status': Status, 'entry': Entry, 'close-entry': CloseEntry}
CSV_FIELDS = ['设备名称', '设备分类', '组织位置', '责任部门', '负责人账号', '关键等级', '规格型号', '制造商', '出厂编号', '安装位置']


def error_response(exc):
    if isinstance(exc, ValidationError):
        messages = ['.'.join(str(k) for k in e['loc']) + '：' + e['msg'] for e in exc.errors()[:5]]
        return JSONResponse({'error': '字段校验失败；' + '；'.join(messages)}, status_code=422)
    if isinstance(exc, ValueError):
        return JSONResponse({'error': str(exc)}, status_code=422)
    if isinstance(exc, psycopg.errors.InsufficientPrivilege):
        return JSONResponse({'error': '当前账号无此操作权限或会话已失效'}, status_code=403)
    if isinstance(exc, psycopg.IntegrityError):
        message = '名称或关联记录重复，请核对' if isinstance(exc, psycopg.errors.UniqueViolation) else exc.diag.message_primary
        return JSONResponse({'error': message}, status_code=409)
    if isinstance(exc, psycopg.DataError):
        return JSONResponse({'error': '字段类型或参数数值无效'}, status_code=422)
    return JSONResponse({'error': '设备服务不可用，请检查数据库迁移025后重试'}, status_code=503)


def location_paths(rows):
    by_id = {str(r['location_id']): r for r in rows}
    def path(row):
        parts, seen = [row['name']], {str(row['location_id'])}
        parent = by_id.get(str(row['parent_id']))
        while parent and str(parent['location_id']) not in seen:
            seen.add(str(parent['location_id'])); parts.insert(0, parent['name'])
            parent = by_id.get(str(parent['parent_id']))
        return ' / '.join(parts)
    for row in rows:
        row['path'] = path(row)
        parent, enabled = row, True
        seen = set()
        while parent and str(parent['location_id']) not in seen:
            seen.add(str(parent['location_id'])); enabled &= parent['is_active']
            parent = by_id.get(str(parent['parent_id']))
        row['effective_active'] = enabled
    return rows


SOURCE = ''' FROM equipment e JOIN equipment_categories c USING(category_id)
 JOIN equipment_locations l USING(location_id) LEFT JOIN auth.users u ON u.user_id=e.owner_id'''
COLUMNS = "e.*,e.version::text AS version,c.name AS category_name,l.name AS location_name,u.display_name AS owner_name,u.username AS owner_username"


def equipment_filters(params, uid):
    where, values = [], []
    if key := params.get('keyword', '').strip():
        where.append("strpos(lower(concat_ws(' ',e.equipment_code,e.name,e.profile->>'model',e.profile->>'serial_number')),lower(%s))>0")
        values.append(key[:200])
    for key, column in [('category', 'e.category_id'), ('status', 'e.management_status')]:
        if params.get(key):
            values.append(UUID(params[key]) if key == 'category' else params[key]); where.append(column + '=%s')
    for key, column in [('department', 'e.department'), ('criticality', 'e.criticality'), ('owner', 'e.owner_id')]:
        if params.get(key):
            where.append(column + '=%s')
            values.append(UUID(params[key]) if key == 'owner' else params[key])
    if params.get('location'):
        values.append(UUID(params['location']))
        where.append('e.location_id IN (WITH RECURSIVE tree AS (SELECT location_id FROM equipment_locations WHERE location_id=%s UNION ALL SELECT l.location_id FROM equipment_locations l JOIN tree t ON l.parent_id=t.location_id) SELECT location_id FROM tree)')
    if params.get('view') == 'critical':
        where.append("e.criticality='关键'")
    elif params.get('view') == 'inactive':
        where.append("e.management_status IN ('封存','待报废','已报废')")
    elif params.get('view') == 'mine':
        where.append('e.owner_id=%s'); values.append(uid)
    return (' WHERE ' + ' AND '.join(where) if where else ''), values


def register_equipment_routes(mcp, get_connection, csv_cell):
    def options(conn):
        return {
            'departments': [r['name'] for r in conn.execute(
                "SELECT DISTINCT name FROM org_units WHERE kind='部门' AND org_available(unit_id) ORDER BY name")],
            'workshops': conn.execute("""SELECT u.unit_id,u.name,p.name AS parent_name
                FROM org_units u LEFT JOIN org_units p ON p.unit_id=u.parent_id
                WHERE u.kind='车间' AND org_available(u.unit_id) ORDER BY p.name,u.name""").fetchall(),
            'categories': conn.execute('SELECT *,version::text AS version FROM equipment_categories ORDER BY name').fetchall(),
            'locations': location_paths(conn.execute("""SELECT l.*,l.version::text AS version,u.name AS workshop
                FROM equipment_locations l LEFT JOIN org_resource_links r
                ON r.resource_kind='生产位置' AND r.resource_id=l.location_id AND r.active
                LEFT JOIN org_units u ON u.unit_id=r.unit_id AND u.kind='车间' AND org_available(u.unit_id)
                ORDER BY l.name""").fetchall()),
            'owners': conn.execute('SELECT user_id,username,display_name,is_active FROM auth.users ORDER BY display_name,username').fetchall(),
            'equipment': conn.execute('SELECT equipment_id,equipment_code,name,parent_id,management_status FROM equipment ORDER BY equipment_code').fetchall(),
        }

    def write(conn, body, actor):
        model = MODELS[body.action].model_validate(body.payload)
        if body.identifier is None:
            if body.action not in ('create', 'category', 'location') or body.version is not None:
                raise ValueError('请提供对象标识与版本')
        elif body.version is None or body.action == 'create':
            raise ValueError('请提供有效版本')
        if body.action == 'create' and not model.request_id:
            raise ValueError('新建请求标识缺失，请重新打开登记表')
        workshop = model.workshop_id if body.action == 'location' else None
        if workshop:
            if body.identifier or model.kind != '车间' or not conn.execute(
                    "SELECT 1 FROM org_units WHERE unit_id=%s AND kind='车间' AND org_available(unit_id)",
                    (workshop,)).fetchone():
                raise ValueError('仅新增车间位置时可关联有效车间')
        result = conn.execute('SELECT public.equipment_write(%s,%s,%s,%s,%s,%s,%s) AS identifier',
                            (body.action, Jsonb(model.model_dump(mode='json')), body.identifier,
                             int(body.version) if body.version else None, actor['user_id'], actor['csrf_token'], body.reason)).fetchone()
        if workshop:
            conn.execute("SELECT set_config('app.actor',%s,true)", (actor['username'],))
            conn.execute("""INSERT INTO org_resource_links(resource_kind, resource_id, unit_id, remark)
                            VALUES ('生产位置',%s,%s,%s)""", (result['identifier'], workshop, body.reason))
        return result

    @mcp.custom_route('/api/equipment/options', methods=['GET'])
    async def get_options(request):
        def read():
            with get_connection() as conn:
                return options(conn)
        try:
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)))
        except psycopg.Error as exc:
            return error_response(exc)

    @mcp.custom_route('/api/equipment', methods=['GET', 'POST'])
    async def registry(request):
        try:
            if request.method == 'POST':
                body = Write.model_validate_json(await request.body())
                def save():
                    with get_connection() as conn:
                        return write(conn, body, request.state.user)
                return JSONResponse(to_jsonable_python(await run_in_threadpool(save)), status_code=201 if body.action == 'create' else 200)
            def read():
                params = request.query_params
                where, values = equipment_filters(params, request.state.user['user_id'])
                page = max(1, int(params.get('page', '1')))
                selected = UUID(params['selected']) if params.get('selected') else None
                with get_connection() as conn:
                    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                    paths = {str(r['location_id']): r['path'] for r in location_paths(conn.execute('SELECT * FROM equipment_locations').fetchall())}
                    total = conn.execute('SELECT count(*) AS n' + SOURCE + where, values).fetchone()['n']
                    page = min(page, max(1, (total + 19) // 20))
                    rows = conn.execute('SELECT ' + COLUMNS + SOURCE + where + ' ORDER BY e.created_at DESC,e.equipment_id LIMIT 20 OFFSET %s', [*values, (page - 1) * 20]).fetchall()
                    detail = conn.execute('SELECT ' + COLUMNS + SOURCE + ' WHERE e.equipment_id=%s', (selected,)).fetchone() if selected else None
                    if detail:
                        detail['pending_count'] = conn.execute("""SELECT count(*) AS n FROM equipment_entries
                            WHERE equipment_id=%s AND status='待处理' AND kind IN ('故障','维修','保养','点检')""",
                            (selected,)).fetchone()['n']
                    for row in [*rows, *([detail] if detail else [])]:
                        row.update(location_path=paths.get(str(row['location_id']), ''), runtime_status='未知', health_status='未评估', communication_status='未接入', observed_at=None)
                    return {'items': rows, 'total': total, 'page': page, 'page_size': 20, 'selected': detail}
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)))
        except (ValueError, psycopg.Error) as exc:
            return error_response(exc)

    @mcp.custom_route('/api/equipment/workspace', methods=['GET'])
    async def workspace(request):
        try:
            identifier = UUID(request.query_params.get('equipment_id', ''))
            page = max(1, int(request.query_params.get('page', '1')))
            kind = request.query_params.get('kind', 'maintenance')
            def read():
                with get_connection() as conn:
                    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                    children = conn.execute('SELECT equipment_id,equipment_code,name,management_status FROM equipment WHERE parent_id=%s ORDER BY equipment_code', (identifier,)).fetchall()
                    if kind == 'changes':
                        total = conn.execute('SELECT count(*) AS n FROM equipment_changes WHERE object_id=%s', (identifier,)).fetchone()['n']
                        items = conn.execute('SELECT * FROM equipment_changes WHERE object_id=%s ORDER BY change_id DESC LIMIT 20 OFFSET %s', (identifier, (page - 1) * 20)).fetchall()
                    else:
                        kinds = {'maintenance': ['点检', '保养', '维修', '故障'], 'documents': ['文档'], 'spares': ['备件'], 'work-orders': ['生产任务']}.get(kind)
                        if kinds is None:
                            raise ValueError('详情类型无效')
                        total = conn.execute('SELECT count(*) AS n FROM equipment_entries WHERE equipment_id=%s AND kind=ANY(%s)', (identifier, kinds)).fetchone()['n']
                        items = conn.execute('''SELECT r.*,i.item_code,i.item_name,w.work_order_number,w.status AS work_order_status
                          FROM equipment_entries r LEFT JOIN inventory_items i USING(item_id) LEFT JOIN production_work_orders w USING(work_order_id)
                          WHERE r.equipment_id=%s AND r.kind=ANY(%s) ORDER BY r.created_at DESC,r.entry_id LIMIT 20 OFFSET %s''', (identifier, kinds, (page - 1) * 20)).fetchall()
                    return {'items': items, 'total': total, 'page': page, 'children': children}
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)))
        except (ValueError, psycopg.Error) as exc:
            return error_response(exc)

    @mcp.custom_route('/api/equipment/references', methods=['GET'])
    async def references(request):
        def read():
            with get_connection() as conn:
                return {'items': conn.execute("SELECT item_id,item_code,item_name FROM inventory_items WHERE is_active ORDER BY item_code").fetchall(),
                        'work_orders': conn.execute("SELECT work_order_id,work_order_number,product,status FROM production_work_orders WHERE status NOT IN ('已完工','已取消') ORDER BY created_at DESC").fetchall()}
        try:
            return JSONResponse(to_jsonable_python(await run_in_threadpool(read)))
        except psycopg.Error as exc:
            return error_response(exc)

    @mcp.custom_route('/api/equipment/export', methods=['GET'])
    async def export(request):
        def read():
            where, values = equipment_filters(request.query_params, request.state.user['user_id'])
            with get_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                paths = {str(r['location_id']): r['path'] for r in location_paths(conn.execute('SELECT * FROM equipment_locations').fetchall())}
                rows = conn.execute('SELECT ' + COLUMNS + SOURCE + where + ' ORDER BY e.equipment_code', values).fetchall()
                output = io.StringIO(); writer = csv.writer(output)
                writer.writerow(['设备编码', *CSV_FIELDS, '管理状态', '验收日期', '投用日期'])
                for r in rows:
                    p = r['profile']
                    writer.writerow([csv_cell(v) for v in [r['equipment_code'], r['name'], r['category_name'], paths[str(r['location_id'])], r['department'], r['owner_username'] or '', r['criticality'], p.get('model', ''), p.get('manufacturer', ''), p.get('serial_number', ''), p.get('installed_at', ''), r['management_status'], p.get('accepted_on', ''), p.get('commissioned_on', '')]])
                return '\ufeff' + output.getvalue()
        try:
            return Response(await run_in_threadpool(read), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename="equipment.csv"'})
        except (ValueError, psycopg.Error) as exc:
            return error_response(exc)

    @mcp.custom_route('/api/equipment/import', methods=['POST'])
    async def import_csv(request):
        try:
            body = await request.json()
            if not isinstance(body, dict) or not isinstance(body.get('csv'), str) or len(body['csv'].encode('utf-8')) > 1024 * 1024:
                raise ValueError('请上传不超过1MB的UTF-8 CSV文件')
            if not isinstance(body.get('request_id'), str):
                raise ValueError('导入请求标识缺失，请重新选择文件')
            request_id = UUID(body['request_id'])
            commit = body.get('commit', False)
            if not isinstance(commit, bool):
                raise ValueError('导入确认字段无效')
            def run():
                with get_connection() as conn:
                    opts = options(conn)
                    categories = {r['name']: r for r in opts['categories'] if r['is_active']}
                    locations = {r['path']: r for r in opts['locations'] if r['effective_active']}
                    owners = {r['username']: r for r in opts['owners'] if r['is_active']}
                    reader = csv.DictReader(io.StringIO(body['csv'].lstrip('\ufeff')), strict=True)
                    if reader.fieldnames != CSV_FIELDS:
                        raise ValueError('CSV表头与模板不一致，请下载模板；导出文件不能直接用作新增导入')
                    preview, valid, seen = [], [], set()
                    for index, row in enumerate(reader, 1):
                        if index > 500:
                            raise ValueError('每次最多导入500台设备')
                        try:
                            if None in row or any(v is None for v in row.values()):
                                raise ValueError('列数与模板不一致')
                            row = {k: v.strip() for k, v in row.items()}
                            category = categories.get(row['设备分类']); location = locations.get(row['组织位置'])
                            owner = owners.get(row['负责人账号'])
                            if not category or not location or (row['负责人账号'] and not owner):
                                raise ValueError('分类、完整组织路径或负责人账号不存在/已停用')
                            signature = (row['设备名称'], row['组织位置'], row['出厂编号'])
                            if signature in seen:
                                raise ValueError('文件内出现相同名称、位置和出厂编号，请核对重复行')
                            seen.add(signature)
                            model = Equipment(request_id=uuid5(request_id, str(index)), name=row['设备名称'], category_id=category['category_id'], location_id=location['location_id'], department=row['责任部门'], owner_id=owner['user_id'] if owner else None, criticality=row['关键等级'] or '一般', profile=Profile(model=row['规格型号'], manufacturer=row['制造商'], serial_number=row['出厂编号'], installed_at=row['安装位置']))
                            valid.append(model.model_dump(mode='json'))
                            preview.append({'row': index + 1, 'name': model.name, 'location': row['组织位置'], 'error': ''})
                        except (ValueError, ValidationError) as exc:
                            preview.append({'row': index + 1, 'name': row.get('设备名称', ''), 'location': row.get('组织位置', ''), 'error': str(exc)[:400]})
                    if not preview:
                        raise ValueError('文件没有设备数据')
                    errors = sum(bool(r['error']) for r in preview)
                    if commit and not errors:
                        for payload in valid:
                            write(conn, Write(action='create', reason='CSV批量建档', payload=payload), request.state.user)
                    return {'rows': preview, 'errors': errors, 'total': len(preview), 'committed': bool(commit and not errors)}
            return JSONResponse(to_jsonable_python(await run_in_threadpool(run)))
        except (ValueError, psycopg.Error, csv.Error) as exc:
            return error_response(exc if not isinstance(exc, csv.Error) else ValueError('CSV格式错误，请检查引号和换行'))
