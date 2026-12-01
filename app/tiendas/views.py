#encoding:utf-8
# 1. Biblioteca estándar de Python
import ast
from datetime import date, datetime, timedelta
from io import BytesIO
import json
import os
import threading

# 2. Librerías de terceros (Django y WeasyPrint)
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, User, UserCreationForm
from django.core.mail import EmailMultiAlternatives
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, ExpressionWrapper, F, IntegerField, Sum, Q
from django.http import Http404, HttpResponse, JsonResponse, request
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template, render_to_string
from weasyprint import CSS, HTML
from weasyprint.text.fonts import FontConfiguration
import secrets
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_GET
from PIL import Image, ImageDraw, ImageFont
import qrcode
from urllib.parse import urlparse

# 3. Aplicaciones locales de tu proyecto
from app.catalog.forms import formProducto
from app.catalog.models import Like, Orden, Pedido, Product
from app.catalog.views import *
from app.inicio.views import get_Dashboard
from app.tiendas.forms import *
from app.tiendas.models import *
from ventas import settings
from app.tiendas.utils import calcular_puntos_fidelidad
from app.seo.services import business_category_seo, city_seo
# Create your views here.
def getTypes(request, id_type, slug):
    category = get_object_or_404(Tipo_company, id=int(id_type))
    if request.user.is_authenticated:
        companys = Company.objects.filter(user_id=request.user.id)
    else:
        companys = Company.objects.filter(
            category_id=int(id_type), status=True,
        ).filter(
            Q(dominio__dominio_personalizado__isnull=True) | Q(dominio__dominio_personalizado='')
        ).select_related('category', 'cuidad', 'dominio').distinct()
    if slug != category.get_slug():
        return redirect('categorias_company', id_type=id_type, slug=category.get_slug(), permanent=True)
    companys = companys.annotate(product_count=Count('product'))
    count_productos = {c.name: c.product_count for c in companys}
   
    request.session['compra'] = []#inicializa el carrito vacio nuevamente
    dic = {
        'category':category,
        'companys':companys,
        'dashboard':get_Dashboard(),
        'count_productos':count_productos,
        'ciudades':Ciudad.objects.all().order_by('-id'),
        'type_company':Tipo_company.objects.all().order_by('-id'),
        'count_comp':contar_companys(),
        'proyectos':Proyecto.objects.all().order_by('-id'),
        'seo': {**business_category_seo(category), 'indexable': companys.count() >= 2 and not request.user.is_authenticated},
    }
    return render(request, 'card_companys.html', dic)

def getCiudades(request, id_ciudad, slug):
    city = get_object_or_404(Ciudad, id=int(id_ciudad))
    if request.user.is_authenticated:
        companys = Company.objects.filter(user_id=request.user.id)
    else:
        companys = Company.objects.filter(
            cuidad_id=int(id_ciudad), status=True,
        ).filter(
            Q(dominio__dominio_personalizado__isnull=True) | Q(dominio__dominio_personalizado='')
        ).select_related('category', 'cuidad', 'dominio').distinct()
    if slug != city.get_slug():
        return redirect('city', id_ciudad=id_ciudad, slug=city.get_slug(), permanent=True)
    companys = companys.annotate(product_count=Count('product'))
    count_productos = {c.name: c.product_count for c in companys}

    request.session['compra'] = []#inicializa el carrito vacio nuevamente
    dic = {
        'ciudad':city,
        'companys':companys,
        'dashboard':get_Dashboard(),
        'count_productos':count_productos,
        'ciudades':Ciudad.objects.all().order_by('-id'),
        'type_company':Tipo_company.objects.all().order_by('-id'),
        'count_comp':contar_companys(),
        'seo': {**city_seo(city), 'indexable': companys.count() >= 2 and not request.user.is_authenticated},
    }
    return render(request, 'card_companys.html', dic)

def contar_companys():
    type_company = Tipo_company.objects.annotate(public_count=Count(
        'company', filter=Q(company__status=True) & (
            Q(company__dominio__dominio_personalizado__isnull=True)
            | Q(company__dominio__dominio_personalizado='')
        )
    ))
    return {item.name: item.public_count for item in type_company}

def getType(id_type):
    try:
        companys = Tipo_company.objects.get(id=int(id_type))
    except:
        companys = {'name':"company"}
    return companys

def getCity(id_ciudad):
    try:
        ciudad = Ciudad.objects.get(id=int(id_ciudad))
    except:
        ciudad = {'name':"Cochabamba"}
    return ciudad

def registro_company(request):
    if request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return redirect('/')
    form_user = RegisterForm()
    form_company = formCompany()
    planes = Plataforma.objects.filter(ilimitado=False).order_by('-id')
    dic = {
        'form_user':form_user,
        'form_company':form_company,
        'planes':planes
        }
    return render(request, 'registro_company.html' , dic)

def crearNuevaTienda(request, id_usuario):
    if request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return redirect('/')
    form_company = formCompany()
    planes = Plataforma.objects.all().order_by('-id')
    dic = {
        'form_company':form_company,
        'planes':planes
        }
    return render(request, 'crearNuevaTienda.html' , dic)

def validar_form(request):
    if request.method == "POST":
        formulario = formCompany(data=request.POST)
        if formulario.is_valid():
            return JsonResponse({'formulario':True})
        else:
            return JsonResponse({'error':formulario.errors})

def validar_username(request):
    if request.method == "POST":
        if User.objects.filter(email = request.POST['email']).exists():
            return JsonResponse({'error':"EL usuario no está disponible"})
        else:
            return JsonResponse({'valido':'valido'})

def login_user(request):
    if request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return redirect('/')
    if request.method == "POST":
        form = AuthenticationForm(data=request.POST)
        if form.is_valid():
            user = authenticate(username=request.POST['username'],password=request.POST['password'])
            if user is not None:
                login(request, user)
                return JsonResponse({'user_id':int(user.id)})
            else:
                return JsonResponse({'error':'Contactese con el administrador para resolver el problema gracias.'})
        else:
            return JsonResponse({'error':'Datos incorrectos intente nuevamente gracias.'})
    
    form = AuthenticationForm()
    dic = {'form':form}
    return render(request, 'form_login.html', dic)

def salir(request):
    tienda_url = request.session.get('tienda_url', '/')
    logout(request)
    return redirect(tienda_url)

def get_img_plan(request, id_plan):
    img = get_object_or_404(Plataforma, id = id_plan)
    #print(img.qr_img)retorna la ruta de la imagen como cadena
    return HttpResponse(json.dumps(str(img.qr_img)))

def create_mail(user_mail, subject, template_name, context):
    template = get_template(template_name)
    content = template.render(context)

    message = EmailMultiAlternatives(
        subject=subject,
        body='',
        from_email=settings.EMAIL_HOST_USER,
        to=[user_mail]
    )

    message.attach_alternative(content, 'text/html')
    return message

def send_welcome_mail(user, password, url_tienda):
    mail = create_mail(
        user,
        'Bienvenido a la plataforma AMCEB',
        'notificaciones/welcome_user_email.html',
        {
            'username': user,
            'password':password,
            'ruta':url_tienda
        }
    )
    mail.send(fail_silently=False)

def datos_registro(request):
    if request.method == "POST":
        datos = request.POST['valores']
        #print(datos)
        """ print(datos)#{user_data: {…}, company_data: {…}, plan_data: {…}}
        print(type(datos))#como string
        print("*"*50)"""
        datos = ast.literal_eval(datos)
        #print(datos)#como dict
        #print(type(datos))#como string
        user = User()
        user.username = datos['user_data']['user'].strip()
        user.email = datos['user_data']['email'].strip()
        user.password1 = user.set_password(datos['user_data']['pass1'].strip())
        user.password2 = user.set_password(datos['user_data']['pass2'].strip())
        user.save()
        
        company = Company()
        company.name = datos['company_data']['name']
        company.description = datos['company_data']['description']
        company.ruc = datos['company_data']['ruc']
        company.mobile = datos['company_data']['mobile']
        company.category_id = datos['company_data']['category']
        company.cuidad_id = datos['company_data']['cuidad']
        company.user_id = int(user.id)
        #company.image =  datos['company_data']['image']#no se puedo guardar la imagen
        company.is_service = datos['company_data']['is_service']
        company.moneda = datos['company_data']['moneda']
        company.plan_id = datos['plan_data']['plan_name']
        company.expiration_date = datetime.now().date() + timedelta(days=7)
        company.save()

        user = authenticate(username=datos['user_data']['user'].strip(),password=datos['user_data']['pass1'].strip())
        if user:
            login(request, user)
            url_tienda = request.build_absolute_uri(f'{company.get_meta_url()}/')
            user = request.user
            thread = threading.Thread(target=send_welcome_mail, args=(datos['user_data']['email'].strip(),datos['user_data']['pass1'].strip(),url_tienda,))
            thread.start()

            return JsonResponse({'user_id':user.id})
        else:
            return JsonResponse({'error':"Up! ocurrio un problema, intentalo nuevamente gracias."})
        #else:
            #return JsonResponse({'error': 'Up. algo salio mal intentalo nuevamente gracias.'})

def new_store(request):
    if request.method == "POST" and request.user.is_authenticated:
        datos = request.POST['valores']
        #print(datos)
        """ print(datos)#{user_data: {…}, company_data: {…}, plan_data: {…}}
        print(type(datos))#como string
        print("*"*50)"""
        datos = ast.literal_eval(datos)
        #print(datos)#como dict
        #print(type(datos))#como string
        
        company = Company()
        company.name = datos['company_data']['name']
        company.description = datos['company_data']['description']
        company.ruc = datos['company_data']['ruc']
        company.mobile = datos['company_data']['mobile']
        company.category_id = datos['company_data']['category']
        company.cuidad_id = datos['company_data']['cuidad']
        company.user_id = int(request.user.id)
        #company.image =  datos['company_data']['image']#no se puedo guardar la imagen
        company.is_service = datos['company_data']['is_service']
        company.moneda = datos['company_data']['moneda']
        company.plan_id = datos['plan_data']['plan_name']
        company.expiration_date = datetime.now().date() + timedelta(days=7)
        company.save()
        url_tienda = request.build_absolute_uri(f'{company.get_meta_url()}/')
        thread = threading.Thread(target=send_welcome_mail, args=(request.user, "******", url_tienda,))
        thread.start()

        return JsonResponse({'user_id':request.user.id})
    else:
        return JsonResponse({'error':"Up! ocurrio un error. inicie sesion con su usuario"})
    #else:
        #return JsonResponse({'error': 'Up. algo salio mal intentalo nuevamente gracias.'})

def contar_productos(id_user):
    companys = Company.objects.filter(user_id = int(id_user))
    count_productos = {}
    for c in companys:
        count_productos[c.name] = Product.objects.filter(company_id = int(c.id)).count()
    return count_productos

@login_required(login_url='/')
def companys_from_user(request, user_id=None):
    companys = Company.objects.filter(user_id = int(request.user.id))
    dic = {
        'companys':companys,
        'dashboard':get_Dashboard(),
        'count_productos':contar_productos(int(request.user.id)),
        'proyectos':Proyecto.objects.all().order_by('-id')
    }
    return render(request, 'card_companys.html', dic)

@login_required(login_url='/')
def redirigir_a_companys(request):
    return redirect(f'/{request.user.id}/companys/')

def updateCompany(request, id_company):
    company = Company.objects.get(id=id_company)
    if request.method=='POST':
        form=formCompanyImage(request.POST, request.FILES,instance=company)
        if form.is_valid():
            form.save()
            return JsonResponse({'companys_from_user':request.user.id})
    else:
        form=formCompanyImage(instance=company)
        return render(request,'updateCompany.html',{'form':form,'company':company})

def add_images_company(request, id_company):
    company = Company.objects.get(id=id_company)
    if request.method == 'POST':
        form = CompanyPortadaLogoForm(request.POST,request.FILES,instance=company)
        if form.is_valid():
            form.save()
            return JsonResponse({'success': True, 'companys_from_user': request.user.id})

    else:
        form = CompanyPortadaLogoForm(instance=company)
        return render(request,'add_images_company.html',{'form': form,'company': company})
    
def create_dominio(request, id_company):
    company = get_object_or_404(Company, id=id_company)
    # Recuperamos o creamos un dominio temporal
    try:
        dominio = company.dominio
    except Dominio.DoesNotExist:
        base_slug = slugify(company.name)
        slug = base_slug
        contador = 1
        while Dominio.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{contador}"
            contador += 1
        # Creamos y guardamos el dominio por defecto
        dominio = Dominio.objects.create(company=company, slug=slug)
    if request.method == 'POST':
        form = formCompanyDominio(request.POST, instance=dominio)
        if form.is_valid():
            dominio = form.save()
            full_url = request.build_absolute_uri(f'/{dominio.slug}/')
            return JsonResponse({
                'companys_from_user': request.user.id,
                'url': full_url,
                'slug': dominio.slug
            })
        else:
            return JsonResponse({'error': form.errors})
    else:
        form = formCompanyDominio(instance=dominio)

    # URL inicial para mostrar en el input del formulario
    initial_url = request.build_absolute_uri(f'/{dominio.slug}/')

    return render(request, 'create_dominio.html', {
        'form': form,
        'company': company,
        'initial_url': initial_url  # enviamos al template
    })

def redirigir_a_catalogo(request, slug):
    dominio = get_object_or_404(Dominio.objects.select_related('company'),slug=slug)
    if request.user.is_authenticated:
        # Si el usuario está autenticado, guardamos la URL de la tienda en la sesión para redirigirlo después del logout
        request.session['tienda_url'] = request.get_full_path()

    return CatalogView(request,dominio.company.id)

def deleteCompany(request, id_company):
    company = get_object_or_404(Company, id=int(id_company))
    if request.method == 'POST':
        company.delete()
        return JsonResponse({'companys_from_user':request.user.id})
    return render(request,'deleteCompany.html',{'company':company})

def add_huvicacion(request, id_company):
    company = Company.objects.get(id=id_company)
    # Verificar si ya existe una dirección registrada para la empresa
    ubicacion_existente = Sucursal.objects.filter(company_id=int(id_company)).first()
    if request.method == 'POST':
        if ubicacion_existente:
            # Si existe, solo dejar editar la información con un formulario
            form = FormHuvicacion(request.POST, instance=ubicacion_existente)
            if form.is_valid():
                form.save()
                return JsonResponse({'success': 'Ubicación actualizada exitosamente.'})
            else:
                return JsonResponse({'error': form.errors})
        else:
            # Si no existe, registrar normalmente
            form = FormHuvicacion(request.POST)
            if form.is_valid():
                nueva_ubicacion = form.save(commit=False)
                nueva_ubicacion.company_id = int(id_company)
                nueva_ubicacion.save()
                return JsonResponse({'success': 'Registro exitoso.'})
            else:
                return JsonResponse({'error': form.errors})
    # Si no es un POST, devolver error
    return JsonResponse({'error': 'Método no permitido.'})

def info_address_company(request, id_company):
    address = Sucursal.objects.get(company_id = int(id_company))
    return render(request,'notificaciones/info_address_company.html',{'address':address})

def del_address_comp(request, id_address):
    address = get_object_or_404(Sucursal, id = int(id_address))
    id_company = address.company_id
    if request.method == 'POST':
        address.delete()
        return JsonResponse({'success':"Se Borro el registro.",'id_company':id_company})
    return render(request, 'notificaciones/del_addres_company.html', {'address':address})

@login_required(login_url='/')
def configuraciones_company(request, id_company):
    pedidos = Orden.objects.filter(company_id=int(id_company)).values('client_id').order_by('-id').distinct()
    ped = []
    for p in pedidos:
        if not p in ped:
            ped.append(p)
    productos = Product.objects.filter(stock__gt=0, company_id=int(id_company)).order_by('-id')
    dic = {
        'form_huvicacion':FormHuvicacion(instance=Sucursal.objects.filter(company_id = int(id_company)).first()),
        'form_ban':FormBanco(instance=Banco.objects.filter(company_id = int(id_company)).first()),
        'form_precio':PrecioForm(instance=Precio_envio.objects.filter(company_id = int(id_company)).first()),
        'form_avisos':Form_avisos(instance=Aviso.objects.filter(company_id = int(id_company)).first()),
        'form_regla':Form_condiciones(instance=Condicion.objects.filter(company_id = int(id_company)).first()),
        'forms_promocion':FormPromocion(instance=Promocion.objects.filter(company_id = int(id_company)).first()),
        'forms_fidelidad':FormFidelidad(instance=Fidelidad.objects.filter(company_id = int(id_company)).first()),
        'fidelidad_actual':Fidelidad.objects.filter(company_id=int(id_company)).first(),
        'today':date.today(),
        'categorias':categorys_from_productos(productos),
        'company':get_company(id_company, request.user),  # ya hace validación y 404
        'total_compra':sum(item['cantidad'] for item in request.session['compra']),
        'precio':get_precio_envios(id_company),
        'avisos':Aviso.objects.filter(company_id = int(id_company))[:1],
        'banco':Banco.objects.filter(company_id = int(id_company))[:1],
        'reglas':Condicion.objects.filter(company_id = int(id_company))[:1],
        #'precio_env':determinarPrecioEnvio(id_company),distinct()
        #'ordens':Orden.objects.filter(company_id=int(id_company)).values('client_id').order_by('-id').distinct(),
        'ordens':ped,
        'clientes':Client.objects.all().order_by('-id'),
        'address':get_address(id_company),
        'promocion': Promocion.objects.filter(company_id=int(id_company))[:1],
        'fidelidad':Fidelidad.objects.filter(company_id=int(id_company))[:1]
    }
    return render(request,'configuraciones_company.html', dic)


@login_required(login_url='/')
@require_GET
def generar_qr_tienda(request, id_company):
    """Genera una pieza promocional PNG en memoria para el catálogo del usuario."""
    company = get_company(id_company, request.user)
    try:
        dominio = company.dominio
    except Dominio.DoesNotExist:
        return JsonResponse({'error': 'Esta tienda todavía no tiene un catálogo configurado.'}, status=404)

    # Los dominios personalizados apuntan al catálogo en la raíz; el dominio
    # principal conserva la ruta pública por slug. Forzamos HTTPS para QR público.
    if dominio.dominio_personalizado:
        host = dominio.dominio_personalizado.strip().lower()
        parsed_host = urlparse(host if '://' in host else f'//{host}')
        host = parsed_host.netloc or parsed_host.path
        catalog_url = f'https://{host}/'
    else:
        main_host = str(settings.AMCEB_DOMAIN).strip().lower()
        parsed_host = urlparse(main_host if '://' in main_host else f'//{main_host}')
        main_host = parsed_host.netloc or parsed_host.path
        catalog_url = f'https://{main_host}/{dominio.slug}/'

    width, height = 1200, 1600
    image = Image.new('RGB', (width, height), '#f4f7f6')
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((45, 45, width - 45, height - 45), radius=42, fill='white', outline='#dce8e2', width=4)

    def load_font(size, bold=False):
        candidates = ['arialbd.ttf' if bold else 'arial.ttf', 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf']
        for name in candidates:
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default()

    title_font = load_font(58, True)
    headline_font = load_font(44, True)
    body_font = load_font(30)

    # Si hay logo, se ajusta dentro de un espacio fijo preservando proporciones.
    if company.logo:
        try:
            with company.logo.open('rb') as logo_file:
                logo = Image.open(logo_file).convert('RGBA')
                logo.thumbnail((190, 150), Image.Resampling.LANCZOS)
                image.paste(logo, ((width - logo.width) // 2, 95), logo)
            name_y = 285
        except (OSError, ValueError):
            name_y = 150
    else:
        name_y = 150

    name = company.name.strip()
    while draw.textbbox((0, 0), name, font=title_font)[2] > width - 150 and title_font.size > 34:
        title_font = load_font(title_font.size - 2, True)
    bounds = draw.textbbox((0, 0), name, font=title_font)
    draw.text(((width - (bounds[2] - bounds[0])) / 2, name_y), name, fill='#173b2b', font=title_font)
    draw.rounded_rectangle((430, name_y + 88, 770, name_y + 98), radius=5, fill='#2b8a5a')

    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=14, border=4)
    qr.add_data(catalog_url)
    qr.make(fit=True)
    qr_image = qr.make_image(fill_color='#102b20', back_color='white').convert('RGB')
    qr_image.thumbnail((760, 760), Image.Resampling.NEAREST)
    qr_y = name_y + 140
    image.paste(qr_image, ((width - qr_image.width) // 2, qr_y))

    headline_y = qr_y + qr_image.height + 52
    headline = '¡ESCANEA Y DESCUBRE NUESTRA TIENDA!'
    while draw.textbbox((0, 0), headline, font=headline_font)[2] > width - 120 and headline_font.size > 30:
        headline_font = load_font(headline_font.size - 2, True)
    headline_bounds = draw.textbbox((0, 0), headline, font=headline_font)
    draw.text(((width - (headline_bounds[2] - headline_bounds[0])) / 2, headline_y), headline, fill='#173b2b', font=headline_font)

    lines = ('Explora nuestro catálogo desde tu celular.', '¡Encuentra lo que buscas fácilmente!')
    body_y = headline_y + 80
    for line in lines:
        line_bounds = draw.textbbox((0, 0), line, font=body_font)
        draw.text(((width - (line_bounds[2] - line_bounds[0])) / 2, body_y), line, fill='#52645a', font=body_font)
        body_y += 46

    buffer = BytesIO()
    image.save(buffer, format='PNG', dpi=(300, 300), optimize=True)
    response = HttpResponse(buffer.getvalue(), content_type='image/png')
    response['Content-Disposition'] = 'inline; filename="qr-mi-tienda.png"'
    response['Cache-Control'] = 'private, no-store, max-age=0'
    return response

def get_precio_envios(id_company):
    try:
        precio = Precio_envio.objects.get(company_id = int(id_company))
    except:
        precio = False
    return precio

def precio_envio(request, id_company):
    company = get_object_or_404(Company, id=int(id_company))
    if request.method == 'POST':
        # Buscar si ya existe un registro de precio de envío para la compañía
        precio = Precio_envio.objects.filter(company=company).first()
        if precio:
            # Si ya existe, editar la información existente
            form_precio = PrecioForm(request.POST, instance=precio)
            if form_precio.is_valid():
                form_precio.save()
                return JsonResponse({'success': 'Precio de envío actualizado con éxito.'})
            else:
                return JsonResponse({'errors': form_precio.errors.get_json_data()})
        else:
            # Si no existe, crear un nuevo registro
            form_precio = PrecioForm(request.POST)
            if form_precio.is_valid():
                obj = form_precio.save(commit=False)
                obj.company = company
                obj.save()
                return JsonResponse({'success': 'Precio de envío registrado con éxito.'})
            else:
                return JsonResponse({'errors': form_precio.errors.get_json_data()})

def mostrar_precio(request, id_company):
    precio = Precio_envio.objects.get(company_id = int(id_company))
    return render(request, 'configuraciones/mostrar_precio.html',{'precio':precio})

def buscar_orden(request, id_company):
    if request.method == 'POST':
        pedidos = None
        cod = int(request.POST['codigo_orden'])
        if Orden.objects.filter(id=cod, company_id=int(id_company)).exists():
            orden = Orden.objects.get(id=cod)
            pedidos = Pedido.objects.filter(orden_id=orden.id).select_related('product')
        else:
            orden, precio_envio = None, None
        return render(request, 'reportes/buscar_orden.html', {'orden':orden, 'pedidos':pedidos})

def reportByRange(request, id_company):
    if request.method == 'POST':
        print(request.POST['startDate'], type(request.POST['startDate']))
        inicio = datetime.strptime(request.POST['startDate'], '%d-%m-%Y')
        #print(datetime.strftime(inicio, '%Y-%m-%d')) 
        final = datetime.strptime(request.POST['endDate'], '%d-%m-%Y')
        ordenes = Orden.objects.filter(company_id = int(id_company), date_joined__range=(datetime.strftime(inicio, '%Y-%m-%d'), datetime.strftime(final, '%Y-%m-%d')))
        return render(request, 'reportes/reportByRangeOrden.html', {'ordenes':ordenes})

def inventarioProductos(request, id_company):
    criterio = request.POST.get('criterio', 'todos')

    productos = Product.objects.filter(company_id=id_company).select_related('category').annotate(
        stock_actual=ExpressionWrapper(F('stock') - F('salida'), output_field=IntegerField())
    )

    if criterio == "con_stock":
        productos = productos.filter(stock_actual__gt=0)
    elif criterio == "agotados":  # aquí corregí el nombre
        productos = productos.filter(stock_actual__lte=0)

    return render(
        request,
        'reportes/inventarioProductos.html',
        {
            'criterio': criterio,
            'id_company': id_company,
            'productos': productos.order_by('category__name', '-id'),
        },
    )

def reporte_form(request, id_company, criterio):
    form = formProducto()
    
    return render(request, "reportes/reporte_form.html", {
        "company_id":id_company,
        "form": form,
        "criterio":criterio
    })

def reporte_inventario(request, id_company, criterio):
    """
    Genera un PDF de inventario de productos usando WeasyPrint 
    con los estilos de Bootstrap embebidos en el PDF inline (no desde link).
    """
    if request.method == 'GET':
        seleccionados = [key for key, value in request.GET.items() if value == "on"]

        # Atributos siempre incluidos, ajustes rápidos en memoria
        por_defecto = {"image", "name", "stock_actual"}
        seleccionados_set = set(seleccionados)
        seleccionados_set.update(por_defecto)
        # Reordenar: por defecto primero, luego el resto en orden alfa
        seleccionados_final = list(por_defecto) + sorted(seleccionados_set - por_defecto)

        productos_query = Product.objects.filter(company_id=id_company).select_related('category').only(
            'id', 'category__name', 'stock', 'salida', 'name', 'image',
            *(campo for campo in seleccionados_final if campo not in {'stock_actual', 'category__name', 'category'}),
        )

        # Solo hacer la annotation después del filtrado relevante
        productos_query = productos_query.annotate(
            stock_actual=ExpressionWrapper(F('stock') - F('salida'), output_field=IntegerField())
        )

        if criterio == "con_stock":
            productos_query = productos_query.filter(stock_actual__gt=0)
        elif criterio == "agotados":
            productos_query = productos_query.filter(stock_actual__lte=0)

        productos = productos_query.order_by('category__name', '-id')

        # Embeder los estilos de Bootstrap directamente en el HTML
        from django.templatetags.static import static
        import os

        # Buscar el archivo de bootstrap en el sistema de archivos
        from django.conf import settings
        bootstrap_path = os.path.join(settings.BASE_DIR,'app','catalog', 'static', 'assets', 'vendor', 'bootstrap', 'css', 'bootstrap.min.css')
        if os.path.exists(bootstrap_path):
            with open(bootstrap_path, 'r', encoding='utf-8') as f:
                bootstrap_css = f.read()
        else:
            bootstrap_css = ''  # fallback: sin estilos si no existe

        # Renderizar el HTML, insertando el CSS de bootstrap in-line
        html = render_to_string("reportes/reporte_inventario_pdf.html", {
            'productos': productos,
            'seleccionados': seleccionados_final,
            'bootstrap_css': bootstrap_css,
        })

        response = HttpResponse(content_type="application/pdf")
        response["Content-Disposition"] = "inline; filename=reporte_inventario.pdf"

        font_config = FontConfiguration()
        HTML(string=html, base_url=request.build_absolute_uri()).write_pdf(
        response,
        stylesheets=[
            CSS(filename=bootstrap_path)
        ],
        font_config=font_config
    )
        print(bootstrap_path)
        print(os.path.exists(bootstrap_path))
        print(len(bootstrap_css))
        return response

def add_avisos(request, id_company):
    company = get_object_or_404(Company, id=int(id_company))
    aviso_existente = Aviso.objects.filter(company=company).first()
    if request.method == 'POST':
        if aviso_existente:
            # Si ya existe, editar el registro existente
            form_aviso = Form_avisos(request.POST, instance=aviso_existente)
            if form_aviso.is_valid():
                aviso_actualizado = form_aviso.save()
                return JsonResponse({'success': 'Aviso actualizado correctamente.', 'avisos': aviso_actualizado.toJSON()})
            else:
                return JsonResponse({'error': 'Error al actualizar, intente nuevamente.', 'form_errors': form_aviso.errors})
        else:
            # Si no existe, crear uno nuevo
            form_aviso = Form_avisos(request.POST)
            if form_aviso.is_valid():
                nuevo_aviso = form_aviso.save(commit=False)
                nuevo_aviso.company = company
                nuevo_aviso.save()
                return JsonResponse({'success': 'Registro Exitoso.', 'avisos': nuevo_aviso.toJSON()})
            else:
                return JsonResponse({'error': 'Error al registrar, intente nuevamente.', 'form_errors': form_aviso.errors})

def get_opciones(request, id_company):
    avisos = Aviso.objects.filter(company_id = int(id_company))
    return render(request, 'notificaciones/get_opciones.html', {'avisos':avisos})

def del_precio(request, id_precio):
    precio = get_object_or_404(Precio_envio, id = int(id_precio))
    if request.method == 'POST':
        precio.delete()
        return JsonResponse({'success':"Se Borro el registro. "})
    return render(request, 'notificaciones/del_precio.html', {'precio':precio})

def banco_envio(request, id_company):
    company = get_object_or_404(Company, id=int(id_company))
    # Buscar si ya hay un registro de Banco asociado a la compañía
    banco_existente = Banco.objects.filter(company_id=company.id).first()
    
    if request.method == 'POST':
        if banco_existente:
            # Si ya existe, editar ese registro
            form_ban = FormBanco(request.POST, request.FILES, instance=banco_existente)
        else:
            # Si no existe, crear uno nuevo
            form_ban = FormBanco(request.POST, request.FILES)

        if form_ban.is_valid():
            formulario = form_ban.save(commit=False)
            formulario.company_id = company.id
            formulario.save()
            if banco_existente:
                return JsonResponse({'success': 'La información bancaria fue actualizada correctamente.'})
            else:
                return JsonResponse({'success': 'Registro Exitoso.'})
        else:
            return JsonResponse({'error': 'Error intente nuevamente.', 'form_errors': form_ban.errors})

def infor_banco(request, id_company):
    banco = Banco.objects.filter(company_id = int(id_company))
    return render(request, 'notificaciones/infor_banco.html', {'banco':banco})

def del_infor_banco_by_company(request, id_banco):
    banco = get_object_or_404(Banco, id = int(id_banco))
    if request.method == 'POST':
        banco.delete()
        return JsonResponse({'success':"Se Borro el registro. "})
    return render(request, 'notificaciones/del_infor_banco_by_company.html', {'banco':banco})

def eliminar_opciones(request, id_aviso):
    aviso = get_object_or_404(Aviso, id = int(id_aviso))
    if request.method == 'POST':
        aviso.delete()
        return JsonResponse({'success':"Se Borro el registro. "})
    return render(request, 'notificaciones/eliminar_opciones.html', {'aviso':aviso})

def print_orden(request, id_company, id_orden):
    tipo = request.GET.get('tipo', 'ticket')  # 👈 por defecto ticket

    try:
        orden = Orden.objects.select_related('company', 'client').get(
            id=id_orden,
            company_id=id_company
        )
    except Orden.DoesNotExist:
        raise Http404("Orden no encontrada")

    pedidos = Pedido.objects.filter(orden=orden).select_related('product')
    sucursal = get_address(id_company)

    precio_envio = orden.total - orden.subtotal
    context = {
        'orden': orden,
        'company': orden.company,
        'pedidos': pedidos,
        'precio_envio': precio_envio,
        'sucursal': sucursal,
    }
    # Elegir template según tipo
    if tipo == 'factura':
        template = "reportes/report_order_pdf.html"
    else:
        template = "reportes/ticket_pdf.html"

    html = render_to_string(template, context, request=request)
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{tipo}_orden_{orden.id}.pdf"'

    font_config = FontConfiguration()
    HTML(string=html).write_pdf(response, font_config=font_config)
    return response

def like_company(request, id_company, id_orden, id_cliente):
    if request.method == 'POST':
        lik = Like()
        lik.like = int(request.POST['like'])
        lik.company_id = int(id_company)
        lik.client_id = int(id_cliente)
        lik.orden_id = int(id_orden)
        lik.save()
        ruta = request.build_absolute_uri(f'{get_company(id_company).get_meta_url()}/')
        print(ruta)
        return JsonResponse({'success':'Muchas gracias por su preserencia','ruta:':ruta})
    else:
        if Like.objects.filter(company_id=id_company, orden_id=id_orden, client_id=id_cliente).exists():
            ruta = request.build_absolute_uri(f'{get_company(id_company).get_meta_url()}/')
            dic = {
                'categorias':categorys_from_productos(productosDeCatalogo(request, id_company)),
                'total_compra':sum(item['cantidad'] for item in request.session['compra']),
                't_pago':calcular_pago(request),
                'company':get_company(id_company),
                'aviso':optener_avisos_by_company(id_company),
                'id_orden':id_orden,
                'id_cliente':id_cliente,
                'like':'Muchas gracias por su preferencia',
                'ruta:':ruta,
                'address':get_address(id_company)
            }
            return render(request, 'notificaciones/like_company.html', dic)

        else:

            dic = {
                'categorias':categorys_from_productos(productosDeCatalogo(request, id_company)),
                'productos':productosDeCatalogo(request, id_company),
                'total_compra':sum(item['cantidad'] for item in request.session['compra']),
                't_pago':calcular_pago(request),
                'company':get_company(id_company),
                'aviso':optener_avisos_by_company(id_company),
                'id_orden':id_orden,
                'id_cliente':id_cliente,
                'address':get_address(id_company)
            }
            return render(request, 'notificaciones/like_company.html', dic)


def productosDeCatalogo(request ,id_company):
    productos = Product.objects.filter(stock__gt=0, company_id=int(id_company)).order_by('-id')
    page = request.GET.get('page',1)
    try: 
        paginator = Paginator(productos, 10)
        productos = paginator.page(page)
    except:
        raise Http404
    return productos

def add_condiciones(request, id_company):
    company = get_object_or_404(Company, id=int(id_company))
    if request.method == 'POST':
        try:
            condicion_existente = Condicion.objects.filter(company_id=int(id_company)).first()
            regla = request.POST.get('regla', '').strip()
            if condicion_existente:
                # Si ya existe, permitir edición
                condicion_existente.regla = regla
                condicion_existente.save()
                return JsonResponse({'success': 'Condición actualizada correctamente.'})
            else:
                # Si no existe, registrar nueva
                c = Condicion()
                c.company_id = int(id_company)
                c.regla = regla
                c.save()
                return JsonResponse({'success': 'Registro exitoso.'})
        except Exception as e:
            return JsonResponse({'error': f'Error al guardar la condición: {str(e)}'})

def get_condiciones(request, id_company):
    try:
        reglas = Condicion.objects.filter(company_id = int(id_company))
    except:
        reglas = False
    return render(request, 'notificaciones/get_condiciones.html', {'reglas':reglas})

def delete_regla(request, id_regla):
    regla = get_object_or_404(Condicion, id = int(id_regla))
    if request.method == 'POST':
        regla.delete()
        return JsonResponse({'success':"Se Borro el registro. "})
    return render(request, 'notificaciones/delete_reglas.html', {'regla':regla})

def send_suscripcion_mail(email_user, url_tienda, company):
    mail = create_mail_suscripcion(
        email_user,
        'Bienvenido a ' + company.name.title(),
        'notificaciones/sucripcion_user_email.html',
        {
            'email_user': email_user,
            'url_tienda':url_tienda,
            'company':company
        }
    )
    mail.send(fail_silently=False)

def create_mail_suscripcion(user_mail, subject, template_name, context):
    template = get_template(template_name)
    content = template.render(context)

    message = EmailMultiAlternatives(
        subject=subject,
        body='',
        from_email=settings.EMAIL_HOST_USER,
        to=[user_mail]
    )

    message.attach_alternative(content, 'text/html')
    return message

def suscribirse(request, id_company):
    company = get_object_or_404(Company, id = int(id_company))
    url_tienda = request.build_absolute_uri(f'{company.get_meta_url()}/')
    try:  
        if request.method == 'POST':
            c = Suscripcion()
            c.company_id = int(id_company)
            c.email = request.POST['email']
            c.save()
            thread = threading.Thread(target=send_suscripcion_mail, args=(request.POST['email'].strip(),url_tienda, company))
            thread.start()
            return JsonResponse({'success':'¡Gracias por suscribirte! Revisa tu correo(todos), te enviamos un descuento para tu compra.'})
    except:
        return JsonResponse({'error':'El email ya está suscrito.'})
    
def add_cupon(request, id_company):
    company = get_object_or_404(Company, id = int(id_company))
    try:  
        if request.method == 'POST':
            form = FormCupon(request.POST, instance=company)
            c = Cupon()
            c.codigo = request.POST['codigo'].strip()
            c.descuento = int(request.POST['descuento'])
            c.company_id = int(id_company)
            c.save()
            return JsonResponse({'success':'Registro exitoso.'})
    except:
        return JsonResponse({'error':'Ya existe el registro.'})
    
def get_cupom(request, id_company):
    try:
        cupom = Cupon.objects.filter(company_id = int(id_company))
    except:
        cupom = False
    return render(request, 'notificaciones/get_cupom.html', {'cupom':cupom})

def delete_cupom(request, id_cupom):
    cupom = get_object_or_404(Cupon, id = int(id_cupom))
    if request.method == 'POST':
        cupom.delete()
        return JsonResponse({'success':"Se Borro el registro. "})
    return render(request, 'notificaciones/delete_cupom.html', {'cupom':cupom})

def redirigir_tienda(request, slug):
    # Busca el Dominio que coincida con el slug
    dominio_company = get_object_or_404(Dominio, slug=slug)
    # Si quieres mostrar la tienda dentro de tu sistema
    return redirect(f"/{dominio_company.id}/catalogo")

def estadoCompany(request, id_company):
    company = get_object_or_404(Company, id=id_company)
    try:
        slug = company.dominio.slug
        initial_url = request.build_absolute_uri(f'/{slug}/')
    except Dominio.DoesNotExist:
        initial_url = request.build_absolute_uri(f'/{company.id}/catalogo')
    return render(request, 'notificaciones/estadoCompany.html',{'company':company, 'initial_url':initial_url})


def autorizar_orden(request, id_orden):
    if request.method == 'POST':
        autorizada_ahora = False
        with transaction.atomic():
            # El bloqueo hace que solicitudes concurrentes vuelvan a comprobar status
            # después de que la primera termine.
            orden = get_object_or_404(Orden.objects.select_for_update(), id=id_orden)

            if not orden.status:
                pedidos = list(Pedido.objects.filter(orden=orden).select_related('product'))

                # Inventario, estado de autorización y fidelidad se confirman juntos.
                for pedido in pedidos:
                    if not pedido.product.is_service:
                        Product.objects.filter(id=pedido.product_id).update(
                            salida=F('salida') + pedido.cant
                        )

                # Obtener la promoción de fidelidad del negocio.
                try:
                    fidelidad = Fidelidad.objects.get(company_id=orden.company_id)
                except Fidelidad.DoesNotExist:
                    fidelidad = None

                if fidelidad:
                    puntos = calcular_puntos_fidelidad(
                        orden.total,
                        fidelidad
                    )

                    if puntos > 0:
                        cuenta, _ = CuentaPuntos.objects.get_or_create(
                            company_id=orden.company_id,
                            cliente=orden.client,
                        )

                        cuenta = CuentaPuntos.objects.select_for_update().get(
                            company_id=orden.company_id,
                            cliente=orden.client,
                        )

                        cuenta.puntos = F('puntos') + puntos
                        cuenta.cantidad_compras = F('cantidad_compras') + 1

                        cuenta.save(
                            update_fields=[
                                'puntos',
                                'cantidad_compras',
                                'fecha_actualizacion'
                            ]
                        )

                orden.status = True
                orden.save(update_fields=['status'])
                autorizada_ahora = True

        if autorizada_ahora:
            messages.success(request, "La orden fue autorizada exitosamente.")
        return render(
            request,
            'notificaciones/orden_autorizada.html',
            {'orden': orden}
        )

    orden = get_object_or_404(Orden, id=id_orden)
    if orden.status:
        return render(
            request,
            'notificaciones/orden_autorizada.html',
            {'orden': orden}
        )

    return render(
        request,
        'notificaciones/autorizar_orden.html',
        {'orden': orden}
    )

def add_promocion(request, id_company):
    company = get_object_or_404(Company, id=id_company)

    if request.method == 'POST':
        # Verifica si ya existe una promoción para esta empresa
        promocion_existente = Promocion.objects.filter(company=company).first()
        
        if promocion_existente:
            form_promocion = FormPromocion(request.POST, instance=promocion_existente)
        else:
            form_promocion = FormPromocion(request.POST)

        if form_promocion.is_valid():
            promocion = form_promocion.save(commit=False)
            promocion.company = company
            promocion.save()
            if promocion_existente:
                return JsonResponse({'success': 'Promoción actualizada exitosamente.'})
            else:
                return JsonResponse({'success': 'Registro Exitoso.'})
        return JsonResponse({'error': form_promocion.errors})

    return JsonResponse({'error': 'Método no permitido'})
    
def get_promocion(request, id_company):
    print("lego asqui con id: ", id_company)
    try:
        promocion = Promocion.objects.filter(company_id = int(id_company))
    except:
        promocion = False
    print(promocion)
    return render(request, 'notificaciones/get_promocion.html', {'promocion':promocion})

def delete_promocion(request, id_promocion):
    promocion = get_object_or_404(Promocion, id = int(id_promocion))
    if request.method == 'POST':
        promocion.delete()
        return JsonResponse({'success':"Se Borro el registro. "})
    return render(request, 'notificaciones/delete_promocion.html', {'promocion':promocion})

@login_required(login_url='/')
def add_fidelidad(request, id_company):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    # La empresa se resuelve desde el propietario autenticado, nunca desde el POST.
    company = get_company(id_company, request.user)
    fidelidad_existente = Fidelidad.objects.filter(company=company).first()
    iniciar_nueva = bool(fidelidad_existente and fidelidad_existente.fecha_fin < date.today())
    es_activacion_nueva = request.POST.get('activar_nueva') == '1'

    if iniciar_nueva and not es_activacion_nueva:
        return JsonResponse({'error': 'Confirma la activación de una nueva promoción.'}, status=400)
    if es_activacion_nueva and not iniciar_nueva:
        return JsonResponse({'error': 'La promoción actual no ha vencido.'}, status=400)

    if es_activacion_nueva:
        form_fidelidad = FormFidelidad(request.POST, instance=fidelidad_existente)
    elif fidelidad_existente:
        form_fidelidad = FormFidelidad(request.POST, instance=fidelidad_existente)
    else:
        form_fidelidad = FormFidelidad(request.POST)

    if not form_fidelidad.is_valid():
        return JsonResponse({'error': form_fidelidad.errors.get_json_data()}, status=400)

    if es_activacion_nueva and form_fidelidad.cleaned_data['fecha_inicio'] < date.today():
        return JsonResponse({'error': {'fecha_inicio': [{'message': 'La nueva promoción debe iniciar hoy o en una fecha futura.'}]}}, status=400)

    try:
        with transaction.atomic():
            if es_activacion_nueva:
                fidelidad_existente = Fidelidad.objects.select_for_update().get(company=company)
                # Revalidar bajo bloqueo para que dos solicitudes no activen/reseten a la vez.
                if fidelidad_existente.fecha_fin >= date.today():
                    return JsonResponse({'error': 'La promoción ya fue actualizada.'}, status=409)
                form_fidelidad = FormFidelidad(request.POST, instance=fidelidad_existente)
                if not form_fidelidad.is_valid() or form_fidelidad.cleaned_data['fecha_inicio'] < date.today():
                    return JsonResponse({'error': form_fidelidad.errors.get_json_data()}, status=400)
            fidelidad = form_fidelidad.save(commit=False)
            fidelidad.company = company
            if es_activacion_nueva:
                fidelidad.activo = True
            fidelidad.save()
            if es_activacion_nueva:
                CuentaPuntos.objects.filter(company_id=company.id).update(puntos=0, cantidad_compras=0)
    except Exception:
        return JsonResponse({'error': 'No se pudo guardar la promoción. No se reiniciaron los puntos.'}, status=500)

    mensaje = 'Nueva promoción activada y puntos anteriores reiniciados.' if es_activacion_nueva else (
        'Programa de fidelidad actualizado exitosamente.' if fidelidad_existente else 'Registro exitoso.'
    )
    messages.success(request, mensaje)
    return JsonResponse({'success': mensaje})

@login_required(login_url='/')
def ranking_fidelidad(request, id_company):
    company = get_company(id_company, request.user)
    fidelidad = Fidelidad.objects.filter(company=company).first()

    cuentas = (
        CuentaPuntos.objects
        .filter(company=company, puntos__gt=0)
        .select_related('cliente')
        .order_by('-puntos', 'cliente__names')
    )
    return render(request, 'configuraciones/ranking_fidelidad.html', {
        'company': company,
        'fidelidad': fidelidad,
        'cuentas': cuentas,
    })

def get_fidelidad(request, id_company):
    try:
        fidelidad = Fidelidad.objects.filter(company_id = int(id_company))
    except:
        fidelidad = False
    return render(request, 'notificaciones/get_fidelidad.html', {'fidelidad':fidelidad})

@login_required(login_url='/')
def delete_fidelidad(request, id_fidelidad):
    fidelidad = get_object_or_404(Fidelidad, id=id_fidelidad)

    if request.method == 'POST':
        company = get_company(fidelidad.company_id, request.user)

        try:
            with transaction.atomic():
                # Reiniciar los puntos y la cantidad de compras
                # únicamente de esta empresa.
                CuentaPuntos.objects.filter(
                    company_id=company.id
                ).update(
                    puntos=0,
                    cantidad_compras=0
                )

                # Eliminar la promoción.
                fidelidad.delete()

            return JsonResponse({
                'success': 'Se eliminó la promoción y se reiniciaron los puntos anteriores.'
            })

        except Exception:
            return JsonResponse({
                'error': 'No se pudo eliminar la promoción ni reiniciar los puntos.'
            }, status=500)

    return render(
        request,
        'notificaciones/delete_fidelidad.html',
        {'fidelidad': fidelidad}
    )


@login_required
@require_POST
def elegir_ganador(request, id_company):

    ranking = list(
        CuentaPuntos.objects.filter(
            company_id=id_company,
            puntos__gt=0
        ).select_related('cliente')
    )

    if not ranking:
        return JsonResponse({
            'success': False,
            'mensaje': 'No existen clientes con puntos para participar.'
        })

    # Calcular el total de puntos
    total_puntos = sum(item.puntos for item in ranking)

    # Número aleatorio entre 1 y el total de puntos
    numero_ganador = secrets.randbelow(total_puntos) + 1

    acumulado = 0
    ganador = None

    # Determinar el cliente ganador según sus puntos
    for item in ranking:
        acumulado += item.puntos

        if numero_ganador <= acumulado:
            ganador = item
            break

    return JsonResponse({
        'success': True,
        'ganador': {
            'nombre': str(ganador.cliente),
            'celular':  obtener_numero_nacional(ganador.cliente.mobile)
        },
        'puntos': ganador.puntos,
        'total_puntos': total_puntos,
        'participantes': [
            str(item.cliente) for item in ranking
        ]
    })
