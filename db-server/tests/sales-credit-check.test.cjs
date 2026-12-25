const { PGlite } = require(process.env.PGLITE_MODULE || '@electric-sql/pglite')
const { readFileSync, readdirSync } = require('node:fs')
const { resolve } = require('node:path')
const assert = require('node:assert/strict')
const test = require('node:test')

test('信用校验不能通过旧工作台标记绕过', async () => {
  const db = new PGlite()
  const file = name => readFileSync(resolve(__dirname, '..', name), 'utf8')
  try {
    await db.exec('CREATE ROLE mcp_writer; CREATE ROLE dsh_operator;')
    await db.exec(file('schema.sql'))
    await db.exec('GRANT SELECT, INSERT, UPDATE, DELETE ON orders, production_events, production_event_files TO mcp_writer, dsh_operator')
    const files = readdirSync(resolve(__dirname, '../migrations')).sort()
    for (const f of files.filter(f => /^\d{3}_.*\.sql$/.test(f) && parseInt(f) >= 4 && parseInt(f) <= 42)) {
      await db.exec(file('migrations/' + f))
    }
    await db.exec("SET ROLE mcp_writer; INSERT INTO customers(customer_name,credit_limit) VALUES('信用测试',1)")
    const insert = `INSERT INTO orders(customer_id,product,quantity,unit,order_date,due_date,pricing_mode,line_unit_price,tax_percent)
      SELECT customer_id,'订单',1,'台',current_date,current_date+10,'standard',120,13 FROM customers WHERE customer_name='信用测试'`
    await assert.rejects(db.exec(insert), /信用额度/)
    await assert.rejects(db.transaction(async tx => {
      await tx.exec("SET LOCAL app.sales_lite='1'")
      await tx.exec(insert)
    }), /信用额度/)
  } finally { await db.close() }
})
