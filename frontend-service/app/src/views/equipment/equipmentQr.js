// QR Model 2, version 6-L, byte mode, mask 0. Fixed size keeps printed labels
// predictable. Two 68-byte data blocks, each with 18 Reed-Solomon codewords.
export function equipmentQr(text) {
  const bytes = new TextEncoder().encode(text)
  if (bytes.length > 134) throw Error('设备地址超过二维码长度限制，请使用较短的系统访问域名。')
  const bits = []
  const put = (n, length) => { for (let i = length - 1; i >= 0; i--) bits.push((n >>> i) & 1) }
  put(4, 4); put(bytes.length, 8)
  for (const b of bytes) put(b, 8)
  put(0, Math.min(4, 1088 - bits.length))
  while (bits.length % 8) bits.push(0)
  const data = []
  for (let i = 0; i < bits.length; i += 8) data.push(bits.slice(i, i + 8).reduce((a, b) => a * 2 + b, 0))
  let pad = 0
  while (data.length < 136) data.push(pad++ % 2 ? 0x11 : 0xec)
  const mul = (a, b) => { let n = 0; for (; b; b >>>= 1) { if (b & 1) n ^= a; a <<= 1; if (a & 256) a ^= 0x11d } return n }
  let generator = [1], alpha = 1
  for (let i = 0; i < 18; i++) { const next = Array(generator.length + 1).fill(0); for (let j = 0; j < generator.length; j++) { next[j] ^= generator[j]; next[j + 1] ^= mul(generator[j], alpha) } generator = next; alpha = mul(alpha, 2) }
  const blocks = [data.slice(0, 68), data.slice(68)]
  const ecc = blocks.map(block => { const remainder = [...block, ...Array(18).fill(0)]; for (let i = 0; i < block.length; i++) { const factor = remainder[i]; for (let j = 0; j < generator.length; j++) remainder[i + j] ^= mul(generator[j], factor) } return remainder.slice(-18) })
  const codewords = []
  for (let i = 0; i < 68; i++) for (const b of blocks) codewords.push(b[i])
  for (let i = 0; i < 18; i++) for (const b of ecc) codewords.push(b[i])
  const size = 41, matrix = Array.from({ length: size }, () => Array(size).fill(null))
  const finder = (x, y) => { for (let dy = -1; dy <= 7; dy++) for (let dx = -1; dx <= 7; dx++) { const row = y + dy, col = x + dx; if (row < 0 || col < 0 || row >= size || col >= size) continue; matrix[row][col] = dx >= 0 && dx <= 6 && dy >= 0 && dy <= 6 && (dx === 0 || dx === 6 || dy === 0 || dy === 6 || (dx >= 2 && dx <= 4 && dy >= 2 && dy <= 4)) } }
  finder(0, 0); finder(size - 7, 0); finder(0, size - 7)
  for (let i = 8; i < size - 8; i++) { matrix[6][i] = i % 2 === 0; matrix[i][6] = i % 2 === 0 }
  for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) matrix[34 + dy][34 + dx] = Math.max(Math.abs(dx), Math.abs(dy)) !== 1
  // L correction level is binary 01; BCH(15,5) format information.
  let format = 8 << 10
  const degree = n => { let d = -1; while (n) { d++; n >>>= 1 } return d }
  while (degree(format) >= 10) format ^= 0x537 << (degree(format) - 10)
  format = ((8 << 10) | format) ^ 0x5412
  for (let i = 0; i < 15; i++) { const value = Boolean((format >>> i) & 1); matrix[i < 6 ? i : i < 8 ? i + 1 : size - 15 + i][8] = value; matrix[8][i < 8 ? size - i - 1 : i === 8 ? 7 : 14 - i] = value }
  matrix[size - 8][8] = true
  let index = 0, up = true
  for (let right = size - 1; right > 0; right -= 2) { if (right === 6) right--; for (let y = 0; y < size; y++) { const row = up ? size - y - 1 : y; for (let offset = 0; offset < 2; offset++) { const col = right - offset; if (matrix[row][col] !== null) continue; const bit = index < codewords.length * 8 ? (codewords[index >>> 3] >>> (7 - index % 8)) & 1 : 0; matrix[row][col] = Boolean(bit ^ ((row + col) % 2 === 0 ? 1 : 0)); index++ } } up = !up }
  return matrix
}

export function qrPath(matrix) {
  return matrix.flatMap((row, y) => row.flatMap((dark, x) => dark ? [`M${x + 4},${y + 4}h1v1h-1z`] : [])).join('')
}
