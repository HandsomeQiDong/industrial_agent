// Use the linked customer's current data as a whole: cleared contact fields must
// stay empty instead of resurrecting an old phone/email from the snapshot.
export function quotationCustomer(quote) {
  const current = quote?.customer_current
  if (current?.customer_id && current.customer_id === quote?.customer_id) return current
  return quote?.customer_snapshot || {}
}
