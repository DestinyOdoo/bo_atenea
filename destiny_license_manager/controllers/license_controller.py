# -*- coding: utf-8 -*-
import hashlib
import json
import logging
import secrets
import uuid
from datetime import datetime
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class LicenseController(http.Controller):
    def _new_request_id(self):
        return uuid.uuid4().hex[:12]

    def _sanitize_request(self, data):
        """Evita persistir secretos en claro en logs de BD."""
        if not isinstance(data, dict):
            return {}
        sensitive = {'api_key', 'token', 'password'}
        out = {}
        for key, value in data.items():
            if key in sensitive:
                out[key] = '***' if value else False
            else:
                out[key] = value
        return out

    def _persist_api_log(
        self,
        request_id,
        endpoint,
        status,
        kwargs_dict,
        start_time,
        client_id=None,
        token_id=None,
        message='',
        error_details=None,
    ):
        """Guarda una fila en license.api.log (no debe romper la API si falla)."""
        try:
            response_time = (datetime.now() - start_time).total_seconds() * 1000
            summary = json.dumps(
                self._sanitize_request(kwargs_dict or {}),
                default=str,
                ensure_ascii=True,
            )
            if len(summary) > 65000:
                summary = summary[:65000] + '...'
            request.env['license.api.log'].sudo().create({
                'request_id': request_id or '',
                'endpoint': endpoint,
                'method': 'POST',
                'status': status,
                'client_id': client_id,
                'token_id': token_id,
                'database_uuid': (kwargs_dict or {}).get('database_uuid'),
                'domain': (kwargs_dict or {}).get('domain'),
                'ip_address': request.httprequest.remote_addr,
                'user_agent': (request.httprequest.headers.get('User-Agent') or '')[:512],
                'message': (message or '')[:4096],
                'error_details': (error_details or '')[:65535] if error_details else False,
                'response_time_ms': response_time,
                'request_summary': summary,
            })
        except Exception as err:
            _logger.error('No se pudo persistir license.api.log: %s', str(err), exc_info=True)

    def _log(self, level, request_id, message, **extra):
        payload = {'request_id': request_id}
        payload.update(extra or {})
        text = f'{message} | {json.dumps(payload, default=str, ensure_ascii=True)}'
        getattr(_logger, level)(text)

    def _normalize_modules(self, modules_data):
        """Normaliza módulos licenciados en lista única."""
        if not modules_data:
            return []
        if isinstance(modules_data, list):
            values = [str(item).strip() for item in modules_data if str(item).strip()]
        else:
            values = [item.strip() for item in str(modules_data).replace(';', ',').split(',') if item.strip()]
        return sorted(set(values))

    def _merge_modules(self, clients):
        """Une módulos de varias licencias para el mismo UUID/dominio."""
        merged = set()
        for client in clients:
            merged.update(self._normalize_modules(client.licensed_modules))
        return sorted(merged)

    def _json_http_response(self, payload, status=200):
        """Respuesta JSON para rutas type=http."""
        body = json.dumps(payload, default=str, ensure_ascii=True)
        return request.make_response(
            body,
            headers=[('Content-Type', 'application/json; charset=utf-8')],
            status=status,
        )

    def _read_json_body(self):
        raw = request.httprequest.data
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode('utf-8'))
            return data if isinstance(data, dict) else {}
        except Exception:
            return None

    def _extract_header_api_key(self):
        """API key de administración: X-API-Key o Authorization: Bearer …"""
        headers = request.httprequest.headers
        key = headers.get('X-API-Key') or headers.get('x-api-key')
        if key:
            return key.strip()
        auth = headers.get('Authorization') or headers.get('authorization') or ''
        if auth.lower().startswith('bearer '):
            return auth[7:].strip()
        return None

    def _check_license_manager_admin_key(self):
        """
        Clave global del servidor (no es la api_key del cliente).
        Configurar en Parámetros del sistema: license.manager.admin_api_key
        """
        expected = request.env['ir.config_parameter'].sudo().get_param(
            'license.manager.admin_api_key'
        )
        provided = self._extract_header_api_key()
        if not expected:
            return False, 'No configurado: ir.config_parameter license.manager.admin_api_key'
        if not provided:
            return False, 'Encabezado requerido: X-API-Key o Authorization: Bearer <clave>'
        try:
            ok = secrets.compare_digest(str(expected), str(provided))
        except Exception:
            ok = False
        if not ok:
            return False, 'API key inválida'
        return True, None

    @http.route(
        '/api/license/admin/client',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
    )
    def admin_create_license_client(self):
        """
        Crea un registro license.client autenticado por API key en cabecera.

        Headers:
            X-API-Key: <clave>   o   Authorization: Bearer <clave>
        Clave del sistema: license.manager.admin_api_key

        Body JSON (ejemplo):
        {
          "client_name": "Mi cliente",
          "client_email": "contacto@empresa.com",
          "database_uuid": "...",
          "domain": "cliente.odoo.com",
          "license_type": "subscription",
          "expiration_date": "2026-12-31",
          "state": "active",
          "module": "modulo_a",
          "modules": ["modulo_b"],
          "activate": true
        }

        state: draft | active | suspended | expired | cancelled (opcional).
        Módulos: licensed_modules, modules (lista o texto) y/o module (un solo nombre);
        se unen y normalizan en licensed_modules.
        """
        start_time = datetime.now()
        request_id = self._new_request_id()
        data = self._read_json_body()
        if data is None:
            return self._json_http_response(
                {'success': False, 'request_id': request_id, 'message': 'JSON inválido'},
                status=400,
            )

        ok, err = self._check_license_manager_admin_key()
        if not ok:
            self._persist_api_log(
                request_id,
                '/api/license/admin/client',
                'failed',
                data,
                start_time,
                message=err or 'No autorizado',
            )
            return self._json_http_response(
                {'success': False, 'request_id': request_id, 'message': err},
                status=401,
            )

        allowed_states = frozenset({
            'draft', 'active', 'suspended', 'expired', 'cancelled',
        })
        allowed_fields = {
            'client_name',
            'client_email',
            'client_phone',
            'company_name',
            'database_uuid',
            'domain',
            'server_info',
            'notes',
            'license_type',
            'start_date',
            'expiration_date',
            'subscription_period',
            'auto_renew',
        }
        vals = {k: data[k] for k in allowed_fields if k in data and data[k] is not None}

        if 'state' in data and data['state'] is not None:
            st = str(data['state']).strip()
            if st not in allowed_states:
                msg = (
                    f'Estado no válido: {st!r}. '
                    f'Valores permitidos: {", ".join(sorted(allowed_states))}'
                )
                self._persist_api_log(
                    request_id,
                    '/api/license/admin/client',
                    'failed',
                    data,
                    start_time,
                    message=msg,
                )
                return self._json_http_response(
                    {'success': False, 'request_id': request_id, 'message': msg},
                    status=400,
                )
            vals['state'] = st

        mod_tokens = []
        for key in ('licensed_modules', 'modules', 'module'):
            v = data.get(key)
            if v is None:
                continue
            if isinstance(v, list):
                mod_tokens.extend(str(x).strip() for x in v if str(x).strip())
            else:
                s = str(v).strip()
                if s:
                    mod_tokens.append(s)
        if mod_tokens:
            merged = set()
            for token in mod_tokens:
                merged.update(self._normalize_modules(token))
            vals['licensed_modules'] = ','.join(sorted(merged))

        lt = vals.get('license_type', 'subscription')
        if vals.get('state') == 'active' and lt == 'subscription' and not vals.get(
            'expiration_date'
        ):
            msg = (
                'Para estado "active" con license_type "subscription" '
                'debe indicarse expiration_date'
            )
            self._persist_api_log(
                request_id,
                '/api/license/admin/client',
                'failed',
                data,
                start_time,
                message=msg,
            )
            return self._json_http_response(
                {'success': False, 'request_id': request_id, 'message': msg},
                status=400,
            )

        required = ('client_name', 'client_email', 'database_uuid', 'domain')
        missing = [f for f in required if not vals.get(f)]
        if missing:
            msg = f'Campos requeridos faltantes: {", ".join(missing)}'
            self._persist_api_log(
                request_id,
                '/api/license/admin/client',
                'failed',
                data,
                start_time,
                message=msg,
            )
            return self._json_http_response(
                {'success': False, 'request_id': request_id, 'message': msg},
                status=400,
            )

        activate = bool(data.get('activate'))
        skip_action_activate = vals.get('state') == 'active'
        License = request.env['license.client'].sudo()
        try:
            record = License.create(vals)
        except Exception as e:
            _logger.exception('admin_create_license_client: create failed')
            self._persist_api_log(
                request_id,
                '/api/license/admin/client',
                'error',
                data,
                start_time,
                message=str(e),
                error_details=str(e),
            )
            return self._json_http_response(
                {
                    'success': False,
                    'request_id': request_id,
                    'message': f'Error al crear licencia: {str(e)}',
                },
                status=400,
            )

        activation_error = None
        if activate and not skip_action_activate:
            try:
                record.action_activate()
            except Exception as e:
                activation_error = str(e)
                _logger.warning(
                    'admin_create_license_client: activación fallida | client_id=%s %s',
                    record.id,
                    activation_error,
                )

        self._persist_api_log(
            request_id,
            '/api/license/admin/client',
            'success',
            data,
            start_time,
            client_id=record.id,
            message='Cliente de licencia creado',
        )
        self._log(
            'info',
            request_id,
            'Admin API: licencia creada',
            client_id=record.id,
            domain=record.domain,
        )

        out = {
            'success': True,
            'request_id': request_id,
            'id': record.id,
            'client_name': record.client_name,
            'database_uuid': record.database_uuid,
            'domain': record.domain,
            'license_type': record.license_type,
            'state': record.state,
            'licensed_modules': record.licensed_modules or '',
            'client_api_key': record.api_key,
            'expiration_date': record.expiration_date.isoformat() if record.expiration_date else None,
            'start_date': record.start_date.isoformat() if record.start_date else None,
            'message': 'Licencia creada correctamente',
        }
        if activation_error:
            out['activation_warning'] = activation_error
        return self._json_http_response(out, status=201)
    
    @http.route('/api/license/validate', type='json', auth='public', methods=['POST'], csrf=False)
    def validate_license(self, **kwargs):
        """
        Endpoint para validar licencias
        
        Parámetros esperados:
        - database_uuid: UUID de la base de datos del cliente
        - domain: Dominio del servidor del cliente
        - api_key: API Key del cliente (opcional si se usa database_uuid)
        - server_info: Información adicional del servidor (opcional)
        
        Retorna:
        - success: True/False
        - token: Token JWT si es exitoso
        - message: Mensaje descriptivo
        - expiration: Fecha de expiración del token
        """
        start_time = datetime.now()
        request_id = self._new_request_id()
        
        try:
            self._log(
                'info',
                request_id,
                'Inicio validacion licencia',
                endpoint='/api/license/validate',
                ip=request.httprequest.remote_addr,
            )
            # Extraer parámetros
            database_uuid = kwargs.get('database_uuid')
            domain = kwargs.get('domain')
            api_key = kwargs.get('api_key')
            server_info = kwargs.get('server_info', {})
            self._log(
                'info',
                request_id,
                'Payload recibido',
                database_uuid=database_uuid,
                domain=domain,
                api_key_present=bool(api_key),
                server_info=server_info,
            )
            
            # Validar parámetros requeridos
            if not database_uuid:
                return self._error_response(
                    None,
                    'database_uuid es requerido',
                    kwargs,
                    start_time,
                    request_id=request_id,
                )

            if not domain:
                return self._error_response(
                    None,
                    'domain es requerido',
                    kwargs,
                    start_time,
                    request_id=request_id,
                )
            
            # Buscar clientes candidatos (se permiten varias licencias por UUID+dominio)
            License = request.env['license.client'].sudo()

            clients = License.browse()
            if api_key:
                clients = License.search([('api_key', '=', api_key)])
            else:
                clients = License.search([
                    ('database_uuid', '=', database_uuid),
                    ('domain', '=', domain),
                ])

            self._log('info', request_id, 'Clientes candidatos encontrados', count=len(clients))
            if not clients:
                return self._error_response(
                    None,
                    'Cliente no encontrado',
                    kwargs,
                    start_time,
                    request_id=request_id,
                )
            
            # Filtrar por UUID+dominio exactos
            matching_clients = clients.filtered(
                lambda c: c.database_uuid == database_uuid and c.domain == domain
            )
            if not matching_clients:
                return self._error_response(
                    clients[:1].id if clients else None,
                    'No hay licencias para el UUID y dominio enviados.',
                    kwargs,
                    start_time,
                    request_id=request_id,
                )
            self._log('info', request_id, 'Clientes con UUID+dominio exactos', count=len(matching_clients))

            # Verificar validez de cada licencia y tomar las activas
            valid_clients = License.browse()
            invalid_messages = []
            for candidate in matching_clients:
                is_valid, message = candidate.check_license_validity(domain)
                if is_valid:
                    valid_clients |= candidate
                else:
                    invalid_messages.append(f'{candidate.client_name}: {message}')

            if not valid_clients:
                return self._error_response(
                    matching_clients[:1].id,
                    'Ninguna licencia activa para este UUID/dominio.',
                    kwargs,
                    start_time,
                    error_details=' | '.join(invalid_messages) if invalid_messages else None,
                    request_id=request_id,
                )
            self._log(
                'info',
                request_id,
                'Licencias activas encontradas',
                count=len(valid_clients),
                invalid_details=invalid_messages,
            )

            # Token principal (compatibilidad): usar la primera licencia válida
            primary_client = valid_clients[0]
            Token = request.env['license.token'].sudo()
            token_record = Token.generate_token(
                client_id=primary_client.id,
                domain=domain,
                database_uuid=database_uuid,
                validity_days=15
            )
            merged_modules = self._merge_modules(valid_clients)
            
            # Calcular tiempo de respuesta
            response_time = (datetime.now() - start_time).total_seconds() * 1000
            
            # Registrar validación exitosa
            Validation = request.env['license.validation'].sudo()
            Validation.log_validation(
                client_id=primary_client.id,
                token_id=token_record.id,
                status='success',
                database_uuid=database_uuid,
                domain=domain,
                ip_address=request.httprequest.remote_addr,
                user_agent=request.httprequest.headers.get('User-Agent', ''),
                result_message='Token generado exitosamente',
                request_data=json.dumps(kwargs),
                response_time=response_time
            )
            self._log(
                'info',
                request_id,
                'Validacion exitosa',
                primary_client_id=primary_client.id,
                token_id=token_record.id,
                response_time_ms=response_time,
                modules_count=len(merged_modules),
            )
            self._persist_api_log(
                request_id,
                '/api/license/validate',
                'success',
                kwargs,
                start_time,
                client_id=primary_client.id,
                token_id=token_record.id,
                message='Token generado exitosamente',
            )

            # Respuesta exitosa
            return {
                'success': True,
                'token': token_record.token,
                'message': 'Licencia válida. Token generado exitosamente.',
                'expiration': token_record.expiration_date.isoformat(),
                'license_type': primary_client.license_type,
                'client_name': primary_client.client_name,
                'modules': merged_modules,
                'license_count': len(valid_clients),
                'licensed_modules': primary_client.licensed_modules,
            }
            
        except Exception as e:
            self._log('error', request_id, 'Error en validacion licencia', error=str(e))
            _logger.error(f'Error en validación de licencia: {str(e)}', exc_info=True)
            return self._error_response(
                None,
                f'Error interno del servidor: {str(e)}',
                kwargs,
                start_time,
                error_details=str(e),
                request_id=request_id,
            )
    
    def _error_response(
        self,
        client_id,
        message,
        request_data,
        start_time,
        error_details=None,
        request_id=None,
        endpoint='/api/license/validate',
    ):
        """Genera una respuesta de error y registra la validación fallida"""
        response_time = (datetime.now() - start_time).total_seconds() * 1000
        if request_id:
            self._log(
                'warning',
                request_id,
                'Validacion fallida',
                client_id=client_id,
                result_message=message,
                error_details=error_details,
                response_time_ms=response_time,
            )
        
        # Registrar validación fallida si tenemos client_id
        if client_id:
            try:
                Validation = request.env['license.validation'].sudo()
                Validation.log_validation(
                    client_id=client_id,
                    status='failed',
                    database_uuid=request_data.get('database_uuid'),
                    domain=request_data.get('domain'),
                    ip_address=request.httprequest.remote_addr,
                    user_agent=request.httprequest.headers.get('User-Agent', ''),
                    result_message=message,
                    error_details=error_details or message,
                    request_data=json.dumps(request_data),
                    response_time=response_time
                )
            except Exception as e:
                _logger.error(f'Error al registrar validación fallida: {str(e)}')

        if request_id:
            self._persist_api_log(
                request_id,
                endpoint,
                'failed' if client_id else 'error',
                request_data,
                start_time,
                client_id=client_id,
                message=message,
                error_details=error_details,
            )

        return {
            'success': False,
            'token': None,
            'message': message,
            'error': error_details or message
        }
    
    @http.route('/api/license/verify', type='json', auth='public', methods=['POST'], csrf=False)
    def verify_token(self, **kwargs):
        """
        Endpoint para verificar si un token es válido
        
        Parámetros:
        - token: Token JWT a verificar
        
        Retorna:
        - valid: True/False
        - message: Mensaje descriptivo
        - payload: Datos del token si es válido
        """
        start_time = datetime.now()
        request_id = self._new_request_id()
        try:
            token = kwargs.get('token')
            self._log('info', request_id, 'Inicio verificacion token', endpoint='/api/license/verify')
            
            if not token:
                self._persist_api_log(
                    request_id,
                    '/api/license/verify',
                    'failed',
                    kwargs,
                    start_time,
                    message='Token es requerido',
                )
                return {
                    'valid': False,
                    'message': 'Token es requerido'
                }
            
            Token = request.env['license.token'].sudo()
            is_valid, result = Token.validate_token(token)
            
            if is_valid:
                self._log('info', request_id, 'Token valido')
                client_id = None
                token_id = None
                try:
                    sub = result.get('sub')
                    if sub:
                        client_id = int(sub)
                    th = hashlib.sha256(token.encode()).hexdigest()[:32]
                    token_rec = Token.search([('token_hash', '=', th)], limit=1)
                    if token_rec:
                        token_id = token_rec.id
                except Exception:
                    pass
                self._persist_api_log(
                    request_id,
                    '/api/license/verify',
                    'success',
                    kwargs,
                    start_time,
                    client_id=client_id,
                    token_id=token_id,
                    message='Token válido',
                )
                return {
                    'valid': True,
                    'message': 'Token válido',
                    'payload': result
                }
            else:
                self._log('warning', request_id, 'Token invalido', detail=result)
                self._persist_api_log(
                    request_id,
                    '/api/license/verify',
                    'failed',
                    kwargs,
                    start_time,
                    message=str(result),
                )
                return {
                    'valid': False,
                    'message': result
                }
                
        except Exception as e:
            self._log('error', request_id, 'Error en verificacion token', error=str(e))
            _logger.error(f'Error en verificación de token: {str(e)}', exc_info=True)
            self._persist_api_log(
                request_id,
                '/api/license/verify',
                'error',
                kwargs,
                start_time,
                message=f'Error al verificar token: {str(e)}',
                error_details=str(e),
            )
            return {
                'valid': False,
                'message': f'Error al verificar token: {str(e)}'
            }
    
    @http.route('/api/license/info', type='json', auth='public', methods=['POST'], csrf=False)
    def get_license_info(self, **kwargs):
        """
        Endpoint para obtener información de una licencia
        
        Parámetros:
        - database_uuid: UUID de la base de datos
        - api_key: API Key del cliente
        
        Retorna:
        - success: True/False
        - license_info: Información de la licencia
        """
        start_time = datetime.now()
        request_id = self._new_request_id()
        try:
            database_uuid = kwargs.get('database_uuid')
            api_key = kwargs.get('api_key')
            self._log(
                'info',
                request_id,
                'Inicio consulta informacion licencia',
                endpoint='/api/license/info',
                database_uuid=database_uuid,
                api_key_present=bool(api_key),
            )
            
            if not database_uuid and not api_key:
                self._persist_api_log(
                    request_id,
                    '/api/license/info',
                    'failed',
                    kwargs,
                    start_time,
                    message='database_uuid o api_key es requerido',
                )
                return {
                    'success': False,
                    'message': 'database_uuid o api_key es requerido'
                }
            
            License = request.env['license.client'].sudo()
            
            if api_key:
                clients = License.search([('api_key', '=', api_key)])
            else:
                clients = License.search([('database_uuid', '=', database_uuid)])

            if not clients:
                self._log('warning', request_id, 'Cliente no encontrado en /info')
                self._persist_api_log(
                    request_id,
                    '/api/license/info',
                    'failed',
                    kwargs,
                    start_time,
                    message='Cliente no encontrado',
                )
                return {
                    'success': False,
                    'message': 'Cliente no encontrado'
                }

            if database_uuid:
                clients = clients.filtered(lambda c: c.database_uuid == database_uuid)

            active_clients = clients.filtered(lambda c: c.state == 'active')
            reference_client = active_clients[:1] or clients[:1]
            modules = self._merge_modules(active_clients or clients)
            licenses = []
            for client in clients:
                licenses.append({
                    'id': client.id,
                    'client_name': client.client_name,
                    'license_type': client.license_type,
                    'state': client.state,
                    'domain': client.domain,
                    'start_date': client.start_date.isoformat() if client.start_date else None,
                    'expiration_date': client.expiration_date.isoformat() if client.expiration_date else None,
                })

            self._persist_api_log(
                request_id,
                '/api/license/info',
                'success',
                kwargs,
                start_time,
                client_id=reference_client.id,
                message='Información obtenida',
            )
            return {
                'success': True,
                'license_info': {
                    'client_name': reference_client.client_name,
                    'license_type': reference_client.license_type,
                    'state': reference_client.state,
                    'start_date': reference_client.start_date.isoformat() if reference_client.start_date else None,
                    'expiration_date': reference_client.expiration_date.isoformat() if reference_client.expiration_date else None,
                    'domain': reference_client.domain,
                    'modules': modules,
                    'last_validation': reference_client.last_validation.isoformat() if reference_client.last_validation else None,
                    'license_count': len(clients),
                    'licenses': licenses,
                },
            }
            
        except Exception as e:
            self._log('error', request_id, 'Error al obtener info licencia', error=str(e))
            _logger.error(f'Error al obtener info de licencia: {str(e)}', exc_info=True)
            self._persist_api_log(
                request_id,
                '/api/license/info',
                'error',
                kwargs,
                start_time,
                message=f'Error al obtener información: {str(e)}',
                error_details=str(e),
            )
            return {
                'success': False,
                'message': f'Error al obtener información: {str(e)}'
            }