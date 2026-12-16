# -*- coding: utf-8 -*-

from odoo import http, fields, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
from odoo.exceptions import AccessError, MissingError, ValidationError
import logging
import werkzeug.urls

_logger = logging.getLogger(__name__)


class PortalAusencias(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        """Añade el contador de ausencias al portal"""
        values = super()._prepare_home_portal_values(counters)
        if 'ausencias_count' in counters:
            HrLeave = request.env['hr.leave']
            ausencias_count = HrLeave.search_count([
                ('employee_id.user_id', '=', request.env.user.id)
            ]) if HrLeave.check_access_rights('read', raise_exception=False) else 0
            values['ausencias_count'] = ausencias_count
        return values

    @http.route(['/my/ausencias', '/my/ausencias/page/<int:page>'], 
                type='http', auth="user", website=True, sitemap=False)
    def portal_my_ausencias(self, page=1, date_begin=None, date_end=None, sortby=None, filterby=None, **kw):
        """Vista principal de ausencias en el portal"""
        values = self._prepare_portal_layout_values()
        HrLeave = request.env['hr.leave']
        
        domain = [('employee_id.user_id', '=', request.env.user.id)]

        # Opciones de ordenamiento
        searchbar_sortings = {
            'date': {'label': _('Fecha'), 'order': 'date_from desc'},
            'name': {'label': _('Descripción'), 'order': 'name'},
            'state': {'label': _('Estado'), 'order': 'state'},
        }
        
        # Opciones de filtrado
        searchbar_filters = {
            'all': {'label': _('Todas'), 'domain': []},
            'draft': {'label': _('Borrador'), 'domain': [('state', '=', 'draft')]},
            'confirm': {'label': _('A Aprobar'), 'domain': [('state', '=', 'confirm')]},
            'validate': {'label': _('Aprobadas'), 'domain': [('state', '=', 'validate')]},
            'refuse': {'label': _('Rechazadas'), 'domain': [('state', '=', 'refuse')]},
        }

        # Valores por defecto
        if not sortby:
            sortby = 'date'
        order = searchbar_sortings[sortby]['order']
        
        if not filterby:
            filterby = 'all'
        domain += searchbar_filters[filterby]['domain']

        # Filtro por fechas
        if date_begin and date_end:
            domain += [('date_from', '>=', date_begin), ('date_from', '<=', date_end)]

        # Contar registros
        ausencias_count = HrLeave.search_count(domain)
        
        # Paginador
        pager = portal_pager(
            url="/my/ausencias",
            url_args={'date_begin': date_begin, 'date_end': date_end, 'sortby': sortby, 'filterby': filterby},
            total=ausencias_count,
            page=page,
            step=self._items_per_page
        )
        
        # Buscar ausencias
        ausencias = HrLeave.search(domain, order=order, limit=self._items_per_page, offset=pager['offset'])
        
        values.update({
            'date': date_begin,
            'ausencias': ausencias,
            'page_name': 'ausencias',
            'default_url': '/my/ausencias',
            'pager': pager,
            'searchbar_sortings': searchbar_sortings,
            'sortby': sortby,
            'searchbar_filters': searchbar_filters,
            'filterby': filterby,
        })
        
        return request.render("hr_leave_portal.portal_my_ausencias", values)

    @http.route(['/my/ausencias/<int:leave_id>'], 
                type='http', auth="user", website=True, sitemap=False)
    def portal_my_ausencia_detail(self, leave_id, access_token=None, **kw):
        """Vista de detalle de una ausencia"""
        try:
            ausencia_sudo = self._document_check_access('hr.leave', leave_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')

        values = self._prepare_portal_layout_values()
        values.update({
            'ausencia': ausencia_sudo,
            'page_name': 'ausencias',
        })
        return request.render("hr_leave_portal.portal_ausencia_detail", values)

    @http.route(['/my/ausencias/nueva'], 
                type='http', auth="user", website=True, sitemap=False)
    def portal_nueva_ausencia(self, **kw):
        """Formulario para crear una nueva ausencia"""
        values = self._prepare_portal_layout_values()
        
        # Obtener empleado del usuario actual
        employee = request.env['hr.employee'].sudo().search([
            ('user_id', '=', request.env.user.id)
        ], limit=1)
        
        if not employee:
            values['error'] = _('No se encontró un empleado asociado a tu usuario.')
            return request.render("hr_leave_portal.portal_nueva_ausencia", values)
        
        # Obtener tipos de ausencia disponibles
        leave_types = request.env['hr.leave.type'].sudo().search([
            '|',
            ('company_id', '=', False),
            ('company_id', '=', request.env.company.id)
        ])
        
        values.update({
            'employee': employee,
            'leave_types': leave_types,
            'page_name': 'ausencias',
        })
        
        return request.render("hr_leave_portal.portal_nueva_ausencia", values)

    @http.route(['/my/ausencias/create'], 
                type='http', auth="user", website=True, methods=['POST'], csrf=True, sitemap=False)
    def portal_create_ausencia(self, **post):
        """Crear una nueva ausencia desde el portal"""
        try:
            # Obtener empleado del usuario actual
            employee = request.env['hr.employee'].sudo().search([
                ('user_id', '=', request.env.user.id)
            ], limit=1)
            
            if not employee:
                return request.redirect('/my/ausencias/nueva?error=no_employee')
            
            # Validar campos requeridos
            if not post.get('holiday_status_id') or not post.get('date_from') or not post.get('date_to'):
                return request.redirect('/my/ausencias/nueva?error=missing_fields')
            
            # Preparar valores
            values = {
                'employee_id': employee.id,
                'holiday_status_id': int(post.get('holiday_status_id')),
                'date_from': post.get('date_from'),
                'date_to': post.get('date_to'),
                'name': post.get('description', 'Solicitud desde portal'),
                'request_date_from': post.get('date_from'),
                'request_date_to': post.get('date_to'),
            }
            
            # Crear la ausencia
            leave = request.env['hr.leave'].sudo().create(values)
            
            # CRÍTICO: Forzar flush para que se ejecuten las validaciones ANTES del redirect
            request.env.cr.flush()
            
            # Redirigir con mensaje de éxito
            return request.redirect('/my/ausencias?message=created')
            
        except ValidationError as e:
            # Capturar errores de validación de Odoo (fechas solapadas, etc.)
            _logger.warning("Error de validación al crear ausencia: %s", str(e))
            
            # Hacer rollback para deshacer la creación
            request.env.cr.rollback()
            
            # Extraer el mensaje de error
            error_msg = str(e.args[0]) if e.args else 'Error de validación'
            
            # Codificar el mensaje para URL
            error_encoded = werkzeug.urls.url_quote(error_msg)
            
            return request.redirect('/my/ausencias/nueva?error=validation&error_message=%s' % error_encoded)
            
        except Exception as e:
            _logger.error("Error al crear ausencia: %s", str(e))
            
            # Hacer rollback en caso de cualquier otro error
            request.env.cr.rollback()
            
            return request.redirect('/my/ausencias/nueva?error=creation_failed')