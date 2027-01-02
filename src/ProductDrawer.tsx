import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AlertTriangle, CheckCircle2, Clock3, Edit3, Package, ShoppingCart, X } from 'lucide-react'
import { request, type CatalogueDetails, type Product } from './bakery'
import { useMoney, useText } from './language'

const images = import.meta.glob<string>('./products/*.webp', { eager: true, query: '?url', import: 'default' })

export function ProductPhoto({ product }: { product: Pick<Product, 'sku' | 'name'> }) {
  const [failed, setFailed] = useState(false)
  const path = images['./products/' + (product.sku === 'cake-15' ? 'cake-1' : product.sku) + '.webp']
  return path && !failed
    ? <img src={path} alt={product.name} loading="lazy" width={276} height={276} onError={() => setFailed(true)} />
    : <div className="photo-fallback">{product.name}</div>
}

export function ProductDrawer({
  product,
  busy,
  onClose,
  onStartOrder,
  onAdjustStock,
  onSaved,
}: {
  product: Product
  busy: boolean
  onClose: () => void
  onStartOrder: (product: Product) => void
  onAdjustStock: (ingredient?: string) => void
  onSaved: () => Promise<void>
}) {
  const t = useText()
  const money = useMoney()
  const dialog = useRef<HTMLDialogElement>(null)
  const [details, setDetails] = useState<CatalogueDetails | null>(null)
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const [name, setName] = useState(product.name)
  const [priceInr, setPriceInr] = useState(String(product.price_paise / 100))
  const [category, setCategory] = useState(product.category ?? 'Cakes')
  const [leadHours, setLeadHours] = useState(String(product.lead_time_hours ?? ''))
  const [description, setDescription] = useState(product.description ?? '')
  const [prepNotes, setPrepNotes] = useState(product.prep_notes ?? '')
  const [activeFlag, setActiveFlag] = useState(product.active !== false)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    fetch(`/api/catalogue/${encodeURIComponent(product.sku)}/details`, { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : Promise.reject(new Error('Could not load product details'))))
      .then((data: CatalogueDetails) => {
        if (!active) return
        setDetails(data)
        setName(data.name)
        setPriceInr(String(data.price_paise / 100))
        setCategory(data.category)
        setLeadHours(String(data.lead_time_hours))
        setDescription(data.description)
        setPrepNotes(data.prep_notes)
        setActiveFlag(data.active)
      })
      .catch(err => {
        if (active) setError(err instanceof Error ? err.message : 'Failed to load details.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [product.sku])

  useEffect(() => {
    const element = dialog.current!
    element.showModal()
    return () => element.close()
  }, [])

  async function saveEdit(event: React.FormEvent) {
    event.preventDefault()
    setError('')
    setSaving(true)
    try {
      const pricePaise = Math.round(Number(priceInr) * 100)
      if (!Number.isFinite(pricePaise) || pricePaise < 100) {
        throw new Error('Price must be at least ₹1.')
      }
      const updated = await request<CatalogueDetails>(
        `/catalogue/${encodeURIComponent(product.sku)}`,
        {
          name: name.trim(),
          price_paise: pricePaise,
          category: category.trim(),
          lead_time_hours: Math.max(0, Math.round(Number(leadHours) || 0)),
          description: description.trim(),
          prep_notes: prepNotes.trim(),
          active: activeFlag,
        },
        'PATCH',
      )
      setDetails(updated)
      await onSaved()
      setEditing(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save catalogue item.')
    } finally {
      setSaving(false)
    }
  }

  const maxUnits = details?.max_makeable_units ?? product.available_units
  const allergenVerified = details?.allergen_matrix.verified_from_recipe ?? []
  const allergenOwner = details?.allergen_matrix.owner_confirmation_required ?? []
  const currentTitle = details?.name ?? product.name

  return createPortal(<div className="modal-backdrop drawer-backdrop-modal" role="presentation"
    onClick={e => { if (e.target === e.currentTarget && !saving) onClose() }}>
    <dialog ref={dialog} className="modal-dialog product-drawer" aria-labelledby="product-heading"
      onClick={event => {
        const box = event.currentTarget.getBoundingClientRect()
        if (!saving && (event.clientX < box.left || event.clientX > box.right ||
          event.clientY < box.top || event.clientY > box.bottom)) onClose()
      }}
      onCancel={event => {
        event.preventDefault()
        if (!saving) onClose()
      }}>
      <div className="drawer-header">
        <div>
          <div className="drawer-pills">
            <span className="order-state">{details?.category ?? product.category ?? 'Bakery'}</span>
            <span className="order-state" data-stage={(maxUnits ?? 0) > 0 ? 'fulfilled' : 'preparing'}>
              {maxUnits === null ? t('Availability needs review') : maxUnits > 0
                ? `${maxUnits} ${t('units possible')}` : t('Out of stock')}
            </span>
            <span className="hint">SKU: <code>{product.sku}</code></span>
          </div>
          <h2 id="product-heading">{currentTitle}</h2>
        </div>
        <button type="button" className="quiet" aria-label={t('Close')} disabled={saving} onClick={onClose}>
          <X size={20} aria-hidden="true" />
        </button>
      </div>

      {error && <p className="question" role="alert">{error}</p>}

      {editing ? <form className="drawer-edit-form" onSubmit={e => void saveEdit(e)}>
        <h3>{t('Edit Catalogue Item')}</h3>
        <label>{t('Product name')}<input required maxLength={80} value={name} onChange={e => setName(e.target.value)} /></label>
        <div className="drawer-two-col">
          <label>{t('Price (INR)')}<input required type="number" min="1" step="0.01" value={priceInr} onChange={e => setPriceInr(e.target.value)} /></label>
          <label>{t('Category')}<input required maxLength={40} value={category} onChange={e => setCategory(e.target.value)} /></label>
        </div>
        <div className="drawer-two-col">
          <label>{t('Prep lead time (hours)')}<input required type="number" min="0" max="720" value={leadHours} onChange={e => setLeadHours(e.target.value)} /></label>
          <label className="checkbox-inline"><input type="checkbox" checked={activeFlag} onChange={e => setActiveFlag(e.target.checked)} /> {t('Active in catalogue')}</label>
        </div>
        <label>{t('Description')}<textarea rows={2} maxLength={400} value={description} onChange={e => setDescription(e.target.value)} /></label>
        <label>{t('Prep & chilling notes')}<textarea rows={2} maxLength={300} value={prepNotes} onChange={e => setPrepNotes(e.target.value)} /></label>
        <div className="drawer-actions">
          <button type="submit" disabled={saving}>{saving ? t('Saving…') : t('Save changes')}</button>
          <button type="button" className="quiet" disabled={saving} onClick={() => setEditing(false)}>{t('Go back')}</button>
        </div>
      </form> : <>
        <div className="drawer-hero">
          <ProductPhoto product={{ sku: product.sku, name: currentTitle }} />
          <div className="drawer-hero-info">
            <p className="drawer-price">{money(details?.price_paise ?? product.price_paise)} <span className="hint">{t('each')}</span></p>
            <p>{details?.description ?? product.description}</p>
            <p className="hint"><Clock3 size={15} aria-hidden="true" /> {t('Prep lead time (hours)')} <strong>{details?.lead_time_hours ?? product.lead_time_hours ?? '—'}</strong> · {details?.prep_notes}</p>
            {details?.unit_ingredient_cost_paise != null && <p className="hint">Unit ingredient cost · {money(details.unit_ingredient_cost_paise)}</p>}
            {details && details.variants.length > 0 && (
              <div className="chip-row">
                {details.variants.map(v => <span key={v.label} className="order-state">{v.label} · {money(v.price_paise)}</span>)}
              </div>
            )}
          </div>
        </div>

        <section className="drawer-section">
          <h3>{t('Live Recipe Bill of Materials (BOM)')}</h3>
          {loading ? <p className="hint">{t('Checking records…')}</p> : details?.bom.length ? (
            <div className="bom-table-wrap">
              <table className="bom-table">
                <thead>
                  <tr>
                    <th>{t('Ingredient')}</th>
                    <th>{t('Per unit')}</th>
                    <th>{t('Available')}</th>
                    <th>{t('Reserved')}</th>
                    <th>{t('Consumed')}</th>
                    <th>{t('Max units')}</th>
                  </tr>
                </thead>
                <tbody>
                  {details.bom.map(row => (
                    <tr key={row.ingredient} className={row.is_bottleneck ? 'bom-bottleneck' : ''}>
                      <td>
                        <strong>{t(row.ingredient)}</strong>
                        {row.is_bottleneck && <span className="order-state" data-stage="preparing">Bottleneck</span>}
                      </td>
                      <td>{row.required_per_unit} {t(row.unit)}</td>
                      <td>{row.available} {t(row.unit)}</td>
                      <td>{row.reserved} {t(row.unit)}</td>
                      <td>{row.consumed_total} {t(row.unit)}</td>
                      <td><strong>{row.max_units_from_ingredient}</strong></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            product.ingredients.map(row => <p key={row.name}>{t(row.name)} · {row.amount} {t(row.unit)}</p>)
          )}
          <p className="hint">
            <strong>{t('Maximum makeable right now')}:</strong> {maxUnits ?? '—'} {t('units possible')}
          </p>
        </section>

        <section className="drawer-section drawer-two-col">
          <div className="drawer-card">
            <h3>{t('Allergen & Dietary Matrix')}</h3>
            <ul className="matrix-list">
              {allergenVerified.map(item => (
                <li key={item}><CheckCircle2 size={15} aria-hidden="true" /> {item}</li>
              ))}
              {allergenOwner.map(item => (
                <li key={item} className="matrix-warn"><AlertTriangle size={15} aria-hidden="true" /> Owner verification needed: {item}</li>
              ))}
            </ul>
          </div>
          <div className="drawer-card">
            <h3>{t('Order History & Customizations')}</h3>
            {details && <>
              <p><strong>{details.order_history.confirmed_orders_count}</strong> confirmed orders · <strong>{details.order_history.total_units_sold}</strong> units sold</p>
              <p>Revenue: <strong>{money(details.order_history.revenue_paise)}</strong></p>
              {details.order_history.last_ordered_at && (
                <p className="hint">Last scheduled pickup: {details.order_history.last_ordered_at.replace('T', ' · ')} IST</p>
              )}
              <div className="chip-row">
                {details.customization_options.map(opt => <span key={opt} className="order-state">{opt}</span>)}
              </div>
            </>}
          </div>
        </section>

        <div className="drawer-actions">
          <button type="button" disabled={busy} onClick={() => { onClose(); onStartOrder(product) }}>
            <ShoppingCart size={16} aria-hidden="true" />{t('Create Order in Intake')}
          </button>
          <button type="button" className="quiet" disabled={busy}
            onClick={() => { onClose(); onAdjustStock(details?.bottleneck_ingredients[0]) }}>
            <Package size={16} aria-hidden="true" />{t('Adjust Linked Stock')}
          </button>
          <button type="button" className="quiet" disabled={busy} onClick={() => setEditing(true)}>
            <Edit3 size={16} aria-hidden="true" />{t('Edit Catalogue Item')}
          </button>
          <button type="button" className="quiet" onClick={onClose}>{t('Close')}</button>
        </div>
      </>}
    </dialog>
  </div>, document.body)
}
