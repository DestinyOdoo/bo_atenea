# -*- coding: utf-8 -*-

from odoo import http, fields, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
from odoo.exceptions import AccessError, MissingError, ValidationError
from datetime import date, timedelta
import base64
import logging
import werkzeug.urls

_logger = logging.getLogger(__name__)

GROUP_NOVELTY_PORTAL = 'hr_novelty_portal.group_hr_novelty_portal'


class PortalNovedades(CustomerPortal):

    def _novelty_portal_allowed(self):
        """Usuario interno (HR) o usuario portal con permiso explícito."""
        user = request.env.user
        if user._is_internal():
            return True
        return user.has_group(GROUP_NOVELTY_PORTAL)

    def _prepare_home_portal_values(self, counters):
        """Añade el contador de Novedades al portal"""
        values = super()._prepare_home_portal_values(counters)
        if 'novedades_count' in counters and not self._novelty_portal_allowed():
            values['novedades_count'] = 0
            return values
        if 'novedades_count' in counters:
            HrNovelty = request.env['hr.novelty']
            novedades_count = HrNovelty.search_count([
                ('employee_id.user_id', '=', request.env.user.id)
            ]) if HrNovelty.check_access_rights('read', raise_exception=False) else 0
            values['novedades_count'] = novedades_count
        return values

    @staticmethod
    def _annual_limit_error_message():
        return _('Ya llegaste al límite de permisos para este evento')

    @staticmethod
    def _human_readable_size(size):
        """
        Converts a size in bytes to a human-readable format.
        """
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024:
                return f"{size:.2f} {unit}"
            size /= 1024
        return f"{size:.2f} TB"
        
    @http.route(['/my/novedades', '/my/novedades/page/<int:page>'],
                type='http', auth="user", website=True, sitemap=False)
    def portal_my_novedades(self, page=1, date_begin=None, date_end=None, sortby=None, filterby=None, **kw):
        """Vista principal de novedades en el portal"""
        if not self._novelty_portal_allowed():
            raise AccessError(_('No tiene permiso para acceder a novedades desde el portal.'))
        values = self._prepare_portal_layout_values()
        HrNovelty = request.env['hr.novelty']
        
        domain = [('employee_id.user_id', '=', request.env.user.id)]

        # Opciones de ordenamiento
        searchbar_sortings = {
            'date': {'label': _('Fecha'), 'order': 'start_date desc'},
            'name': {'label': _('Descripción'), 'order': 'name'},
            'state': {'label': _('Estado'), 'order': 'state'},
        }
        
        # Opciones de filtrado
        searchbar_filters = {
            'all': {'label': _('Todas'), 'domain': []},
            'draft': {'label': _('Borrador'), 'domain': [('state', '=', 'draft')]},
            'wait': {'label': _('A Aprobar'), 'domain': [('state', '=', 'wait')]},
            'approved': {'label': _('Aprobadas'), 'domain': [('state', 'in', ('approved','processed'))]},
            'rejected': {'label': _('Rejected'), 'domain': [('state', '=', 'rejected')]},
            'cancel': {'label': _('Cancel'), 'domain': [('state', '=', 'cancel')]},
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
            domain += [('start_date', '>=', date_begin), ('start_date', '<=', date_end)]

        # Contar registros
        novedades_count = HrNovelty.search_count(domain)
        
        # Paginador
        pager = portal_pager(
            url="/my/novedades",
            url_args={'date_begin': date_begin, 'date_end': date_end, 'sortby': sortby, 'filterby': filterby},
            total=novedades_count,
            page=page,
            step=self._items_per_page
        )
        
        # Buscar novedades
        novedades = HrNovelty.search(domain, order=order, limit=self._items_per_page, offset=pager['offset'])
        
        values.update({
            'date': date_begin,
            'novedades': novedades,
            'page_name': 'novedades',
            'default_url': '/my/novedades',
            'pager': pager,
            'searchbar_sortings': searchbar_sortings,
            'sortby': sortby,
            'searchbar_filters': searchbar_filters,
            'filterby': filterby,
        })
        
        return request.render("hr_novelty_portal.portal_my_novedades", values)

    @http.route(['/my/novedades/<int:novelty_id>'],
                type='http', auth="user", website=True, sitemap=False)
    def portal_my_novedad_detail(self, novelty_id, access_token=None, **kw):
        """Vista de detalle de una novedad"""
        if not self._novelty_portal_allowed():
            raise AccessError(_('No tiene permiso para acceder a novedades desde el portal.'))
        try:
            novedad_sudo = self._document_check_access('hr.novelty', novelty_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')

        values = self._prepare_portal_layout_values()
        values.update({
            'novedad': novedad_sudo,
            'page_name': 'novedades',
        })
        return request.render("hr_novelty_portal.portal_novedad_detail", values)

    @http.route(['/my/novedades/nueva'],
                type='http', auth="user", website=True, sitemap=False)
    def portal_nueva_novedad(self, **kw):
        """Formulario para crear una nueva novedad"""
        if not self._novelty_portal_allowed():
            raise AccessError(_('No tiene permiso para acceder a novedades desde el portal.'))
        values = self._prepare_portal_layout_values()
        
        # Obtener empleado del usuario actual
        employee = request.env['hr.employee'].sudo().search([
            ('user_id', '=', request.env.user.id)
        ], limit=1)
        
        if not employee:
            values['error'] = _('No se encontró un empleado asociado a tu usuario.')
            return request.render("hr_novelty_portal.portal_nueva_novedad", values)
        
        # Obtener tipos de novedad disponibles (género + grupo)
        all_events = request.env['hr.novelty.event'].sudo().search([
            ('exhibit_event', '=', True)
        ])
        employee_gender = getattr(employee, 'gender', False)
        employee_group = getattr(employee, 'event_group_id', False)
        novelty_types = all_events.filtered(
            lambda e: (
                (not e.restrict_by_gender or (e.gender and employee_gender and e.gender == employee_gender))
                and (not e.restrict_by_group or (employee_group and employee_group in e.allowed_event_group_ids))
            )
        )
        
        remaining_leaves = getattr(employee, 'remaining_leaves_count', 0) or 0
        values.update({
            'employee': employee,
            'novelty_types': novelty_types,
            'remaining_leaves_count': remaining_leaves,
            'page_name': 'novedades',
        })
        
        return request.render("hr_novelty_portal.portal_nueva_novedad", values)

    @http.route(['/my/novedades/create'],
                type='http', auth="user", website=True, methods=['POST'], csrf=True, sitemap=False)
    def portal_create_novedad(self, **post):
        if not self._novelty_portal_allowed():
            raise AccessError(_('No tiene permiso para acceder a novedades desde el portal.'))
        try:
            # 1. Obtener datos base por si hay que re-renderizar por error
            employee = request.env['hr.employee'].sudo().search([('user_id', '=', request.env.user.id)], limit=1)
            all_events = request.env['hr.novelty.event'].sudo().search([('exhibit_event', '=', True)])
            employee_gender = getattr(employee, 'gender', False) if employee else False
            employee_group = getattr(employee, 'event_group_id', False) if employee else False
            novelty_types = all_events.filtered(
                lambda e: (
                    (not e.restrict_by_gender or (e.gender and employee_gender and e.gender == employee_gender))
                    and (not e.restrict_by_group or (employee_group and employee_group in e.allowed_event_group_ids))
                )
            ) if employee else all_events
            
            # Preparar valores base para la vista en caso de error
            render_values = self._prepare_portal_layout_values()
            remaining_leaves = getattr(employee, 'remaining_leaves_count', 0) or 0 if employee else 0
            render_values.update({
                'employee': employee,
                'novelty_types': novelty_types,
                'remaining_leaves_count': remaining_leaves,
                'page_name': 'novedades',
                'post_data': post, # IMPORTANTE: Aquí devolvemos lo que el usuario escribió
            })

            if not employee:
                return request.redirect('/my/novedades/nueva?error=no_employee')

            start_date_str = post.get('start_date')
            end_date_str = post.get('end_date')
            event_id = post.get('event_id')

            if not event_id or not start_date_str:
                render_values['error_validation'] = _("Por favor, completa todos los campos requeridos.")
                return request.render("hr_novelty_portal.portal_nueva_novedad", render_values)

            novelty_event = request.env['hr.novelty.event'].sudo().browse(int(event_id))
            # Eventos con "Permisos medio tiempo" usan solo la fecha de inicio; end_date puede venir vacío
            if getattr(novelty_event, 'half_time_permission', False) and not end_date_str:
                end_date_str = start_date_str

            if not end_date_str:
                render_values['error_validation'] = _("Por favor, completa todos los campos requeridos.")
                return request.render("hr_novelty_portal.portal_nueva_novedad", render_values)

            # --- VALIDACIONES ---
            today = date.today()
            start_date = fields.Date.from_string(start_date_str)
            end_date = fields.Date.from_string(end_date_str)

            error_msg = False
            # Validación: evento restringido por género debe coincidir con el género del empleado
            employee_gender = getattr(employee, 'gender', False)
            employee_group = getattr(employee, 'event_group_id', False)
            if novelty_event.restrict_by_gender and novelty_event.gender and novelty_event.gender != (employee_gender or False):
                error_msg = _("Este tipo de novedad no está disponible para tu perfil.")
            elif novelty_event.restrict_by_group:
                if not employee_group or employee_group not in novelty_event.allowed_event_group_ids:
                    error_msg = _("Este tipo de novedad no está disponible para tu perfil.")
            if not error_msg and start_date < today:
                error_msg = _("No puedes crear novedades con fecha de inicio anterior a hoy.")
            if not error_msg and novelty_event.is_annual_limit_reached(employee):
                error_msg = self._annual_limit_error_message()
            if not error_msg and (end_date - start_date).days + 1 < 0:
                error_msg = _("La fecha final no puede ser anterior a la inicial.")
            if novelty_event.max_days and novelty_event.max_days > 0:
                duration_days = (end_date - start_date).days + 1
                max_allowed = float(novelty_event.max_days or 0)
                if max_allowed > 0 and duration_days > max_allowed:
                    error_msg = _("La duración excede el máximo permitido (%s días).") % novelty_event.max_days

            if not error_msg and employee.remaining_leaves_count > 0 and novelty_event.name == "Vacaciones" and ((end_date - start_date).days + 1) > employee.remaining_leaves_count:
                error_msg = _("No tienes suficientes días de vacaciones disponibles.")

            # Anticipación configurable en el evento (min_advance_days > 0).
            # Vacaciones: hasta 2 días sin anticipación; si es más de 2 días, aplica el mínimo.
            if not error_msg and novelty_event.min_advance_days > 0:
                duration_days = (end_date - start_date).days + 1
                skip_advance = (
                    novelty_event.name == "Vacaciones" and duration_days <= 2
                )
                if not skip_advance:
                    min_start = today + timedelta(days=novelty_event.min_advance_days)
                    if start_date < min_start:
                        if novelty_event.name == "Vacaciones":
                            error_msg = _(
                                "Para la solicitud de vacaciones mayor a 2 días, la fecha de inicio debe agendarse con al menos %s días de antelación a tu requerimiento."
                            ) % novelty_event.min_advance_days
                        else:
                            error_msg = _(
                                "La fecha de inicio debe agendarse con al menos %s días de antelación."
                            ) % novelty_event.min_advance_days

            # Validación: evitar solapamiento de novedades existentes
            if not error_msg:
                full_start_date_overlap = f"{start_date_str} 00:00:00"
                full_end_date_overlap = f"{end_date_str} 23:59:59"
                overlap_domain = [
                    ('employee_id', '=', employee.id),
                    ('state', 'not in', ['cancel', 'rejected']),
                    ('start_date', '<=', full_end_date_overlap),
                    ('end_date', '>=', full_start_date_overlap),
                ]
                overlapping_novelty = request.env['hr.novelty'].sudo().search(overlap_domain, limit=1)
                if overlapping_novelty:
                    error_msg = _("Ya tienes una novedad que se cruza contra la que estás creando.")

            # VALIDACIÓN DE ADJUNTO
            if novelty_event.is_adjunto_obligatorio:
                file = post.get('attachment')
                if not file or not file.filename:
                    error_msg = _("El archivo adjunto es obligatorio para este tipo de novedad.")

            # Validación: eventos con permisos medio tiempo requieren período (am/pm)
            if not error_msg and getattr(novelty_event, 'half_time_permission', False):
                period = post.get('start_date_period')
                if not period or period not in ('am', 'pm'):
                    error_msg = _("Debes seleccionar si el permiso es para Mañana o Tarde.")

            if error_msg:
                render_values['error_validation'] = error_msg
                return request.render("hr_novelty_portal.portal_nueva_novedad", render_values)

            # ---------------------------
            # Si pasa las validaciones, procedemos a crear
            start_date_str = post.get('start_date')
            end_date_str = post.get('end_date')

            if novelty_event.half_time_permission:
                # unit_half=True, start_date_period=am/pm. Horas: am=13:00-17:00, pm=19:00-23:00
                period = post.get('start_date_period', 'am')
                if period == 'am':
                    full_start_date = f"{start_date_str} 13:00:00"
                    full_end_date = f"{start_date_str} 17:00:00"
                else:
                    full_start_date = f"{start_date_str} 19:00:00"
                    full_end_date = f"{start_date_str} 23:00:00"
                values = {
                    'employee_id': employee.id,
                    'type_id': int(novelty_event.type_id.id),
                    'subtype_id': int(novelty_event.subtype_id.id),
                    'event_id': int(event_id),
                    'start_date': full_start_date,
                    'end_date': full_end_date,
                    'unit_half': True,
                    'start_date_period': period,
                    'description': post.get('description', 'Solicitud desde portal'),
                    'is_eps': True if post.get('incapacity_type') == 'eps' else False,
                    'is_arl': True if post.get('incapacity_type') == 'arl' else False,
                }
            else:
                full_start_date = f"{start_date_str} 13:00:00"
                full_end_date = f"{end_date_str} 23:00:00"
                values = {
                    'employee_id': employee.id,
                    'type_id': int(novelty_event.type_id.id),
                    'subtype_id': int(novelty_event.subtype_id.id),
                    'event_id': int(event_id),
                    'start_date': full_start_date,
                    'end_date': full_end_date,
                    'description': post.get('description', 'Solicitud desde portal'),
                    'is_eps': True if post.get('incapacity_type') == 'eps' else False,
                    'is_arl': True if post.get('incapacity_type') == 'arl' else False,
                }

            if post.get('attachment'):
                file = post.get('attachment')
                attachment_content = file.read()
                support = base64.b64encode(attachment_content)
                values.update({
                    'support': support,
                    'support_name': file.filename,
                    'support_size': self._human_readable_size(len(attachment_content)),
                })

            request.env['hr.novelty'].sudo().create(values)
            return request.redirect('/my/novedades?message=created')
                        
        except Exception as e:
            _logger.error("Error al crear novedad: %s", str(e))
            return request.redirect('/my/novedades/nueva?error=creation_failed')

    def _redirect_with_error(self, message):
        """Método auxiliar para limpiar el código de redirección"""
        error_encoded = werkzeug.urls.url_quote(message)
        return request.redirect('/my/novedades/nueva?error=validation&error_message=%s' % error_encoded)