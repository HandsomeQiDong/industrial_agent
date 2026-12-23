import axios from 'axios'
import { salesLiteWriteHeaders } from '../utils/salesLite.js'

// Keep CSRF, session recovery and reservation tokens on the application's Axios instance.
function write(method, url) {
  return (body, config = {}) => axios[method](url, body, {
    timeout: 20000,
    ...config,
    headers: salesLiteWriteHeaders(config.headers)
  })
}

export const createLightCustomer = write('post', '/api/customers')
export const updateLightCustomer = write('put', '/api/customers')
export const createLightQuote = write('post', '/api/quotations')
export const updateLightQuote = write('put', '/api/quotations')
export const lightQuoteAction = write('patch', '/api/quotations')
export const createLightOrder = write('post', '/api/sales-orders')
export const updateLightOrder = write('put', '/api/sales-orders')

const follow = write('post', '/api/sales-flow')
export const addLightFollowup = (body, config) => follow({ ...body, op: 'follow' }, config)
