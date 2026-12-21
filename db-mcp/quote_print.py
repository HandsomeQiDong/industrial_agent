"""One A4 vector template for preview, print and download. Coordinates in points."""
from decimal import Decimal

INK = '0.10 0.16 0.21'
TEAL = '0.03 0.43 0.39'
MUTED = '0.30 0.37 0.43'
WIDTHS = (19, 105, 32, 45, 53, 38, 55, 35, 46, 55, 46)
HEAD = ('序', '产品 / 型号规格', '单位', '数量', '未税单价', '折扣率 %', '未税金额', '税率 %', '税额', '含税金额', '行备注')


def wrap(value, width, size):
    lines = []
    for paragraph in str(value).replace('\r','').split('\n'):
        line, used = '', 0
        for ch in paragraph:
            advance = size * (0.56 if ' ' <= ch <= '~' else 1)
            if used + advance > width and line:
                lines.append(line)
                line, used = '', 0
            line += ch
            used += advance
        lines.append(line)
    return lines


def number(v):
    return '—' if v is None else format(Decimal(v).normalize(), 'f')


def render_pdf(doc):
    pages = []
    y = 0

    def write(x, baseline, value, size=9, color=INK):
        encoded = str(value).encode('utf-16-be').hex()
        pages[-1].append(f'BT {color} rg /F1 {size} Tf {x} {baseline} Td <{encoded}> Tj ET')

    def rect(x, bottom, width, height, color):
        pages[-1].append(f'{color} rg {x} {bottom} {width} {height} re f')

    def page(table=False):
        nonlocal y
        pages.append([])
        y = 802
        for line in wrap(doc['quote_company_name'],385,12):
            write(33,y,line,12,TEAL)
            y -= 15
        write(430,802,doc['quote_no'],10)
        rect(33,y,529,1.4,TEAL)
        y -= 25
        if table:
            header()

    def header():
        nonlocal y
        rect(33,y-8,529,23,'0.89 0.94 0.94')
        x = 33
        for label,width in zip(HEAD,WIDTHS):
            write(x+3,y,label,7,TEAL)
            x += width
        y -= 20

    def paragraph(value,size=10,color=INK):
        nonlocal y
        for line in wrap(value,525,size):
            if y < 65:
                page()
            write(34,y,line,size,color)
            y -= size+5

    page()
    paragraph(doc['title'],17)
    paragraph(f"报价日期  {doc['quote_date']}        有效期至  {doc['valid_until']}        币种  CNY",9,MUTED)
    paragraph('客户  '+(doc['customer_name'] or '—'))
    paragraph("联系人  "+(doc['contact_name'] or '—')+"        电话  "+(doc['contact_phone'] or '—'))
    y -= 14
    header()
    for n,r in enumerate(doc['items'],1):
        cells = [n,r['product_name']+('\n'+r['model_spec'] if r['model_spec'] else ''),r['unit'],
                 number(r['quantity']), '—' if r['unit_price'] is None else f"{Decimal(r['unit_price']):.4f}",
                 number(r['discount_rate']),r['net_amount'],number(r['tax_rate']),r['tax_amount'],
                 r['gross_amount'],r['line_remark']]
        lines = [wrap(v,w-6,8) for v,w in zip(cells,WIDTHS)]
        count = max(map(len,lines))
        if y-count*11-10 < 55 and count<=56:
            page(True)
        for i in range(count):
            if y<60:
                page(True)
            x = 33
            for col,width in zip(lines,WIDTHS):
                if i<len(col):
                    write(x+3,y,col[i],8)
                x += width
            y -= 11
        rect(33,y+3,529,0.5,'0.80 0.84 0.85')
        y -= 10
    if y<150:
        page()
    rect(33,y-48,529,61,'0.95 0.97 0.97')
    write(40,y-3,f"未税合计  {doc['net_total']}      税额合计  {doc['tax_total']}      运费 / 其他费用（含税）  {doc['freight_amount']}",9)
    write(40,y-21,'含税总额（CNY）  '+str(doc['gross_total']),11,TEAL)
    write(40,y-39,'人民币大写  '+doc['amount_in_words'])
    y -= 72
    for k,label in [('payment_terms','付款条件'),('delivery_place','交货地点'),('delivery_period','交货周期'),
                    ('warranty','质保期'),('quote_note','报价说明')]:
        paragraph(label+'    '+(doc[k] or '—'),9)
    if y<130:
        page()
    y -= 18
    paragraph('报价人    '+doc['sales_owner'])
    if y<105:
        page()
    write(34,y,'报价方签章    ____________________',9,MUTED)
    write(320,y,'客户签章    ____________________',9,MUTED)
    for i,commands in enumerate(pages,1):
        if doc['status'] in ('VOID','DRAFT'):
            mark='已作废' if doc['status']=='VOID' else '草稿预览'
            commands.insert(0,'BT 0.92 0.88 0.87 rg /F1 64 Tf 0.866 0.5 -0.5 0.866 180 350 Tm <'+mark.encode('utf-16-be').hex()+'> Tj ET')
        commands.append(f'BT {MUTED} rg /F1 9 Tf 510 30 Td <'+f'{i} / {len(pages)}'.encode('utf-16-be').hex()+'> Tj ET')
    return assemble(pages)


def assemble(pages):
    objects = ['<< /Type /Catalog /Pages 2 0 R >>','',
        '<< /Type /Font /Subtype /Type0 /BaseFont /STSong-Light /Encoding /UniGB-UCS2-H /DescendantFonts [4 0 R] >>',
        '<< /Type /Font /Subtype /CIDFontType0 /BaseFont /STSong-Light /CIDSystemInfo << /Registry (Adobe) /Ordering (GB1) /Supplement 4 >> '
        '/FontDescriptor 5 0 R /DW 1000 /W [1 95 550] >>',
        '<< /Type /FontDescriptor /FontName /STSong-Light /Flags 6 /FontBBox [-25 -254 1000 880] '
        '/ItalicAngle 0 /Ascent 880 /Descent -120 /CapHeight 880 /StemV 80 >>']
    refs = []
    for commands in pages:
        content = '\n'.join(commands)
        refs.append(f'{len(objects)+1} 0 R')
        objects.extend(['<< /Type /Page /MediaBox [0 0 595 842] /Parent 2 0 R /Resources << /Font << /F1 3 0 R >> >> /Contents '+str(len(objects)+2)+' 0 R >>',
            f'<< /Length {len(content)} >>\nstream\n{content}\nendstream'])
    objects[1]=f"<< /Type /Pages /Count {len(refs)} /Kids [{' '.join(refs)}] >>"
    output=bytearray(b'%PDF-1.4\n')
    index=['0000000000 65535 f ']
    for n,obj in enumerate(objects,1):
        index.append(f'{len(output):010} 00000 n ')
        output.extend(f'{n} 0 obj\n{obj}\nendobj\n'.encode())
    offset=len(output)
    output.extend((f'xref\n0 {len(index)}\n'+'\n'.join(index)+f'\ntrailer\n<< /Root 1 0 R /Size {len(index)} >>\nstartxref\n{offset}\n%%EOF').encode())
    return bytes(output)
