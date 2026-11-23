// Shapes returned by P1's API (api/db.py on youssef/whatsapp-intake).
//
// TEMPORARY: the API endpoints return plain `dict`s, so the OpenAPI schema does not describe their
// responses and `npm run gen:api` can't generate these. Once P1 adds `response_model`s, delete this
// file and use `components['schemas']` from `schema.d.ts` instead.

import type { components } from './schema'

/** Mirrors OrderStatus in contracts/models.py. */
export type OrderStatus =
  'draft' | 'needs_review' | 'quote_sent' | 'confirmed' | 'rejected' | 'no_reply' | 'exported'

export interface Customer {
  id: string
  name: string
  phone: string
  outlets: string[]
  language: string
  delivery_days: string[]
}

export interface Product {
  sku: string
  name_fr: string
  name_en: string
  aliases: string[]
  unit: string
  pack_size: number | null
  conversions: Record<string, number>
  variable_weight: boolean
  price: number | null
  supplier_id: string | null
  shelf_life_days: number | null
}

export interface OrderLine {
  id: number
  order_id: string
  sku: string | null
  raw_text: string
  quantity: number | null
  unit: string | null
  notes: string | null
  confidence: number
  flags: string[]
}

export interface Order {
  id: string
  customer_id: string
  outlet: string | null
  delivery_date: string | null
  status: OrderStatus
  quote_version: number
  confidence: number | null
  source_message_ids: string[]
  review_reasons: string[]
  created_at: string
  updated_at: string
  lines: OrderLine[]
}

export type ProcessingStatus = 'pending' | 'done' | 'retrying' | 'failed' | 'waiting_stt'

export interface Message {
  id: string
  direction: 'in' | 'out'
  source: 'meta' | 'simulator'
  channel: string
  phone: string
  customer_id: string | null
  profile_name: string
  received_at: string
  type: 'text' | 'audio' | 'image' | 'other'
  text: string | null
  media_url: string | null
  media_mime: string | null
  transcript: string | null
  language: string | null
  processing_status: ProcessingStatus | null
  processing_error: string | null
  attempts: number | null
}

export interface Alerts {
  unprocessed_messages: Message[]
  messages_being_retried: Message[]
  orders_to_review: Order[]
}

/** Request body of PUT /api/orders/{id}/lines – generated from the OpenAPI schema. */
export type LineIn = components['schemas']['LineIn']
