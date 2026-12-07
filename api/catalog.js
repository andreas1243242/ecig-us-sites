const listings = require('../data/us-listings.json')
function product(node) {
  if (!node || typeof node !== 'object') return
  if ([node['@type']].flat().includes('Product')) return node
  for (const value of Object.values(node)) {
    const found = product(value)
    if (found) return found
  }
}
async function inspect([retailer, name, format, pack, url]) {
  const entry = {retailer, name, format, pack, url}
  try {
    const res = await fetch(url, {signal: AbortSignal.timeout(6000),headers:{'User-Agent':'DeviceIndex/1.0 (public catalog verification)'}})
    if (!res.ok) return entry
    const html = await res.text()
    for (const [,raw] of html.matchAll(/<script\b[^>]*type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi)) {
      let item
      try { item = product(JSON.parse(raw)) } catch { continue }
      if (!item) continue
      const photo = [item.image].flat()[0]
      const img = typeof photo === 'string' ? photo : photo?.url
      if (img && /^https:\/\//.test(img)) entry.image = img
      const offers = [item.offers].flat().filter(Boolean)
      const prices = offers.filter(o => o.priceCurrency === 'USD').map(o=>Number(o.price ?? o.lowPrice)).filter(n=>Number.isFinite(n)&&n>0)
      if(prices.length) entry.fromUSD = Math.min(...prices)
      entry.checked = new Date().toISOString()
      break
    }
  } catch {}
  return entry
}
module.exports = async function handler(req,res) {
  const items = await Promise.all(listings.map(inspect))
  res.setHeader('Cache-Control','public, s-maxage=3600, stale-while-revalidate=300')
  res.status(200).json(items)
}