"""Request-scoped workbench rules. Authentication and team access stay upstream."""

HEADER = 'X-Sales-Lite'
CUSTOMER_FIELDS = {
    'customer_id', 'version', 'customer_name', 'contact_name', 'phone', 'email',
    'address', 'shipping_address', 'payment_terms', 'remark',
}


def enabled(request):
    return request.headers.get(HEADER) == '1'


def configure(connection, enabled):
    if enabled:
        # Local to this transaction, including its deferred credit triggers.
        connection.execute("SELECT set_config('app.sales_lite','1',true)")


def guard_edit(body, header, previous, status):
    """Compare typed inputs to locked rows, including membership and order of lines."""
    planned = status != '待排产'
    if not planned and not header['source_quotation_id']:
        return
    message = '排产后仅可修改备注' if planned else '报价转单仅可修改交期、送货地址和备注'
    if [line.line_id for line in body.items] != list(previous):
        raise ValueError(message)
    fixed = {'payment_terms', 'shipping_fee'}
    if planned:
        fixed.add('delivery_address')
    if any(getattr(body, key) != header[key] for key in fixed):
        raise ValueError(message)
    allowed = {'line_id', 'remark', 'status', 'actual_delivery_date'}
    if not planned:
        allowed.update(('due_date', 'estimated_delivery_date'))
    for line in body.items:
        prior = previous[line.line_id]
        if any(getattr(body, key) != prior[key] for key in ('order_date', 'customer_id', 'owner_name')):
            raise ValueError(message)
        for key, value in line.model_dump(exclude=allowed).items():
            column = 'unit_price' if header['pricing_mode'] == 'legacy' and key == 'line_unit_price' else key
            if prior[column] != value:
                raise ValueError(message)


def guard_fulfillment(line, prior):
    # A GET response can be sent back unchanged. Never store the derived stage.
    status = prior['fulfillment_status'] if prior else '待生产'
    actual = prior['fulfilled_on'] if prior else None
    if (('status' in line.model_fields_set and line.status != status)
            or ('actual_delivery_date' in line.model_fields_set and line.actual_delivery_date != actual)):
        raise ValueError('订单状态和签收日期由履约记录自动更新')


def check_bom(conn, line, customer_id):
    ready = conn.execute(
        'SELECT manufacture, bom FROM auth.sales_ready(%s,%s,%s,%s,%s)',
        (line.product_id, line.product, line.product_model, line.unit, customer_id),
    ).fetchone()
    if ready['manufacture'] and not ready['bom']:
        raise ValueError('自产产品缺少可用 BOM，请联系生产部门维护后再下单')
