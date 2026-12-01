from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.db.models import Count, Q, Max
from django.utils.text import slugify

from types import SimpleNamespace

from app.catalog.models import Company, Product
from app.tiendas.models import Tipo_company, Ciudad


def public_companies():
    return Company.objects.filter(status=True).filter(
        # A non-empty custom domain means the store belongs to phase two.
        Q(dominio__dominio_personalizado__isnull=True)
        | Q(dominio__dominio_personalizado='')
    )


class AmcebSitemap(Sitemap):
    def get_urls(self, page=1, site=None, protocol=None, domain=None):
        return super().get_urls(page=page, site=SimpleNamespace(domain='amceb.com'), protocol='https')


class IndexSitemap(AmcebSitemap):
    changefreq = 'daily'
    priority = 1.0
    protocol = 'https'

    def items(self):
        return ['inicio']

    def location(self, item):
        return reverse(item)


class CompanySitemap(AmcebSitemap):
    changefreq = 'weekly'
    priority = 0.8
    protocol = 'https'

    def items(self):
        return public_companies().select_related('dominio', 'category', 'cuidad').order_by('pk').distinct()

    def location(self, obj):
        return reverse('redirigir_a_catalogo', kwargs={'slug': obj.dominio.slug})

    def lastmod(self, obj):
        # Company has a registration date but no modification timestamp.
        return obj.date_joined


class ProductSitemap(AmcebSitemap):
    changefreq = 'weekly'
    priority = 0.7
    protocol = 'https'

    def items(self):
        return Product.objects.filter(company__in=public_companies()).select_related(
            'company__dominio', 'company__category', 'company__cuidad', 'category'
        ).order_by('pk').distinct()

    def location(self, obj):
        return reverse('detail_product', kwargs={
            'id_company': obj.company_id, 'id_producto': obj.id, 'slug': obj.get_slug(),
        })

    def lastmod(self, obj):
        return obj.date_update


class ProductCategorySitemap(AmcebSitemap):
    changefreq = 'weekly'
    priority = 0.6
    protocol = 'https'

    def items(self):
        return Product.objects.filter(company__in=public_companies()).values(
            'company_id', 'category_id', 'category__name'
        ).annotate(last_modified=Max('date_update')).order_by('company_id', 'category_id')

    def location(self, item):
        return reverse('product_category_page', kwargs={
            'id_company': item['company_id'], 'id_categoria': item['category_id'],
            'slug': slugify(item['category__name']) or f"categoria-{item['category_id']}",
        })

    def lastmod(self, item):
        return item['last_modified']


class TipoCompanySitemap(AmcebSitemap):
    changefreq = 'monthly'
    priority = 0.6
    protocol = 'https'

    def items(self):
        return Tipo_company.objects.annotate(public_store_count=Count(
            'company', filter=Q(
                company__status=True,
                company__dominio__dominio_personalizado__isnull=True,
            ) | Q(
                company__status=True, company__dominio__dominio_personalizado=''
            )
        )).filter(public_store_count__gte=2).order_by('pk').distinct()

    def location(self, obj):
        return reverse('categorias_company', kwargs={'id_type': obj.pk, 'slug': obj.get_slug()})

    def lastmod(self, obj):
        return obj.fecha_mod


class CiudadSitemap(AmcebSitemap):
    changefreq = 'monthly'
    priority = 0.6
    protocol = 'https'

    def items(self):
        return Ciudad.objects.annotate(public_store_count=Count(
            'company', filter=Q(
                company__status=True,
                company__dominio__dominio_personalizado__isnull=True,
            ) | Q(
                company__status=True, company__dominio__dominio_personalizado=''
            )
        )).filter(public_store_count__gte=2).order_by('pk').distinct()

    def location(self, obj):
        return reverse('city', kwargs={'id_ciudad': obj.pk, 'slug': obj.get_slug()})
