# BackOffice Quotation Extended

Módulo Odoo 17 que permite publicar una **propuesta HTML** (ZIP con HTML + assets) asociada a una cotización (`sale.order`) en una URL pública de Odoo, con acceso al portal para ver/aceptar la cotización.

## Instalación

1. Copiar `bo_quotation_extended` en el addons path.
2. Actualizar lista de aplicaciones e instalar **BackOffice Quotation Extended**.
3. Dependencias: `sale_management`, `portal`, `mail`.

## Uso rápido

1. Abrir una cotización (`draft` / `sent`).
2. Pestaña **Propuesta HTML** / **HTML Proposal**.
3. Subir un ZIP con el micrositio.
4. Pulsar **Procesar ZIP**.
5. Compartir la **URL pública** o enviar la cotización por correo (el link se añade al cuerpo del email).

## Formato del ZIP (compatible con ateneaV6)

Estructura típica:

```text
atenea/
  CotizacionAtenea.html
  assets/
    logo-cliente.png
    logo-empresa.png
```

Reglas:

- Se ignora `__MACOSX/`, `.DS_Store`, etc.
- Si el ZIP tiene **una sola carpeta raíz** (p. ej. `atenea/`), se trata como root del sitio.
- Entrada HTML (en este orden):
  1. `index.html` / `Index.html` en la raíz del contenido útil.
  2. Si hay **un solo** `.html` en la raíz → se usa (p. ej. `CotizacionAtenea.html`).
  3. Si hay varios → el primero alfabético.
- Assets con **rutas relativas** (no `file://` ni absolutas del disco).
- Extensiones permitidas: html, css, js, png, jpg, jpeg, gif, svg, webp, woff/woff2, pdf, etc.
- Tamaño máximo: 50 MB / 500 archivos.

## URL pública

Tras procesar:

```text
{web.base.url}/quotation/{token}/
```

Los assets se sirven en:

```text
/quotation/{token}/assets/logo.png
```

## CTA hacia el portal Odoo

Al servir el HTML se inyecta una barra fija con:

- **Ver cotización en Odoo** → `/my/orders/<id>?access_token=...`
- **Aceptar cotización en Odoo** → misma URL (flujo nativo del portal)

No se modifica el ZIP en disco de forma destructiva: la inyección es al vuelo.

## Correo de cotización

Al generar el email de `sale.order` (plantillas de cotización), si el paquete está en estado **Ready**, se añade un bloque con el enlace a la propuesta HTML.

## Seguridad

- Token opaco (`secrets.token_urlsafe`).
- Anti Zip Slip (`..`, rutas absolutas).
- Sin listado de directorios.
- Cotizaciones canceladas no se sirven.
- Solo extensiones permitidas.

## Grupos

Categoría **Quotation Extended**:

- **User** (implica vendedor)
- **Manager**

## Autor

BackOffice SAS — https://boffice.cloud
