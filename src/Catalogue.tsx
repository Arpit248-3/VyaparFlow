import { useState } from 'react'
import { Plus, SlidersHorizontal } from 'lucide-react'
import { request, type Product } from './bakery'
import { useMoney, useText } from './language'
import { ProductDrawer, ProductPhoto } from './ProductDrawer'

const CATEGORIES = ['All', 'Cakes', 'Cupcakes', 'Brownies', 'Cookies', 'Breads & Gift Boxes'] as const

export function Catalogue({
  products,
  onStart,
  onAdjustStock,
  onRefresh,
  busy,
}: {
  products: Product[]
  onStart: (product: Product) => void
  onAdjustStock: (ingredient?: string) => void
  onRefresh: () => Promise<void>
  busy: boolean
}) {
  const t = useText()
  const money = useMoney()
  const [query, setQuery] = useState('')
  const [available, setAvailable] = useState(false)
  const [category, setCategory] = useState<string>('All')
  const [sortBy, setSortBy] = useState<'name' | 'price-asc' | 'price-desc' | 'units'>('name')
  const [selected, setSelected] = useState<Product | null>(null)
  const [addOpen, setAddOpen] = useState(false)
  const [newSku, setNewSku] = useState('')
  const [newName, setNewName] = useState('')
  const [newPrice, setNewPrice] = useState('500')
  const [newCategory, setNewCategory] = useState('Cakes')
  const [addError, setAddError] = useState('')
  const [adding, setAdding] = useState(false)

  const matches = products
    .filter(product => product.name.toLowerCase().includes(query.trim().toLowerCase()))
    .filter(product => category === 'All' || (product.category ?? 'General') === category)
    .filter(product => !available || (product.available_units ?? 0) > 0)
    .sort((a, b) => {
      if (sortBy === 'price-asc') return a.price_paise - b.price_paise
      if (sortBy === 'price-desc') return b.price_paise - a.price_paise
      if (sortBy === 'units') return (b.available_units ?? -1) - (a.available_units ?? -1)
      return a.name.localeCompare(b.name)
    })

  async function submitCreate(event: React.FormEvent) {
    event.preventDefault()
    setAddError('')
    setAdding(true)
    try {
      await request('/catalogue', {
        sku: newSku.trim().toLowerCase(),
        name: newName.trim(),
        price_paise: Math.round(Number(newPrice) * 100),
        category: newCategory,
      })
      setNewSku('')
      setNewName('')
      setAddOpen(false)
      await onRefresh()
    } catch (err) {
      setAddError(err instanceof Error ? err.message : 'Could not add product.')
    } finally {
      setAdding(false)
    }
  }

  return <section className="panel catalogue" aria-labelledby="catalogue">
    <div className="catalogue-head">
      <div>
        <h2 id="catalogue" tabIndex={-1}>{t('Catalogue')}</h2>
        <p className="hint">{t('Availability shows what current ingredients can make. Pickup capacity is checked during review.')}</p>
      </div>
      <button type="button" className="quiet add-product-btn" disabled={busy} onClick={() => setAddOpen(v => !v)}>
        <Plus size={16} aria-hidden="true" />{t('Add product')}
      </button>
    </div>

    {addOpen && <form className="panel add-product-form" onSubmit={e => void submitCreate(e)}>
      <h3>{t('Add catalogue SKU')}</h3>
      {addError && <p className="question" role="alert">{addError}</p>}
      <div className="drawer-two-col">
        <label>{t('SKU slug (e.g. mango-tart)')}<input required pattern="[a-z0-9][a-z0-9-]{1,23}" value={newSku} onChange={e => setNewSku(e.target.value)} /></label>
        <label>{t('Product name')}<input required maxLength={80} value={newName} onChange={e => setNewName(e.target.value)} /></label>
        <label>{t('Price (INR)')}<input required type="number" min="1" value={newPrice} onChange={e => setNewPrice(e.target.value)} /></label>
        <label>{t('Category')}
          <select value={newCategory} onChange={e => setNewCategory(e.target.value)}>
            {CATEGORIES.filter(c => c !== 'All').map(c => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
      </div>
      <div className="drawer-actions">
        <button type="submit" disabled={adding}>{adding ? t('Saving…') : t('Save product')}</button>
        <button type="button" className="quiet" onClick={() => setAddOpen(false)}>{t('Go back')}</button>
      </div>
    </form>}

    <div className="catalogue-toolbar">
      <label className="catalogue-search">
        <span className="sr-only">{t('Search catalogue')}</span>
        <input
          type="search"
          aria-label={t('Search catalogue')}
          placeholder={t('Search catalogue')}
          value={query}
          onChange={event => setQuery(event.target.value)}
        />
      </label>
      <button
        className="pill-toggle quiet"
        type="button"
        aria-pressed={available}
        onClick={() => setAvailable(!available)}
      >
        {t('Available only')}
      </button>
      <label className="catalogue-sort">
        <SlidersHorizontal size={15} aria-hidden="true" />
        <select aria-label={t('Sort catalogue')} value={sortBy} onChange={e => setSortBy(e.target.value as typeof sortBy)}>
          <option value="name">{t('Sort: A–Z')}</option>
          <option value="price-asc">{t('Price: Low to High')}</option>
          <option value="price-desc">{t('Price: High to Low')}</option>
          <option value="units">{t('Most Makeable')}</option>
        </select>
      </label>
    </div>

    <div className="category-chips" role="group" aria-label={t('Filter by category')}>
      {CATEGORIES.map(cat => (
        <button
          key={cat}
          type="button"
          className="chip-btn quiet"
          aria-pressed={category === cat}
          onClick={() => setCategory(cat)}
        >
          {t(cat)}
        </button>
      ))}
    </div>

    {matches.length ? <ul className="catalogue-list">
      {matches.map(product => {
        const { sku, name, price_paise, available_units } = product
        return <li key={sku} className="catalogue-card">
          <button
            type="button"
            className="card-thumb-btn"
            aria-label={t('Open details') + ' · ' + name}
            onClick={() => setSelected(product)}
          >
            <ProductPhoto product={product} />
          </button>
          <div className="card-badges">
            <span className="order-state">{product.category ?? 'Bakery'}</span>
            {product.allergen_matrix?.eggless_recipe !== false && <span className="eggless-tag">Eggless</span>}
          </div>
          <h3>{name}</h3>
          <p className="card-price">{money(price_paise)} {t('each')}</p>
          <p className={available_units === 0 ? 'stock-warning' : 'hint'}>
            {available_units === null
              ? t('Availability needs review')
              : available_units === 0
                ? t('Out of stock')
                : `${available_units} ${t('units possible')}`}
          </p>
          <button
            type="button"
            className="quiet card-detail-cta"
            aria-label={t('View details') + ' · ' + name}
            onClick={() => setSelected(product)}
          >
            {t('View details')}
          </button>
        </li>
      })}
    </ul> : <p role="status">{t('No catalogue items match your search.')}</p>}

    {selected && <ProductDrawer
      product={selected}
      busy={busy}
      onClose={() => setSelected(null)}
      onStartOrder={onStart}
      onAdjustStock={onAdjustStock}
      onSaved={onRefresh}
    />}
  </section>
}
