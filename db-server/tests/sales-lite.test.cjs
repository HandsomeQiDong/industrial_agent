const { PGlite } = require(process.env.PGLITE_MODULE || '@electric-sql/pglite')
const { readFileSync, readdirSync } = require('node:fs')
const { resolve } = require('node:path')
const assert = require('node:assert/strict')
const test = require('node:test')

test('light sales on an isolated schema through migration 041', async t => {
  const db = new PGlite()
  const file = name => readFileSync(resolve(__dirname, '..', name), 'utf8')
  const one = async (sql, args = []) => (await db.query(sql, args)).rows[0]
  try {
    await db.exec('CREATE ROLE mcp_writer; CREATE ROLE dsh_operator;')
    await db.exec(file('schema.sql'))
    await db.exec('GRANT SELECT, INSERT, UPDATE, DELETE ON orders, production_events, production_event_files TO mcp_writer, dsh_operator')
    const files = readdirSync(resolve(__dirname, '../migrations')).sort()
    for (const f of files.filter(f => /^\d{3}_.*\.sql$/.test(f) && parseInt(f) >= 4 && parseInt(f) <= 41)) {
      await db.exec(file('migrations/' + f))
    }
    await db.exec("SET ROLE mcp_writer; INSERT INTO customers(customer_name,credit_limit) VALUES('信用测试',1)")
    const { quotation_id: quote } = await one(`INSERT INTO quotations
      (title,customer_id,customer_snapshot,seller_name,owner_name,quote_date,valid_until,delivery_date,payment_terms,shipping_fee)
      SELECT '阀体报价', customer_id, to_jsonb(c), '供应商', '销售', current_date, current_date+30, current_date+30, '预付', 10
      FROM customers c WHERE customer_name='信用测试' RETURNING quotation_id`)
    await db.query(`INSERT INTO quotation_items(quotation_id,line_number,product,quantity,unit_price)
      VALUES($1,1,'阀体',2,120)`, [quote])
    for (const status of ['已报价', '已接受']) {
      await db.query('UPDATE quotations SET status=$1 WHERE quotation_id=$2', [status, quote])
    }
    const convert = () => one('SELECT public.convert_quotation_to_sales_order($1) AS id', [quote])
    await assert.rejects(convert, /信用额度/)
    const order = await db.transaction(async tx => {
      await tx.exec("SET LOCAL app.sales_lite='1'")
      return (await tx.query('SELECT public.convert_quotation_to_sales_order($1) AS id', [quote])).rows[0].id
    })
    const doc = () => one('SELECT * FROM auth.sales_documents WHERE order_id=$1', [order])
    await t.test('deferred credit check is restored on the same session', async () => {
      const insert = `INSERT INTO orders(customer_id,product,quantity,unit,order_date,due_date,pricing_mode,line_unit_price,tax_percent)
        SELECT customer_id,'直接订单',1,'台',current_date,current_date+10,'standard',120,13 FROM customers WHERE customer_name='信用测试'`
      await assert.rejects(db.exec(insert), /信用额度/)
      await db.transaction(async tx => {
        await tx.exec("SET LOCAL app.sales_lite='1'")
        await tx.exec(insert)
      })
      await assert.rejects(db.exec(insert), /信用额度/)
    })
    await t.test('delivery address and dates can change without modifying the accepted quotation', async () => {
      await db.query("UPDATE sales_order_headers SET delivery_address='二号仓' WHERE order_id=$1", [order])
      await db.query('UPDATE orders SET due_date=current_date+35 WHERE order_id=$1', [order])
      assert.equal((await doc()).delivery_address, '二号仓')
      assert.equal((await one('SELECT delivery_address FROM quotations WHERE quotation_id=$1', [quote])).delivery_address, '')
      for (const change of ["payment_terms='货到付款'", 'shipping_fee=20']) {
        await assert.rejects(db.query('UPDATE sales_order_headers SET '+change+' WHERE order_id=$1', [order]), /商务条款/)
      }
      for (const change of ['quantity=5','line_unit_price=90','discount_percent=10','tax_percent=13',"product='其他'","unit='套'"]) {
        await assert.rejects(db.query('UPDATE orders SET '+change+' WHERE order_id=$1', [order]), {code:'23514'})
      }
    })
    await t.test('only a confirmed plan advances the order', async () => {
      const {user_id} = await one("INSERT INTO auth.users(username,password_hash) VALUES('计划员','fixture') RETURNING user_id")
      const {bom_id} = await one(`INSERT INTO product_boms(product_code,product_name,components)
        VALUES('P1','阀体',jsonb_build_array(jsonb_build_object('line_id',gen_random_uuid(),
          'material_code','part','material_name','零件','quantity','2','unit','件'))) RETURNING bom_id`)
      for (const state of ['已审核', '已启用']) {
        await db.query('UPDATE product_boms SET status=$1 WHERE bom_id=$2', [state,bom_id])
      }
      const {plan_id} = await one(`INSERT INTO production_plans(order_id,bom_id,owner_id,quantity,start_date,finish_date)
        VALUES($1,$2,$3,2,current_date,current_date+20) RETURNING plan_id`, [order,bom_id,user_id])
      assert.equal((await doc()).status, '待排产')
      await db.query("UPDATE production_plans SET status='已确认' WHERE plan_id=$1", [plan_id])
      assert.equal((await doc()).status, '已排产')
    })
  } finally {
    await db.close()
  }
})
