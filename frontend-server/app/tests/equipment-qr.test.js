import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { equipmentQr, qrPath } from '../src/views/equipment/equipmentQr.js'

// Independent reference matrices: ReportLab QRCode(version=6, level=L),
// QR8bitByte, makeImpl(False, 0). These test encoding, not just SVG shape.
const references = [
  ['EQ-00000001', '8728adf75c4044ce49decc9e9770574b22c0f9f5165b3f7293d147bb3280fd5a'],
  ['http://localhost:5173/#/equipment/assets?equipment=12345678-1234-1234-1234-123456789012', 'f25184ea39aa21eea076aaecdbc3614ef0f8c2dc2c03f9e8c034d86b6236d26c'],
  ['x'.repeat(134), 'fcf6199d8b88b33dd28c873089c04a9a165e4d759a090faed11746b70110779b'],
]
for (const [text, hash] of references) test(`equipment QR matches independent encoder (${text.length} bytes)`, () => {
  const matrix = equipmentQr(text)
  const bits = matrix.flat().map(value => value ? '1' : '0').join('')
  assert.equal(createHash('sha256').update(bits).digest('hex'), hash)
  assert(qrPath(matrix).startsWith('M4,4')) // 4-module quiet zone
})
test('QR limits UTF-8 byte capacity explicitly', () => {
  assert.throws(() => equipmentQr('x'.repeat(135)), /长度限制/)
  assert.throws(() => equipmentQr('设'.repeat(45)), /长度限制/)
})
