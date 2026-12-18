const { PGlite } = require(process.env.PGLITE_MODULE || '@electric-sql/pglite');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const assert = require('node:assert/strict');
const test = require('node:test');

test('database assigns unique order numbers without truncating or reusing rolled-back numbers', async () => {
  const db = new PGlite();
  try {
    await db.exec('CREATE ROLE mcp_writer; CREATE TABLE public.orders(order_id VARCHAR(50) PRIMARY KEY); GRANT INSERT,SELECT ON public.orders TO mcp_writer;');
    const migration = readFileSync(resolve(__dirname, '../migrations/009_order_numbers.sql'), 'utf8');
    await db.exec(migration);
    const day = (await db.query("SELECT to_char(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai','YYYYMMDD') AS day")).rows[0].day;
    await db.exec('SET ROLE mcp_writer');
    const create = async () => (await db.query('INSERT INTO public.orders DEFAULT VALUES RETURNING order_id')).rows[0].order_id;
    const numbers = await Promise.all(Array.from({ length: 40 }, create));
    assert.equal(new Set(numbers).size, 40);
    assert(numbers.every(id => new RegExp('^' + day + '-[0-9]{6,}$').test(id)));
    await db.exec('BEGIN');
    const rolledBack = await create();
    await db.exec('ROLLBACK');
    assert.notEqual(await create(), rolledBack);
    await db.exec('RESET ROLE');
    await db.query("SELECT setval('public.order_number_seq',999999,true)");
    await db.exec(migration); // Applying the default again must not reset the sequence.
    await db.exec('SET ROLE mcp_writer');
    assert.equal(await create(), day + '-1000000');
  } finally {
    await db.close();
  }
});
