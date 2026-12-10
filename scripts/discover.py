import json
import re
import time
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlsplit

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.entries = {}
        self.href = ''
        self.label = []
        self.image = ''
        self.next = ''

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'a':
            self.href = a.get('href') or ''
            self.label = []
            self.image = ''
            if 'next' in (a.get('class') or '').split():
                self.next = self.href
        if tag == 'img' and self.href:
            self.image = a.get('data-src') or a.get('src') or ''
            self.label.append(a.get('alt') or '')

    def handle_data(self, text):
        if self.href:
            self.label.append(text.strip())

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            title = ' '.join(filter(None,self.label)).strip()
            if title and self.href not in self.entries:
                self.entries[self.href] = (title,self.image)
            self.href = ''

sources = [
    ('EightVape','https://www.eightvape.com/product-category/kits/','Device kit'),
    ('EightVape','https://www.eightvape.com/product-category/vape-pods/','Replacement pod'),
    ('Electric Tobacconist USA','https://www.electrictobacconist.com/vuse',''),
    ('Electric Tobacconist USA','https://www.electrictobacconist.com/refills/pre-filled',''),
]
seed = json.loads(Path('data/us-listings.json').read_text())
items = {row[4]: row for row in seed}
photos = {}
for shop, start, category in sources:
    url = start
    found = set()
    seen = set()
    while url and url not in seen and len(seen) < 100:
        seen.add(url)
        try:
            req = Request(url, headers={'User-Agent':'DeviceIndex catalog reader/1.0'})
            with urlopen(req, timeout=15) as res:
                parser = Links()
                parser.feed(res.read().decode('utf-8','replace'))
        except Exception as err:
            print(shop, url, str(err))
            break
        for href,(name,img) in parser.entries.items():
            dest = urljoin(url,href)
            u = urlsplit(dest)
            if u.hostname != urlsplit(start).hostname or not u.path.startswith('/product/') or u.query or u.fragment:
                continue
            if name.lower().startswith(('select options','read more','add to','view product')) or len(name)<4:
                continue
            if shop == 'Electric Tobacconist USA' and not re.search(r'pod|kit|device|cartridge|refill',name,re.I):
                continue
            label = re.split(r'\s+\$|\s+Select options',name)[0].strip()[:150]
            typ = category or ('Refill' if re.search(r'pod[s]|cartridge|refill',label,re.I) else 'Vape hardware')
            found.add(dest)
            items.setdefault(dest,[shop,label,typ,typ,dest])
            if img.startswith('https://'):
                photos[dest]=img
        nxt = urljoin(url,parser.next) if parser.next else ''
        url = nxt if urlsplit(nxt).hostname==urlsplit(start).hostname else ''
        if url:
            time.sleep(1)
    if url or not found:
        raise SystemExit(f'Incomplete category: {start}')
    print(shop, start, 'pages',len(seen),'total entries',len(items))
rows=list(items.values())
def card(row):
    shop,name,kind,pack,url=map(lambda x:escape(x,quote=True),row)
    photo=photos.get(row[4])
    img = '<img loading="lazy" alt="" src="'+escape(photo,quote=True)+'">' if photo else ''
    return f'<article class="listing" data-retailer="{shop}" data-format="{kind}">{img}<small>{kind}</small><h3>{name}</h3><p>{pack} · {shop}</p><p class="quote"></p><a href="{url}" rel="external">View listing at {shop}</a></article>'
sites = ('buy-e-cig','buy-e-cigarette')
previous = max((Path(site)/'index.html').read_text().count('class="listing"') for site in sites)
if len(rows) < previous:
    print(f'Found {len(rows)} listings versus {previous} published. Keeping both storefronts.')
    raise SystemExit(0)
for site in sites:
    file=Path(site)/'index.html'
    html=file.read_text()
    old_count=html.count('class="listing"')
    if len(rows)<old_count or len(rows)<=len(seed):
        raise SystemExit('Incomplete source response; existing storefront retained')
    html,n=re.subn(r'<section><article class="listing".*?</section>',lambda _: '<section>'+''.join(map(card,rows))+'</section>',html,count=1,flags=re.S)
    assert n==1
    for field,col in [('Retailer',0),('Format',2)]:
        options=''.join('<option>'+escape(v)+'</option>' for v in sorted({r[col] for r in rows}))
        html=re.sub('<select id="'+field+'">.*?</select>',lambda _:'<select id="'+field+'"><option value="">All</option>'+options+'</select>',html,count=1)
    file.write_text(html)
