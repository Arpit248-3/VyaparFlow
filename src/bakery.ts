export type Product = {
  sku: string; name: string; price_paise: number; available_units: number | null
  ingredients: { name: string; amount: number; unit: string }[]
  category?: string; description?: string; lead_time_hours?: number; prep_notes?: string
  variants?: { label: string; price_paise: number }[]
  allergen_matrix?: {
    eggless_recipe?: boolean
    verified_from_recipe?: string[]
    owner_confirmation_required?: string[]
  }
  customization_options?: string[]
  active?: boolean
  bottleneck_ingredients?: string[]
}
export type CatalogueSummary = {
  active_skus: number
  total_skus: number
  makeable_now: number
  low_or_blocked_skus: number
  average_price_paise: number
}
export type CatalogueDetails = {
  sku: string; name: string; price_paise: number; category: string; description: string
  lead_time_hours: number; prep_notes: string
  variants: { label: string; price_paise: number }[]
  customization_options: string[]; active: boolean
  max_makeable_units: number | null; bottleneck_ingredients: string[]
  bom: {
    ingredient: string; required_per_unit: number; unit: string
    available: number; reserved: number; on_hand: number; consumed_total: number
    max_units_from_ingredient: number; low_stock: boolean; is_bottleneck: boolean
  }[]
  unit_ingredient_cost_paise: number | null
  allergen_matrix: {
    eggless_recipe?: boolean
    verified_from_recipe?: string[]
    owner_confirmation_required?: string[]
  }
  order_history: {
    confirmed_orders_count: number; total_units_sold: number
    revenue_paise: number; last_ordered_at: string | null
  }
}
export type CustomerProfile = {
  id: string; name: string; phone_normalized: string | null; external_id?: string | null
  dietary_notes: string; allergen_notes: string
  orders_count: number; active_orders_count: number
  lifetime_spend_paise: number; outstanding_paise: number; persisted_profile: boolean
}
export type Item = { sku: string; quantity: number; product: string; unit_paise: number }
export type Thread = {
  id: string; customer: string; waiting: boolean
  messages: { id: string; source: string; status: string; intent: string; question: string | null; created_at: string }[]
}
export type Details = { sku: string | null; quantity: number | null; pickup: string | null; notes: string }
export type GuardianFlag = {
  code: string
  severity: 'block' | 'warn' | 'info'
  message: string
}
export type MatchedOrderSummary = {
  id: string; customer: string; product: string; quantity: number; pickup: string; notes: string
  total_paise: number; status: Order['status']; revision: number; items: Item[]
  verified_paise: number; refunded_paise: number; outstanding_paise: number; refund_due_paise: number
}
export type AiDiagnostic = {
  status: string; provider: string; detail: string
}
export type Draft = Details & {
  id: string; customer: string; source: string; mode: 'manual' | 'ai'; version: number; total_paise: number | null
  thread_id: string; intent: string; items: Item[]; question: string | null; duplicate: boolean
  clarification_required?: boolean; clarification_code?: string | null
  guardian_flags?: GuardianFlag[]
  reply_draft?: string | null
  claim_amount_paise?: number | null
  claim_candidates?: MatchedOrderSummary[]
  matched_order?: MatchedOrderSummary | null
  enquiry_kind?: string | null
  multi_intent?: boolean
  secondary_intents?: string[]
  no_op?: boolean
  ai_diagnostic?: AiDiagnostic | null
  target_id: string | null; base_revision: number | null
  capacity: { used: number; requested: number; current: number; limit: number; blocked: boolean } | null
  evidence: Record<string, { quote?: string; owner_edit?: boolean; revision?: number }>
  stock: { ingredients: { ingredient: string; unit: string; before: number; after: number; shortage: number; available: number }[]
    alternatives: { sku: string; quantity: number }[] } | null
}
export type Order = {
  id: string; customer: string; product: string; quantity: number; pickup: string; notes: string; total_paise: number
  thread_id: string; revision: number; items: Item[]
  status: 'confirmed' | 'preparing' | 'cancelled' | 'ready' | 'fulfilled'
  account: {
    verified_paise: number; refunded_paise: number; refund_due_paise: number; outstanding_paise: number
    claims: {
      id: string; reference: string; amount_paise: number; status: string
      provider?: string; payment_status?: string; verification_method?: string
      razorpay_order_id?: string | null; razorpay_payment_id?: string | null
      razorpay_payment_link_id?: string | null; razorpay_payment_link_url?: string | null
    }[]
  }
}
export type Day = {
  due_order_ids: string[]
  date: string; due_paise: number; verified_paise: number; outstanding_paise: number
  refunded_paise: number; refund_due_paise: number
  verified_by_provider?: Record<string, number>
  order_counts: Partial<Record<Order['status'], number>>
  consumed: { ingredient: string; unit: string; amount: number }[]
  tasks: { customer?: string; reason: string; amount_paise?: number; order_id?: string; message_id?: string }[]
}
export type SpeechStatusItem = {
  key: string; label: string; status: string; detail: string
}
export type Bakery = {
  pickup_limit: number; minimum_notice: number; speech_provider: string | null
  speech_status?: SpeechStatusItem[]
  catalogue_summary?: CatalogueSummary
  pickup_load: Record<string, number>
  day: Day
  catalogue: Product[]; drafts: Draft[]; orders: Order[]; threads: Thread[]
  stock: { name: string; unit: string; on_hand: number; reserved: number; available: number; low_stock: boolean }[]
  history: { kind: string; order_id: string | null; at: string; outcome: {
    customer?: string; name?: string; thread_id?: string; note?: string; revision?: number
    pickup?: string; items?: Item[]; notes?: string
  } }[]
}

export function money(paise: number, locale = 'en-IN') {
  return (paise / 100).toLocaleString(locale, { style: 'currency', currency: 'INR', minimumFractionDigits: 0 })
}

export class UnconfirmedWrite extends Error {
  constructor() {
    super('Could not confirm the result. Reload and check Orders and Mock payments before trying again.')
  }
}

export async function request<T>(path: string, data?: object, method = 'POST'): Promise<T> {
  const body = data ? JSON.stringify(data) : undefined
  const replayable = method === 'POST' && data && (
    'request_key' in data || ('action' in data && data.action === 'approve' && path.startsWith('/proposals/'))
  )
  const send = () => fetch('/api' + path, {
    method: data ? method : 'GET',
    headers: { 'Content-Type': 'application/json', 'X-VyaparFlow': '1' },
    body,
    signal: AbortSignal.timeout(25000),
  })
  const read = async () => {
    const response = await send()
    if (replayable && response.status >= 500) throw new UnconfirmedWrite()
    return { response, result: await response.json() }
  }
  let reply
  try {
    reply = await read()
  } catch (error) {
    if (!replayable) throw error
    // Reuse the exact decision version or operation key, even after a timeout.
    try {
      reply = await read()
    } catch {
      throw new UnconfirmedWrite()
    }
    if (!reply.response.ok) throw new UnconfirmedWrite()
  }
  const { response, result } = reply
  if (!response.ok) throw new Error(result.detail || 'Please try again.')
  return result
}

export async function loadBakery(): Promise<Bakery | null> {
  const response = await fetch('/api/bakery', { cache: 'no-store', signal: AbortSignal.timeout(8000) })
  if (response.status === 401) return null
  if (!response.ok) throw new Error('Could not load your bakery.')
  return response.json()
}
