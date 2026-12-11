const {PGlite}=require(process.env.PGLITE_MODULE || '@electric-sql/pglite');
const fs=require('node:fs'),assert=require('node:assert/strict');
require('node:test')('legacy migration preserves history and enforces new writes', async () => {
process.chdir(require('node:path').resolve(__dirname, '../..'));
const db=new PGlite();try{
await db.exec('CREATE ROLE mcp_reader; CREATE ROLE mcp_writer;');
for(const f of ['data-service/schema.sql','data-service/migrations/005_customers.sql','data-service/migrations/006_quotations.sql','data-service/migrations/007_order_workspace.sql'])await db.exec(fs.readFileSync(f,'utf8'));
await db.exec(`INSERT INTO customers(customer_id,customer_code,customer_name) VALUES
 ('11111111-1111-4111-8111-111111111111','A','唯一客户'),
 ('22222222-2222-4222-8222-222222222222','B','重名客户'),
 ('33333333-3333-4333-8333-333333333333','C','重名客户'),
 ('44444444-4444-4444-8444-444444444444','D','客户改名后');
INSERT INTO orders(order_id,customer,product,quantity,due_date,status) VALUES
 ('unique','唯一客户','产品',1,CURRENT_DATE+30,'待生产'),('ambiguous','重名客户','产品',1,CURRENT_DATE+30,'待生产'),
 ('missing','未建档客户','产品',1,CURRENT_DATE+30,'待生产'),('legacy-invalid','历史未知名称','产品',1,CURRENT_DATE+30,'历史自定义状态'),
 ('converted','成交时旧名','产品',1,CURRENT_DATE+30,'待生产');
INSERT INTO quotations(quotation_id,quotation_number,title,customer_id,customer_snapshot,seller_name,owner_name,quote_date,valid_until,delivery_date,status,converted_at)
 VALUES('55555555-5555-4555-8555-555555555555','OLD-QUOTE','旧报价','44444444-4444-4444-8444-444444444444','{"customer_name":"成交时旧名"}','企业','销售',CURRENT_DATE,CURRENT_DATE+30,CURRENT_DATE+30,'已接受',NOW());
INSERT INTO quotation_items(quotation_id,line_number,product,quantity,unit_price,generated_order_id) VALUES('55555555-5555-4555-8555-555555555555',1,'产品',1,10,'converted');`);
await db.exec(fs.readFileSync('data-service/migrations/008_business_integrity.sql','utf8'));
const rows=(await db.query('SELECT order_id,customer_id,customer,customer_snapshot,source_quotation_item_id,status FROM orders')).rows;
const get=id=>rows.find(r=>r.order_id===id);
assert.equal(get('unique').customer_id,'11111111-1111-4111-8111-111111111111');
assert.equal(get('ambiguous').customer_id,null);assert.equal(get('missing').customer_id,null);
assert.equal(get('converted').customer_id,'44444444-4444-4444-8444-444444444444');assert.equal(get('converted').customer_snapshot.customer_name,'成交时旧名');assert(get('converted').source_quotation_item_id);
assert.equal(get('legacy-invalid').status,'历史自定义状态');
await db.exec(`UPDATE orders SET customer_id='11111111-1111-4111-8111-111111111111' WHERE order_id='missing'`);
const linked=(await db.query("SELECT customer,customer_snapshot FROM orders WHERE order_id='missing'")).rows[0];
assert.equal(linked.customer,'唯一客户');assert.equal(linked.customer_snapshot.original_customer_name,'未建档客户');
await assert.rejects(db.exec(`UPDATE orders SET status='其他' WHERE order_id='unique'`));
await db.exec(`UPDATE orders SET status='待生产' WHERE order_id='legacy-invalid'`);
console.log('PASS: fresh/legacy migration; unique match, ambiguous/unmatched preservation, quote snapshot/source backfill, legacy anomalies preserved and correctable');
}finally{await db.close()}
});
