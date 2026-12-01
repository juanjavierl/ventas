from django.test import TestCase
from datetime import date, timedelta
from decimal import Decimal
import json
import re
from xml.etree import ElementTree

from django.contrib.auth import get_user_model
from django.urls import reverse

from app.catalog.models import Category, Product
from app.tiendas.models import Ciudad, Company, Plataforma, Tipo_company
from app.inicio.sitemaps import CompanySitemap, ProductSitemap, ProductCategorySitemap

# Create your tests here.


class PublicSeoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = get_user_model().objects.create_user(username='seo_owner')
        plan = Plataforma.objects.create(
            name='SEO plan', description='Plan', contracts_min='1', price_min=1,
            contracts_max='12', price_max=12,
        )
        cls.city = Ciudad.objects.create(ciudad='Cochabamba')
        cls.kind = Tipo_company.objects.create(name='Electrodomésticos', description='Tiendas de electrodomésticos.')
        cls.product_category = Category.objects.create(name='Refrigeradores')
        cls.store = Company.objects.create(
            name='Casa Útil', description='Electrodomésticos para el hogar.', mobile='70000001',
            category=cls.kind, cuidad=cls.city, user=user, plan=plan,
            expiration_date=date.today() + timedelta(days=365),
        )
        cls.second_store = Company.objects.create(
            name='Hogar Centro', mobile='70000002', category=cls.kind, cuidad=cls.city,
            user=user, plan=plan, expiration_date=date.today() + timedelta(days=365),
        )
        cls.product = Product.objects.create(
            name='Refrigerador RT38', description='Refrigerador de 400 litros.',
            category=cls.product_category, company=cls.store, price=Decimal('2500.00'),
            stock=0,
        )
        cls.second_product = Product.objects.create(
            name='Refrigerador Mini', category=cls.product_category, company=cls.second_store,
        )
        cls.custom_store = Company.objects.create(
            name='Dominio Propio', mobile='70000003', category=cls.kind, cuidad=cls.city,
            user=user, plan=plan, expiration_date=date.today() + timedelta(days=365),
        )
        dominio = cls.custom_store.dominio
        dominio.dominio_personalizado = 'tienda-ejemplo.bo'
        dominio.save()
        cls.hidden_store = Company.objects.create(
            name='Tienda Inactiva', mobile='70000004', category=cls.kind, cuidad=cls.city,
            user=user, plan=plan, status=False, expiration_date=date.today() + timedelta(days=365),
        )
        cls.hidden_product = Product.objects.create(
            name='Producto oculto', category=cls.product_category, company=cls.hidden_store,
        )

    def test_home_has_unique_seo_and_organization_schema(self):
        response = self.client.get(reverse('inicio'), HTTP_HOST='amceb.com')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'https://amceb.com/')
        self.assertContains(response, 'name="robots" content="index,follow"')
        self.assertContains(response, '"@type": "Organization"')

    def test_store_and_product_have_canonical_dynamic_seo(self):
        response = self.client.get(reverse('redirigir_a_catalogo', args=(self.store.dominio.slug,)), HTTP_HOST='amceb.com')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Casa Útil | Electrodomésticos en Cochabamba')
        self.assertContains(response, f'https://amceb.com/{self.store.dominio.slug}/')
        self.assertEqual(response.content.count(b'rel="canonical"'), 1)

        product_url = reverse('detail_product', args=(self.store.pk, self.product.pk, self.product.get_slug()))
        response = self.client.get(product_url, HTTP_HOST='amceb.com')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '"@type": "Product"')
        self.assertContains(response, '"price": "2500.00"')
        self.assertContains(response, '"availability": "https://schema.org/OutOfStock"')
        json_ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', response.content.decode(), re.S)
        parsed = json.loads(json_ld.group(1))
        self.assertIn('Product', [entry['@type'] for entry in parsed['@graph']])

    def test_business_category_city_and_product_category_pages_are_seo_pages(self):
        for url, heading in (
            (reverse('categorias_company', args=(self.kind.pk, self.kind.get_slug())), 'Tiendas de Electrodomésticos en Bolivia'),
            (reverse('city', args=(self.city.pk, self.city.get_slug())), 'Tiendas en Cochabamba, Bolivia'),
        ):
            response = self.client.get(url, HTTP_HOST='amceb.com')
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, heading)
            self.assertContains(response, self.store.name)

        category_url = reverse('product_category_page', args=(self.store.pk, self.product_category.pk, self.product_category.get_slug()))
        response = self.client.get(category_url, HTTP_HOST='amceb.com')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Refrigeradores | Casa Útil')
        self.assertContains(response, self.product.name)
        self.assertNotContains(response, self.second_product.name)

    def test_sitemap_is_canonical_unique_and_excludes_custom_or_inactive_stores(self):
        response = self.client.get(reverse('sitemap'), HTTP_HOST='amceb.com')
        self.assertEqual(response.status_code, 200)
        self.assertIn('application/xml', response['Content-Type'])
        root = ElementTree.fromstring(response.content)
        locations = [node.text for node in root.iter() if node.tag.endswith('loc')]
        self.assertTrue(locations)
        self.assertEqual(len(locations), len(set(locations)))
        self.assertTrue(all(location.startswith('https://amceb.com/') for location in locations))

        companies_response = self.client.get(reverse('sitemap') + '?section=companies', HTTP_HOST='amceb.com')
        companies_xml = ElementTree.fromstring(companies_response.content)
        company_locations = [node.text for node in companies_xml.iter() if node.tag.endswith('loc')]
        self.assertIn(f'https://amceb.com/{self.store.dominio.slug}/', company_locations)
        self.assertNotIn(f'https://amceb.com/{self.custom_store.dominio.slug}/', company_locations)

        products = ProductSitemap().items()
        product_ids = set(products.values_list('pk', flat=True)) if hasattr(products, 'values_list') else {item.pk for item in products}
        self.assertIn(self.product.pk, product_ids)  # Agotados siguen siendo consultables.
        self.assertNotIn(self.hidden_product.pk, product_ids)
        self.assertFalse(CompanySitemap().items().filter(pk=self.custom_store.pk).exists())
        category_urls = {ProductCategorySitemap().location(item) for item in ProductCategorySitemap().items()}
        self.assertIn(reverse('product_category_page', args=(self.store.pk, self.product_category.pk, self.product_category.get_slug())), category_urls)
        self.assertNotIn(reverse('product_category_page', args=(self.custom_store.pk, self.product_category.pk, self.product_category.get_slug())), category_urls)

    def test_robots_points_only_to_the_primary_sitemap(self):
        response = self.client.get(reverse('robots_txt'), HTTP_HOST='amceb.com')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Sitemap: https://amceb.com/sitemap.xml', response.content.decode())
