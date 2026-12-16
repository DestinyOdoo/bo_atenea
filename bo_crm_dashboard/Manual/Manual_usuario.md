# Manual de uso — BackOffice CRM Dashboard

**Módulo:** `bo_crm_dashboard`  
**Versión:** `17.0.1.0.0`  
**Autor:** BackOffice SAS  
**Odoo:** 17.0

El dashboard comercial vive en **Ventas**. Los números salen de la cotización y de la etapa de la oportunidad. No usa Google Sheets.

---

## 1. Dónde entrar

| Qué | Ruta |
|-----|------|
| Tablero | **Ventas → Dashboard** |
| Datos de la propuesta | Cotización → pestaña **Pipeline comercial** |
| Tipos de proyecto | **Ventas → Configuración → Tipos de proyecto** |
| Caliente / Activo | **CRM → Configuración → Etapas → Grupo del dashboard** |
| Enlace de la propuesta | Cotización → pestaña **HTML Proposal** (ZIP). En Pipeline comercial se muestra el enlace ya generado. |

El vendedor ve el dashboard. El responsable de ventas administra los tipos de proyecto.

---

## 2. Antes de cargar oportunidades

1. En **Tipos de proyecto** confirme Desarrollo, Consultoría, Formación y Operación / Fee. Puede crear más.
2. En las etapas del CRM marque **Grupo del dashboard**:
   - **Caliente:** negociación. También entra toda cotización en estado Enviada.
   - **Activo:** ya se ganó y sigue en ejecución.
   - Sin grupo, si la etapa es ganada o el pedido está confirmado, cuenta como **Aprobado**.
   - Oportunidad perdida o cotización cancelada cuenta como **Perdido**.
3. Una cotización en borrador, sin etapa caliente, no aparece en el tablero.

---

## 3. Pestaña Pipeline comercial

Está en la cotización, en cuatro bloques.

### Propuesta

| Campo | Uso |
|-------|-----|
| Fecha de primer envío | Día en que salió la primera versión. Inicio del ciclo. |
| Tipo de proyecto | Catálogo editable. |
| Enlace público | El que deja el ZIP de la propuesta. Solo lectura. |

### Inversión

| Campo | Cálculo |
|-------|---------|
| Capex | Lo escribe el comercial. |
| Opex mensual | Lo escribe el comercial. |
| Meses | Lo escribe el comercial. |
| Total Opex | Opex mensual × meses. |
| Gran total | Capex + total Opex. |

Si Capex y Opex mensual están en cero, el tablero usa el monto sin impuestos de la cotización.

### Comisión

| Campo | Cálculo |
|-------|---------|
| % Comisión | Porcentaje sobre el gran total. |
| Comisión | Gran total × %. |
| Otras comisiones | Monto adicional. |
| Broker | Contacto. |

### Resultado

| Campo | Cálculo |
|-------|---------|
| Costo del proyecto | Lo escribe el comercial. |
| Utilidad | Gran total − costo − comisión − otras comisiones. |
| Ciclo de venta (días) | Fecha de cierre de la oportunidad − fecha de primer envío. |

El ciclo solo tiene valor cuando la oportunidad ya se cerró y hay fecha de primer envío.

---

## 4. Cómo leer el dashboard

La franja negra es el gran total y la cantidad de cotizaciones que entran al pipeline. La barra reparte Aprobado, Caliente y Activo. Perdido entra al total y a la dona, no a la barra.

| Tarjeta | Qué suma |
|---------|----------|
| Ventas aprobadas | Solo Aprobado. |
| Ciclo de venta promedio | Promedio de los aprobados que tienen ciclo. Muestra mínimo, máximo y cuántos cierres entraron. |
| Tasa de cierre | Cantidad de aprobadas ÷ todas las del tablero. Activo no cuenta como cierre. |
| Tasa de cierre por valor | Valor aprobado ÷ gran total. |
| Pipeline caliente / activo | Valor y cantidad de cada grupo. |
| Ticket promedio | Ventas aprobadas ÷ cantidad de aprobadas. |
| Comisiones totales | Suma de la comisión de todo el pipeline. |

Debajo están el top 5 de clientes con ventas aprobadas, la dona por estado, el valor por país (país del cliente) y el valor por tipo de proyecto. La tabla de abajo abre la cotización al hacer clic. El ciclo se ve solo si ya hay días calculados.

**Actualizar** vuelve a leer las cotizaciones.

---

## 5. Qué no hace esta versión

- No importa el Excel histórico.
- No se conecta a Google Sheets.
- No trae la hoja de casos de negocio.
- No filtra por vendedor ni por año.
