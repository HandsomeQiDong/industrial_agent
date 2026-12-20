export function categoryTree(records) {
  const nodes = new Map(records.filter(c => !c.is_legacy).map(c => [c.category_id, {...c, children: []}]))
  const roots = []
  for (const row of nodes.values()) {
    const parent = nodes.get(row.parent_id)
    if (parent) parent.children.push(row)
    else roots.push(row)
  }
  return roots
}

export function categorySelection(records, requested, remembered) {
  for (const id of [requested, remembered]) {
    if (id === 'unclassified' || records.some(row => row.category_id === id && !row.is_legacy)) return id
  }
  return records.find(c => !c.is_legacy && c.effective_active && !c.parent_id)?.category_id
    || records.find(c => !c.is_legacy && c.effective_active)?.category_id
    || records.find(c => !c.is_legacy)?.category_id || ''
}

export function categoryReferences(records, root) {
  const children = new Map()
  for (const row of records) {
    if (!children.has(row.parent_id)) children.set(row.parent_id, [])
    children.get(row.parent_id).push(row)
  }
  let products = 0, inventory = 0
  const stack = [root], seen = new Set()
  while (stack.length) {
    const row = stack.pop()
    if (seen.has(row.category_id)) continue
    seen.add(row.category_id)
    products += Number(row.product_count)
    inventory += Number(row.inventory_count)
    stack.push(...(children.get(row.category_id) || []))
  }
  return {products, inventory}
}
