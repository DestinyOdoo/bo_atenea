# -*- coding: utf-8 -*-
"""
===============================================================================
BACKOFFICE LICENSE CLIENT - SECURITY MODULE
===============================================================================

⚠️  ADVERTENCIA: Este archivo contiene código crítico de seguridad.

🔒 DEBE SER OFUSCADO CON PYARMOR ANTES DE DISTRIBUIR

Este archivo implementa la validación de licencias contra el servidor de
BackOffice. No modifique este archivo o la licencia dejará de funcionar.

===============================================================================
"""

import json
import logging
import requests
import secrets
from datetime import datetime, timedelta
from functools import wraps

_logger = logging.getLogger(__name__)

# ============================================================================
# CONSTANTES DE CONFIGURACIÓN
# ============================================================================

# URLs base del servidor de licencias (sin /web: las rutas HTTP van en la raíz, ej. /api/license/validate)
LICENSE_SERVER_STAGE = 'https://destinyodoo-odoo-destiny-stage-30371417.dev.odoo.com'
LICENSE_SERVER_PRODUCTION = 'https://destinyodoo-odoo-destiny.odoo.com'

# Usar producción por defecto (cambiar a STAGE para pruebas)
LICENSE_SERVER_URL = LICENSE_SERVER_PRODUCTION

# Endpoints
VALIDATE_ENDPOINT = '/api/license/validate'
VERIFY_ENDPOINT = '/api/license/verify'
INFO_ENDPOINT = '/api/license/info'

# Configuración de validación
TOKEN_VALIDITY_DAYS = 15
VALIDATION_GRACE_PERIOD_DAYS = 2  # Periodo de gracia antes de bloquear

# Claves de almacenamiento en ir.config_parameter
KEY_LICENSE_TOKEN = 'backoffice.license.token'
KEY_LICENSE_EXPIRATION = 'backoffice.license.expiration'
KEY_LICENSE_VALIDATED = 'backoffice.license.last_validated'
KEY_DATABASE_UUID_STORED = 'backoffice.license.db_uuid'
KEY_DOMAIN_STORED = 'backoffice.license.domain'
KEY_LICENSE_DATA = 'backoffice.license.data'
KEY_BEARER_TOKEN = 'backoffice.license.bearer_token'
# Mismo ir.config_parameter que usa bo_ia_mp (Authorization Bearer en /api/bo_ia_mp/query/execute).
KEY_TOKEN_IA_BO = 'token.ia.bo'

# Licencias agrupadas por producto (archivo pensado para ser ofuscado)
LICENSE_PACKAGE_MODULES = {
    'payroll_basic': {
        'base_destiny_client',
        'hr_contract_completion_client',
        'hr_contract_extended_client',
        'hr_contract_report_client',
        'hr_curriculum_vitae_client',
        'hr_destiny_client',
        'hr_employee_extended_client',
        'hr_novelty_client',
        'hr_payroll_destiny_client',
        'hr_payslip_special_settlement_client',
        'hr_recruitment_extended_client',
        'ir_attachment_s3_client',
        'partner_destiny_client',
        'postulants_client',
        'recruitment_reason_client',
    },
    'payroll_plus': {
        'hr_payroll_income_withholding_client',
        'hr_novelty_portal_client',
        'hr_employment_certificate_client',
    },
    'survey_partner': {
        'des_partner_survey_send',
        'des_survey_reminder',
    },
    'ai-odoo-assistant': {
        'bo_ia_mp',
    },
}

# Universo de módulos que sí requieren validación de licencia
PROTECTED_MODULES = set().union(*LICENSE_PACKAGE_MODULES.values())

# Tipos que envía el portal RBAC como plan global (cubren todo PROTECTED si no hay lista explícita)
LICENSE_TYPES_FULL_CATALOG = frozenset({'subscription', 'full', 'complete'})
PAYROLL_PLUS_RANGE_KEYS = frozenset({'1_10', '11_100', '101_1000', '1001_I'})


# ============================================================================
# FUNCIONES DE UTILIDAD
# ============================================================================

def _get_config_param(env, key, default=None):
    """Obtiene un parámetro de configuración"""
    return env['ir.config_parameter'].sudo().get_param(key, default=default)


def _set_config_param(env, key, value):
    """Establece un parámetro de configuración"""
    env['ir.config_parameter'].sudo().set_param(key, value)


def ensure_bearer_token(env):
    """
    Garantiza un bearer token persistido (portal de suscripción, query param bearer_token).
    """
    token = _get_config_param(env, KEY_BEARER_TOKEN)
    if not token:
        token = secrets.token_urlsafe(48)
        _set_config_param(env, KEY_BEARER_TOKEN, token)
    return token


def ensure_token_ia_bo(env):
    """
    Crea token.ia.bo una sola vez si no existe (ir.config_parameter KEY_TOKEN_IA_BO).
    Usado por bo_ia_mp en la API HTTP y enviado en la URL del portal de suscripción
    (query param token_ia_bo) para que el RBAC disponga del mismo secreto.
    """
    existing = (_get_config_param(env, KEY_TOKEN_IA_BO) or '').strip()
    if existing:
        return existing
    token = secrets.token_urlsafe(48)
    _set_config_param(env, KEY_TOKEN_IA_BO, token)
    return token


def _get_database_uuid(env):
    """Obtiene el UUID de la base de datos"""
    return _get_config_param(env, 'database.uuid')


def _get_database_domain(env):
    """Obtiene el dominio del servidor"""
    # Intentar obtener de ir.config_parameter
    base_url = _get_config_param(env, 'web.base.url')
    
    if base_url:
        # Extraer dominio de la URL
        from urllib.parse import urlparse
        parsed = urlparse(base_url)
        return parsed.netloc
    
    return None


def _parse_datetime(value):
    """Convierte string ISO, fecha simple o epoch a datetime; None si falla."""
    if value is None or value == '':
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value)
        except Exception:
            return None
    if isinstance(value, str):
        s = value.strip()
        if s.isdigit():
            try:
                return datetime.fromtimestamp(int(s))
            except Exception:
                return None
        try:
            return datetime.fromisoformat(s.replace('Z', '+00:00'))
        except Exception:
            return None
    return None


def _normalize_netloc_for_compare(netloc):
    """Compara dominios de forma estable (mayúsculas, www, puertos 80/443)."""
    if not netloc:
        return ''
    h = str(netloc).strip().lower()
    if h.startswith('http://') or h.startswith('https://'):
        from urllib.parse import urlparse
        h = urlparse(h).netloc or h
    host, sep, port = h.partition(':')
    if sep:
        h = host if port in ('80', '443', '') else f'{host}:{port}'
    else:
        h = host
    if h.startswith('www.'):
        h = h[4:]
    return h


def _normalize_license_records(stored_data):
    """
    Normaliza licencias para soportar formato legacy (1 licencia)
    y formato extendido (múltiples licencias).
    """
    records = []
    data = stored_data.get('license_data') or {}
    if isinstance(data, dict):
        multi = data.get('licenses') or []
        if isinstance(multi, list):
            for item in multi:
                if isinstance(item, dict):
                    records.append(item)
        # Compatibilidad con instalaciones antiguas
        elif stored_data.get('token') and stored_data.get('expiration'):
            records.append({
                'token': stored_data.get('token'),
                'expiration': stored_data.get('expiration'),
                'last_validated': stored_data.get('last_validated'),
                'license_type': data.get('license_type'),
                'client_name': data.get('client_name'),
                'modules': data.get('modules'),
                'licensed_modules': data.get('licensed_modules'),
            })
    return records


def _normalize_modules_list(modules_data):
    """Normaliza módulos licenciados en forma de set[str]."""
    if not modules_data:
        return set()
    if isinstance(modules_data, str):
        return {
            item.strip() for item in modules_data.replace(';', ',').split(',')
            if item.strip()
        }
    if isinstance(modules_data, list):
        return {str(item).strip() for item in modules_data if str(item).strip()}
    return set()


def _summary_from_license_record(record):
    """Campos de cabecera para vistas cuando el estado global no es válido."""
    if not record:
        return {}
    return {
        'license_type': record.get('license_type') or 'N/A',
        'client_name': record.get('client_name') or 'N/A',
        'expiration_date': record.get('expiration') or 'N/A',
        'last_validation': record.get('last_validated') or 'N/A',
    }


def _package_modules_for_license_type(license_type):
    """Resuelve el paquete aunque el servidor envíe mayúsculas, guiones o espacios."""
    if not license_type:
        return set()
    raw = str(license_type).strip().lower().replace(' ', '_').replace('-', '_')
    if raw in LICENSE_PACKAGE_MODULES:
        return set(LICENSE_PACKAGE_MODULES[raw])
    for key, mods in LICENSE_PACKAGE_MODULES.items():
        if key.lower().replace('-', '_') == raw:
            return set(mods)
    return set()


def _normalize_grant_token(token):
    """Normaliza un token de grant (clave de paquete o nombre de módulo)."""
    return str(token).strip().lower().replace(' ', '_').replace('-', '_')


def _get_active_employee_count(env):
    """Cantidad de empleados activos para validación por rango de payroll_plus."""
    try:
        employee_model = env['hr.employee'].sudo()
    except KeyError:
        return 0
    return employee_model.search_count([('active', '=', True)])


def _get_payroll_plus_range_key(env):
    """Rango de empleados en formato usado por licensed_modules."""
    employee_count = _get_active_employee_count(env)
    if employee_count <= 10:
        return '1_10'
    if employee_count <= 100:
        return '11_100'
    if employee_count <= 1000:
        return '101_1000'
    return '1001_I'


def _expand_license_grant_tokens(tokens, env):
    """
    Convierte lo que envía el servidor en nombres técnicos de módulos cubiertos.
    Cada elemento puede ser:
    - clave de paquete (ej. payroll_basic, survey_partner) → se expande al set del paquete;
    - payroll_plus_<rango> (ej. payroll_plus_1_10) → se expande SOLO si el rango actual
      de empleados activos coincide con el token recibido;
    - nombre técnico de módulo protegido (ej. des_survey_reminder) → se añade tal cual.
    """
    out = set()
    if not tokens:
        return out
    protected_lower = {m.lower(): m for m in PROTECTED_MODULES}
    for raw_t in tokens:
        t = str(raw_t).strip()
        if not t:
            continue
        norm = _normalize_grant_token(t)
        if norm.startswith('payroll_plus_'):
            range_key = norm.replace('payroll_plus_', '', 1).upper()
            if range_key in PAYROLL_PLUS_RANGE_KEYS:
                if _get_payroll_plus_range_key(env) == range_key:
                    out |= set(LICENSE_PACKAGE_MODULES.get('payroll_plus', set()))
                continue
        if norm in LICENSE_PACKAGE_MODULES:
            out |= set(LICENSE_PACKAGE_MODULES[norm])
            continue
        matched_pkg = False
        for key, mods in LICENSE_PACKAGE_MODULES.items():
            if _normalize_grant_token(key) == norm:
                out |= set(mods)
                matched_pkg = True
                break
        if matched_pkg:
            continue
        if t in PROTECTED_MODULES:
            out.add(t)
        elif norm in protected_lower:
            out.add(protected_lower[norm])
    return out


def _resolve_modules_for_license_record(record, env):
    """
    Cobertura efectiva de un registro de licencia almacenado.

    1) Si ``licensed_modules`` viene informado por el servidor (no ``None``), solo se
       usan esos valores (paquete y/o módulos técnicos); no se mezcla con ``license_type``.
    2) Si no, pero ``modules`` trae lista/string no vacío, misma expansión por tokens.
    3) Legado: solo ``license_type`` (paquete conocido o subscription sin listas: sin
       ampliar a todo el catálogo; la cobertura real debe venir en ``licensed_modules``).
    """
    lm = record.get('licensed_modules')
    if lm is not None:
        return _expand_license_grant_tokens(_normalize_modules_list(lm), env)

    legacy_tokens = _normalize_modules_list(record.get('modules'))
    if legacy_tokens:
        return _expand_license_grant_tokens(legacy_tokens, env)

    raw = str(record.get('license_type') or '').strip().lower().replace(' ', '_').replace('-', '_')
    if raw in LICENSE_TYPES_FULL_CATALOG:
        # Sin listas explícitas ya no se asume “todos los módulos protegidos” (evita
        # mezclar payroll con survey u otros paquetes no contratados).
        return set()
    grouped_modules = _package_modules_for_license_type(record.get('license_type'))
    return set(grouped_modules)


def _is_legacy_open_subscription_record(record):
    """
    Registro antiguo que otorgaba todo PROTECTED solo por tipo subscription/full sin
    ``licensed_modules`` ni ``modules``; debe ignorarse al mezclar con respuestas nuevas.
    """
    if record.get('licensed_modules') is not None:
        return False
    if _normalize_modules_list(record.get('modules')):
        return False
    raw = str(record.get('license_type') or '').strip().lower().replace(' ', '_').replace('-', '_')
    return raw in LICENSE_TYPES_FULL_CATALOG


def _get_installed_module_names(env):
    """Retorna set con nombres técnicos de módulos instalados."""
    modules = env['ir.module.module'].sudo().search([('state', '=', 'installed')])
    return set(modules.mapped('name'))


def _store_license_data(env, token, expiration, license_data):
    """Almacena licencia sin sobrescribir otras del mismo UUID/dominio."""
    db_uuid = _get_database_uuid(env)
    domain = _get_database_domain(env)
    now_iso = datetime.now().isoformat()

    stored_data = _get_stored_license_data(env)
    existing_records = _normalize_license_records(stored_data)

    new_record = {
        'token': token,
        'expiration': expiration,
        'last_validated': now_iso,
        'license_type': license_data.get('license_type'),
        'client_name': license_data.get('client_name'),
        'modules': license_data.get('modules'),
        'licensed_modules': license_data.get('licensed_modules'),
    }

    # El servidor ya envía ``licensed_modules``: descartar filas legacy “subscription”
    # que ampliaban todo el catálogo y hacían aparecer licenciados paquetes no contratados.
    if license_data.get('licensed_modules') is not None:
        existing_records = [
            rec for rec in existing_records
            if not _is_legacy_open_subscription_record(rec)
        ]

    # Evitar duplicados por token (si revalidan la misma licencia, se actualiza)
    merged_records = [rec for rec in existing_records if rec.get('token') != token]
    merged_records.append(new_record)
    
    # Claves legacy: se mantiene la última licencia validada
    _set_config_param(env, KEY_LICENSE_TOKEN, token)
    _set_config_param(env, KEY_LICENSE_EXPIRATION, expiration)
    _set_config_param(env, KEY_LICENSE_VALIDATED, now_iso)
    _set_config_param(env, KEY_DATABASE_UUID_STORED, db_uuid)
    _set_config_param(env, KEY_DOMAIN_STORED, domain)
    _set_config_param(env, KEY_LICENSE_DATA, json.dumps({'licenses': merged_records}))


def _get_stored_license_data(env):
    """Recupera los datos de la licencia almacenados"""
    token = _get_config_param(env, KEY_LICENSE_TOKEN)
    expiration = _get_config_param(env, KEY_LICENSE_EXPIRATION)
    last_validated = _get_config_param(env, KEY_LICENSE_VALIDATED)
    stored_uuid = _get_config_param(env, KEY_DATABASE_UUID_STORED)
    stored_domain = _get_config_param(env, KEY_DOMAIN_STORED)
    license_data_str = _get_config_param(env, KEY_LICENSE_DATA)
    
    license_data = {}
    if license_data_str:
        try:
            license_data = json.loads(license_data_str)
        except:
            pass
    
    return {
        'token': token,
        'expiration': expiration,
        'last_validated': last_validated,
        'stored_uuid': stored_uuid,
        'stored_domain': stored_domain,
        'license_data': license_data
    }


def _repair_stored_binding_if_needed(env, stored_data, license_records):
    """
    Si hay licencias en JSON pero faltan anclajes UUID/dominio (datos legacy o
    importación parcial), sincroniza con el sistema actual para que el estado
    coincida con lo que ya muestra 'Ver licencias'.
    """
    if not license_records:
        return
    stored_uuid = stored_data.get('stored_uuid')
    stored_domain = stored_data.get('stored_domain')
    if stored_uuid and stored_domain:
        return
    db_uuid = _get_database_uuid(env)
    domain = _get_database_domain(env)
    if db_uuid:
        _set_config_param(env, KEY_DATABASE_UUID_STORED, db_uuid)
    if domain:
        _set_config_param(env, KEY_DOMAIN_STORED, domain)


def _has_data_changed(env):
    """
    Verifica si el UUID de la BD o el dominio han cambiado
    desde la última validación.
    
    Esta es una medida de seguridad para detectar si el cliente
    intentó mover la instalación a otro servidor.
    """
    current_uuid = _get_database_uuid(env)
    current_domain = _get_database_domain(env)
    current_dom_norm = _normalize_netloc_for_compare(current_domain or '')

    stored_data = _get_stored_license_data(env)
    stored_uuid = stored_data.get('stored_uuid')
    stored_domain = stored_data.get('stored_domain')
    stored_dom_norm = _normalize_netloc_for_compare(stored_domain or '')

    if not stored_uuid or not stored_domain:
        return False

    uuid_changed = (current_uuid or '') != (stored_uuid or '')
    domain_changed = current_dom_norm != stored_dom_norm

    return uuid_changed or domain_changed


def clear_stored_license_data(env, include_bearer=True):
    """
    Elimina parámetros ir.config_parameter de caché de licencia.

    Al desinstalar el módulo, Odoo no borra automáticamente claves creadas con
    set_param; sin limpieza, check_license_status puede seguir viendo licencia
    válida aunque el servidor ya no la tenga.

    :param include_bearer: si False, conserva backoffice.license.bearer_token
        (útil al inicio de post_init antes de regenerar/asegurar bearer).
    """
    Param = env["ir.config_parameter"].sudo()
    if include_bearer:
        domain = [("key", "=like", "backoffice.license.%")]
    else:
        domain = [
            (
                "key",
                "in",
                [
                    KEY_LICENSE_TOKEN,
                    KEY_LICENSE_EXPIRATION,
                    KEY_LICENSE_VALIDATED,
                    KEY_DATABASE_UUID_STORED,
                    KEY_DOMAIN_STORED,
                    KEY_LICENSE_DATA,
                ],
            )
        ]
    records = Param.search(domain)
    if records:
        n = len(records)
        records.unlink()
        _logger.info(
            "bo_license_client: caché de licencia eliminada (%s parámetro(s), bearer=%s).",
            n,
            include_bearer,
        )


# ============================================================================
# FUNCIONES DE VALIDACIÓN DE LICENCIA
# ============================================================================

def validate_license(env, force=False):
    """
    Valida la licencia contra el servidor.
    
    Args:
        env: Environment de Odoo
        force: Forzar validación aunque no haya expirado
    
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        # Obtener datos del sistema
        db_uuid = _get_database_uuid(env)
        domain = _get_database_domain(env)
        
        if not db_uuid:
            return False, 'No se pudo obtener el UUID de la base de datos'
        
        if not domain:
            return False, 'No se pudo obtener el dominio del servidor'
        
        # Verificar si los datos han cambiado
        data_changed = _has_data_changed(env)
        
        if data_changed and not force:
            _logger.warning('Datos del sistema han cambiado. Se requiere re-validación.')
        
        # Preparar datos para la solicitud
        payload = {
            'database_uuid': db_uuid,
            'domain': domain,
            'server_info': {
                'odoo_version': env['ir.config_parameter'].sudo().get_param('web.base.version', 'unknown'),
                'validation_time': datetime.now().isoformat()
            }
        }
        
        # Realizar solicitud al servidor
        url = LICENSE_SERVER_URL + VALIDATE_ENDPOINT
        
        _logger.info(f'Validando licencia contra: {url}')
        
        headers = {'Content-Type': 'application/json'}
        
        response = requests.post(
            url,
            json={'jsonrpc': '2.0', 'method': 'call', 'params': payload, 'id': 1},
            headers=headers,
            timeout=30
        )
        
        if response.status_code != 200:
            return False, f'Error del servidor: HTTP {response.status_code}'
        
        result = response.json()
        
        # Extraer resultado
        if 'result' in result:
            data = result['result']
        else:
            data = result
        
        if data.get('success'):
            # Licencia válida, almacenar token
            token = data.get('token')
            expiration = data.get('expiration')
            
            license_info = {
                'license_type': data.get('license_type'),
                'client_name': data.get('client_name'),
                'modules': data.get('modules'),
                # Lista canónica del servidor: paquetes (payroll_basic) y/o módulos técnicos
                'licensed_modules': data.get('licensed_modules'),
            }
            
            _store_license_data(env, token, expiration, license_info)
            
            _logger.info('✅ Licencia validada exitosamente')
            
            return True, data.get('message', 'Licencia válida')
        else:
            error_msg = data.get('message', 'Error desconocido')
            _logger.error(f'❌ Validación de licencia fallida: {error_msg}')
            if isinstance(data, dict) and data.get("success") is False:
                clear_stored_license_data(env, include_bearer=True)
            return False, error_msg
            
    except requests.exceptions.RequestException as e:
        error_msg = f'Error de conexión con el servidor de licencias: {str(e)}'
        _logger.error(error_msg)
        return False, error_msg
    except Exception as e:
        error_msg = f'Error inesperado durante la validación: {str(e)}'
        _logger.error(error_msg, exc_info=True)
        return False, error_msg


def check_license_status(env):
    """
    Verifica el estado de la licencia sin contactar al servidor.
    
    Returns:
        tuple: (is_valid: bool, info: dict)
    """
    try:
        installed_modules = _get_installed_module_names(env)
        protected_installed = installed_modules & PROTECTED_MODULES

        # bo_license_client no se bloquea por sí mismo.
        if not protected_installed:
            return True, {
                'license_type': 'N/A',
                'client_name': 'N/A',
                'expiration_date': 'N/A',
                'last_validation': 'N/A',
                'modules': [],
                'covered_modules': [],
                'missing_modules': [],
                'total_valid_licenses': 0,
            }

        stored_data = _get_stored_license_data(env)

        license_records = _normalize_license_records(stored_data)
        if not license_records:
            return False, {
                'error': 'No hay licencia almacenada',
                'missing_modules': sorted(protected_installed),
            }

        _repair_stored_binding_if_needed(env, stored_data, license_records)
        stored_data = _get_stored_license_data(env)

        # Verificar si los datos del sistema han cambiado
        if _has_data_changed(env):
            head = max(license_records, key=lambda r: r.get('expiration') or '')
            return False, {
                'error': 'Datos del sistema han cambiado. Re-validación requerida.',
                **_summary_from_license_record(head),
            }

        valid_records = []
        for record in license_records:
            expiration_str = record.get('expiration')
            expiration = _parse_datetime(expiration_str)
            if not expiration:
                continue
            now = datetime.now(expiration.tzinfo) if expiration.tzinfo else datetime.now()
            expiration_with_grace = expiration + timedelta(days=VALIDATION_GRACE_PERIOD_DAYS)
            if now <= expiration_with_grace:
                valid_records.append(record)

        if not valid_records:
            latest = max(license_records, key=lambda r: r.get('expiration') or '')
            return False, {
                'error': 'Licencia expirada',
                'missing_modules': sorted(protected_installed),
                **_summary_from_license_record(latest),
            }

        covered_modules = set()
        for record in valid_records:
            covered_modules |= _resolve_modules_for_license_record(record, env)

        missing_modules = protected_installed - covered_modules
        active_record = max(valid_records, key=lambda r: r.get('expiration') or '')
        if missing_modules:
            return False, {
                'error': 'Hay módulos instalados sin cobertura de licencia.',
                'covered_modules': sorted(protected_installed & covered_modules),
                'missing_modules': sorted(missing_modules),
                'total_valid_licenses': len(valid_records),
                **_summary_from_license_record(active_record),
            }

        # Seleccionar la que expira más tarde como referencia de cabecera
        return True, {
            'license_type': active_record.get('license_type', 'unknown'),
            'client_name': active_record.get('client_name', 'unknown'),
            'expiration_date': active_record.get('expiration'),
            'last_validation': active_record.get('last_validated'),
            'modules': sorted(protected_installed & covered_modules),
            'covered_modules': sorted(protected_installed & covered_modules),
            'missing_modules': [],
            'total_valid_licenses': len(valid_records),
        }
        
    except Exception as e:
        _logger.error(f'Error al verificar estado de licencia: {str(e)}', exc_info=True)
        return False, {'error': str(e)}


def is_license_valid(env):
    """
    Verifica si la licencia es válida.
    Si ha expirado, intenta re-validar automáticamente.
    
    Returns:
        bool: True si la licencia es válida
    """
    is_valid, info = check_license_status(env)
    
    if not is_valid:
        # Intentar re-validar automáticamente
        _logger.info('Licencia no válida. Intentando re-validar...')
        success, message = validate_license(env, force=True)
        
        if success:
            return True
        else:
            _logger.error(f'Re-validación fallida: {message}')
            return False
    
    return True


# ============================================================================
# DECORADOR PARA PROTEGER MÉTODOS
# ============================================================================

def require_valid_license(func):
    """
    Decorador para proteger métodos que requieren licencia válida.
    
    Uso:
        @require_valid_license
        def mi_metodo_protegido(self):
            # Código protegido
            pass
    """
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        # Verificar licencia
        if not is_license_valid(self.env):
            from odoo.exceptions import AccessError
            raise AccessError(
                'Licencia inválida o expirada. '
                'Por favor, contacte a soporte para renovar su licencia.'
            )
        
        # Ejecutar método si la licencia es válida
        return func(self, *args, **kwargs)
    
    return wrapper


# ============================================================================
# HOOKS Y CRON
# ============================================================================

def validate_license_on_install(env):
    """
    Hook que se ejecuta cuando se instala el módulo.
    Realiza la validación inicial de la licencia.
    """
    _logger.info('Iniciando validación inicial de licencia...')
    # No usar datos huérfanos en ir.config_parameter (reinstalación tras desinstalar).
    clear_stored_license_data(env, include_bearer=False)

    success, message = validate_license(env, force=True)
    
    if success:
        _logger.info(f'✅ Validación inicial exitosa: {message}')
    else:
        _logger.warning(f'⚠️ Validación inicial fallida: {message}')
        # En producción, podrías lanzar una excepción para bloquear la instalación:
        # raise Exception(f'No se pudo validar la licencia: {message}')


def cron_validate_license(env):
    """
    Tarea cron que valida la licencia cada 15 días.
    """
    _logger.info('Ejecutando validación programada de licencia...')
    
    # Verificar si necesita re-validación
    stored_data = _get_stored_license_data(env)
    last_validated_str = stored_data.get('last_validated')
    
    needs_revalidation = False
    
    if last_validated_str:
        try:
            last_validated = datetime.fromisoformat(last_validated_str)
            days_since_validation = (datetime.now() - last_validated).days
            
            if days_since_validation >= TOKEN_VALIDITY_DAYS:
                needs_revalidation = True
        except:
            needs_revalidation = True
    else:
        needs_revalidation = True
    
    # Verificar si los datos han cambiado
    if _has_data_changed(env):
        needs_revalidation = True
    
    if needs_revalidation:
        success, message = validate_license(env, force=True)
        
        if success:
            _logger.info(f'✅ Re-validación exitosa: {message}')
        else:
            _logger.error(f'❌ Re-validación fallida: {message}')
    else:
        _logger.info('✓ No se requiere re-validación aún')


# ============================================================================
# NOTA SOBRE OFUSCACIÓN
# ============================================================================
"""
Para ofuscar este archivo con PyArmor:

1. Instalar PyArmor:
   pip install pyarmor

2. Ofuscar el archivo:
   pyarmor obfuscate --recursive --output=/path/output security.py

3. Reemplazar el archivo original con la versión ofuscada

4. Distribuir el módulo con el archivo ofuscado

Ver el archivo /app/bo_license_client/docs/OBFUSCATION_GUIDE.md
para instrucciones detalladas.
"""