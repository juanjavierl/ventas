import json
import re
from urllib.parse import urljoin

from django.urls import reverse


SITE_URL = 'https://amceb.com'


def clean_text(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def absolute_url(path):
    return urljoin(SITE_URL + '/', path.lstrip('/'))


def seo_data(title, description, path='/', image='', indexable=True, schema=None):
    if schema is None and path != '/':
        schema = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'AMCEB', 'item': SITE_URL},
            {'@type': 'ListItem', 'position': 2, 'name': clean_text(title), 'item': absolute_url(path)},
        ]}
    schema_json = json.dumps(schema, ensure_ascii=False, default=str).replace('<', '\\u003c') if schema else ''
    return {
        'title': clean_text(title)[:70],
        'description': clean_text(description)[:160],
        'canonical': absolute_url(path),
        'image': absolute_url(image) if image and not image.startswith(('http://', 'https://')) else image,
        'indexable': bool(indexable),
        'schema_json': schema_json,
        'og_type': 'product' if schema and (schema.get('@type') == 'Product' or any(item.get('@type') == 'Product' for item in schema.get('@graph', []))) else 'website',
    }


def home_seo(dashboard=None):
    name = clean_text(getattr(dashboard, 'name', '') or 'AMCEB')
    description = clean_text(getattr(dashboard, 'description', '')) or 'Descubre tiendas, productos y servicios de negocios bolivianos en AMCEB.'
    return seo_data(f'{name} | Tiendas y productos en Bolivia', description, '/', getattr(dashboard, 'get_meta_image', lambda: '')(), schema={
        '@context': 'https://schema.org', '@type': 'Organization', 'name': name,
        'url': SITE_URL, 'description': description,
    })


def company_seo(company):
    category = clean_text(company.category.name)
    city = clean_text(company.cuidad.ciudad)
    title = f'{company.name} | {category} en {city}'
    description = clean_text(company.description) or f"Encuentra productos y servicios de {category} en {company.name}, {city}. Explora su catálogo en AMCEB."
    path = reverse('redirigir_a_catalogo', kwargs={'slug': company.dominio.slug})
    if company.__class__.objects.filter(name=company.name, category_id=company.category_id, cuidad_id=company.cuidad_id).exclude(pk=company.pk).exists():
        title = f'{title} | {company.dominio.slug}'
    if company.description:
        description = f"Encuentra {category} en {company.name}, {city}. {clean_text(company.description)}"
    image = company.get_meta_image()
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'OnlineStore', 'name': company.name, 'url': absolute_url(path), 'description': description, 'image': absolute_url(image)},
        {'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'AMCEB', 'item': SITE_URL},
            {'@type': 'ListItem', 'position': 2, 'name': company.name, 'item': absolute_url(path)},
        ]},
    ]}
    return seo_data(title, description, path, image, schema=schema)


def product_seo(product):
    company = product.company
    name = clean_text(product.name)
    city = clean_text(company.cuidad.ciudad)
    desc = f"Conoce {name} de {product.category.name} disponible en {company.name}, {city}. {clean_text(product.description)}"
    title = f'{name}{f" ({product.code})" if product.code else ""} | {company.name} {city}'
    if product.__class__.objects.filter(company_id=company.pk, name=product.name, category_id=product.category_id, code=product.code).exclude(pk=product.pk).exists():
        title = f'{title} #{product.pk}'
        desc = f'{desc} Referencia {product.pk}.'
    path = reverse('detail_product', kwargs={'id_company': company.pk, 'id_producto': product.pk, 'slug': product.get_slug()})
    url = absolute_url(path)
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Product', 'name': name, 'description': desc, 'category': product.category.name,
         'url': url, 'image': absolute_url(product.get_image()),
         'offers': {'@type': 'Offer', 'price': str(product.price), 'priceCurrency': 'BOB' if company.moneda == 'Bs' else company.moneda,
                    'availability': 'https://schema.org/InStock' if product.stock_actual() > 0 else 'https://schema.org/OutOfStock', 'url': url}},
        {'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'AMCEB', 'item': SITE_URL},
            {'@type': 'ListItem', 'position': 2, 'name': company.name, 'item': absolute_url(reverse('redirigir_a_catalogo', kwargs={'slug': company.dominio.slug}))},
            {'@type': 'ListItem', 'position': 3, 'name': name, 'item': url},
        ]},
    ]}
    return seo_data(title, desc, path, product.get_image(), schema=schema)


def business_category_seo(category):
    path = reverse('categorias_company', kwargs={'id_type': category.pk, 'slug': category.get_slug()})
    return seo_data(f'Tiendas de {category.name} en Bolivia', category.description or f"Encuentra tiendas de {category.name} en Bolivia y explora sus catálogos y productos.", path)


def city_seo(city):
    path = reverse('city', kwargs={'id_ciudad': city.pk, 'slug': city.get_slug()})
    return seo_data(f'Tiendas en {city.ciudad}, Bolivia', f"Explora tiendas, productos y servicios disponibles en {city.ciudad}, Bolivia.", path)


def product_category_seo(category, company, path):
    description = f"Explora productos de {category.name} en {company.name}, {company.cuidad.ciudad}."
    return seo_data(f'{category.name} | {company.name}', description, path, schema={
        '@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'AMCEB', 'item': SITE_URL},
            {'@type': 'ListItem', 'position': 2, 'name': company.name, 'item': absolute_url(reverse('redirigir_a_catalogo', kwargs={'slug': company.dominio.slug}))},
            {'@type': 'ListItem', 'position': 3, 'name': category.name, 'item': absolute_url(path)},
        ],
    })
