# Control de calidad — BackOffice CRM Dashboard

**Módulo:** `bo_crm_dashboard`  
**Versión a validar:** `17.0.1.0.0`  
**Autor:** BackOffice SAS  
**Odoo:** 17.0  
**Depende de:** `sale_management`, `sale_crm`, `crm`, `bo_quotation_extended`

Instructivo de QA. El uso diario está en `Manual_usuario.md`.

---

## 1. Cómo instalar

```bash
odoo-bin -d NOMBRE_BD -i bo_crm_dashboard --stop-after-init
```

1. Usuario con **Ventas / Usuario** (el responsable, con **Ventas / Administrador**).
2. Idioma español cargado para ver **Pipeline comercial**, **Capex**, **Caliente**.
3. Al menos una oportunidad con cotización.

---

## 2. Configuración

| Qué | Dónde | Resultado |
|-----|--------|-----------|
| Tipos iniciales | Ventas → Configuración → Tipos de proyecto | Desarrollo, Consultoría, Formación, Operación / Fee |
| Crear un tipo nuevo | Misma pantalla | Aparece en la cotización |
| Etapa caliente | CRM → Etapas → Grupo del dashboard = Caliente | Esas oportunidades entran como Caliente |
| Etapa activa | Grupo del dashboard = Activo, etapa ganada o pedido confirmado | Entran como Activo, no como Aprobado |
| ZIP de propuesta | Pestaña HTML Proposal | El enlace se ve en Pipeline comercial |

Sin **Ventas / Usuario** no aparece el menú Dashboard.

---

## 3. Reglas que QA debe respetar

1. El enlace de la propuesta no se captura a mano. Sale del ZIP.
2. Borrador sin etapa caliente no entra al tablero.
3. Cotización enviada entra como Caliente aunque la etapa no tenga grupo.
4. Pedido confirmado o etapa ganada entra como Aprobado, salvo que el grupo sea Activo.
5. Oportunidad perdida o cotización cancelada entra como Perdido.
6. Si hay Capex u Opex, el valor del tablero es el gran total. Si no, el monto sin impuestos.
7. La comisión de la tarjeta suma todo el pipeline, no solo lo aprobado.
8. El ciclo usa la fecha de cierre de la oportunidad, no la fecha prevista.

---

## 4. Plan de pruebas

### A. Instalación y menú

| ID | Paso | Esperado |
|----|------|----------|
| A1 | Instalar `bo_crm_dashboard` | Sin error |
| A2 | Ventas | Existe **Dashboard** |
| A3 | Configuración | Existe **Tipos de proyecto** con 4 registros |
| A4 | Usuario sin ventas | No ve el menú |

### B. Pestaña de la cotización

| ID | Paso | Esperado |
|----|------|----------|
| B1 | Abrir cotización | Pestaña **Pipeline comercial** con Propuesta, Inversión, Comisión y Resultado |
| B2 | Capex 100, Opex 10, meses 3, comisión 10 % | Total Opex 30, gran total 130, comisión 13 |
| B3 | Costo 40 y otras comisiones 5 | Utilidad 130 − 40 − 13 − 5 = 72 |
| B4 | Fecha de primer envío y oportunidad ganada con fecha de cierre | Ciclo = diferencia en días |
| B5 | Procesar ZIP | El enlace público aparece en Pipeline comercial |
| B6 | Crear tipo de proyecto nuevo | Se puede elegir en la cotización |

### C. Etapas

| ID | Paso | Esperado |
|----|------|----------|
| C1 | Etapa con grupo Caliente, cotización borrador | Tablero: Caliente |
| C2 | Cotización enviada, etapa sin grupo | Tablero: Caliente |
| C3 | Confirmar pedido, etapa ganada sin grupo | Tablero: Aprobado |
| C4 | Misma ganada con grupo Activo | Tablero: Activo, no suma en ventas aprobadas |
| C5 | Marcar oportunidad perdida | Tablero: Perdido |
| C6 | Borrador sin grupo | No aparece |

### D. Tablero

| ID | Paso | Esperado |
|----|------|----------|
| D1 | Abrir Ventas → Dashboard | Franja, 8 tarjetas, top 5, dona, país, tipo y tabla |
| D2 | Cotización sin Capex ni Opex | Usa el monto sin impuestos |
| D3 | Dos aprobadas del mismo cliente | El top 5 suma el cliente |
| D4 | Clic en una fila | Abre esa cotización |
| D5 | Actualizar | Los cambios de la cotización se reflejan |
| D6 | Tasa de cierre | Aprobadas ÷ total del tablero. Activo no va al numerador |
| D7 | Comisiones | Suma la comisión de calientes, activas, aprobadas y perdidas |

---

## 5. Salida

- [ ] Instalación limpia
- [ ] Pestaña con los cuatro bloques y cálculos correctos
- [ ] Enlace del ZIP visible, sin campo nuevo de URL
- [ ] Tipos de proyecto editables
- [ ] Caliente, Activo, Aprobado y Perdido según la etapa y el estado del pedido
- [ ] Dashboard abre y la fila lleva a la cotización

**Fallo bloqueante:** el módulo no instala, el gran total no respeta Capex + Opex × meses, o una cotización enviada no entra al tablero.
