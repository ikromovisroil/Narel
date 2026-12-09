import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { FeedMore, useInfiniteProducts } from '../components/InfiniteFeed'
import ProductCard from '../components/ProductCard'
import { t } from '../i18n'
import { useSeo } from '../seo'

const SORTS = [
  ['-created_at', 'Avval yangilari'],
  ['price', 'Avval arzonlari'],
  ['-price', 'Avval qimmatlari'],
  ['name', "Nomi bo'yicha"],
]

export default function Catalog() {
  const { slug } = useParams()
  const [params, setParams] = useSearchParams()
  const [category, setCategory] = useState(null)
  const [brands, setBrands] = useState([])
  const [showFilters, setShowFilters] = useState(false)
  const [price, setPrice] = useState({ min: params.get('price_min') || '', max: params.get('price_max') || '' })

  const selectedBrands = (params.get('brand') || '').split(',').filter(Boolean)

  useEffect(() => { api('/brands/', { auth: false }).then(setBrands).catch(() => {}) }, [])
  useEffect(() => {
    setCategory(null)
    if (slug) api(`/categories/${slug}/`, { auth: false }).then(setCategory).catch(() => {})
  }, [slug])

  // Pastga tushgan sari mahsulotlar oz-ozdan yuklanadi (sahifa raqamlari o'rniga cheksiz lenta)
  const query = useMemo(() => {
    const q = new URLSearchParams(params)
    q.delete('page')
    if (slug) q.set('category', slug)
    if (!q.get('ordering')) q.set('ordering', '-created_at')
    return q.toString()
  }, [slug, params])
  const feed = useInfiniteProducts(query)

  const update = changes => {
    const next = new URLSearchParams(params)
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
    next.delete('page')
    setParams(next)
  }
  const toggleBrand = b => {
    const list = selectedBrands.includes(b) ? selectedBrands.filter(x => x !== b) : [...selectedBrands, b]
    update({ brand: list.join(',') })
  }

  const title = category?.name || (params.get('search') ? t("\"{q}\" bo'yicha qidiruv", { q: params.get('search') })
    : params.get('discount') ? t('Chegirmalar') : params.get('is_hit') ? t('Xit savdo')
    : params.get('is_new') ? t('Yangi mahsulotlar') : t('Barcha mahsulotlar'))

  const filtered = ['search', 'discount', 'is_hit', 'is_new', 'brand', 'price_min', 'price_max'].some(k => params.get(k))
  useSeo(slug && !category ? null : {
    title: category ? `${category.name} — narxlari, Toshkentda sotib olish` : title,  // server ham shunday (prerender.py)
    description: category
      ? `${category.name}: narxlar, xususiyatlar va sotuvda bor mahsulotlar. Rendershop'da qulay narxda sotib oling.`
      : "Rendershop katalogi: elektronika va maishiy texnika — narxlar, xususiyatlar, yetkazib berish.",
    path: slug ? `/catalog/${slug}` : '/catalog',
    noindex: filtered,  // qidiruv va filtr natijalari alohida sahifa sifatida indekslanmaydi
  })

  return (
    <div>
      <div className="crumbs">
        <Link to="/">{t('Bosh sahifa')}</Link> › <Link to="/catalog">{t('Katalog')}</Link>
        {category && <> › {category.name}</>}
      </div>
      <h1 className="page-title">{title} {feed.count !== null && <span className="muted">({feed.count})</span>}</h1>

      <button className="btn btn-outline filters-toggle" onClick={() => setShowFilters(s => !s)}>
        {showFilters ? `✕ ${t('Filtrlarni yopish')}` : `⚙ ${t('Filtrlar')}`}
      </button>

      <div className="catalog">
        <aside className={`filters ${showFilters ? 'open' : ''}`}>
          {category?.children?.length > 0 && (
            <div className="filter-block">
              <h4>{t('Kategoriyalar')}</h4>
              {category.children.map(c => <Link key={c.id} to={`/catalog/${c.slug}`}>{c.name}</Link>)}
            </div>
          )}
          <div className="filter-block">
            <h4>{t("Narx, so'm")}</h4>
            <div className="price-inputs">
              <input type="number" placeholder={t('dan')} value={price.min}
                     onChange={e => setPrice({ ...price, min: e.target.value })} />
              <input type="number" placeholder={t('gacha')} value={price.max}
                     onChange={e => setPrice({ ...price, max: e.target.value })} />
            </div>
            <button className="btn btn-sm" onClick={() => update({ price_min: price.min, price_max: price.max })}>
              {t("Qo'llash")}
            </button>
          </div>
          <div className="filter-block">
            <h4>{t('Brend')}</h4>
            {brands.map(b => (
              <label key={b.id} className="check">
                <input type="checkbox" checked={selectedBrands.includes(b.slug)} onChange={() => toggleBrand(b.slug)} />
                {b.name}
              </label>
            ))}
          </div>
          <div className="filter-block">
            <label className="check">
              <input type="checkbox" checked={params.get('discount') === 'true'}
                     onChange={e => update({ discount: e.target.checked ? 'true' : '' })} />
              {t('Faqat chegirmadagilar')}
            </label>
          </div>
        </aside>

        <div className="catalog-main">
          <div className="sortbar">
            {SORTS.map(([v, label]) => (
              <button key={v} className={(params.get('ordering') || '-created_at') === v ? 'on' : ''}
                      onClick={() => update({ ordering: v })}>{t(label)}</button>
            ))}
          </div>

          {feed.count === 0 ? <div className="empty">{t('Hech narsa topilmadi')}</div>
            : <div className="grid">{feed.items.map(p => <ProductCard key={p.id} p={p} />)}</div>}
          <FeedMore feed={feed} />
        </div>
      </div>
    </div>
  )
}
