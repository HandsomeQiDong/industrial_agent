export function executionId(){
  if (typeof globalThis.crypto.randomUUID === 'function') return globalThis.crypto.randomUUID()
  const b=globalThis.crypto.getRandomValues(new Uint8Array(16))
  b[6]=(b[6]&15)|64
  b[8]=(b[8]&63)|128
  return [...b].map((n,i)=>([4,6,8,10].includes(i)?'-':'')+n.toString(16).padStart(2,'0')).join('')
}
