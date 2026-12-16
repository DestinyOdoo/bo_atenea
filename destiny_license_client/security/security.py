# -*- coding: utf-8 -*-
"""
===============================================================================
DESTINY LICENSE CLIENT - SECURITY MODULE
===============================================================================

⚠️  ADVERTENCIA: Este archivo contiene código crítico de seguridad.

🔒 DEBE SER OFUSCADO CON PYARMOR ANTES DE DISTRIBUIR

Este archivo implementa la validación de licencias contra el servidor de
Destiny. No modifique este archivo o la licencia dejará de funcionar.

===============================================================================
"""

import json
import logging
import requests
from datetime import datetime, timedelta
from functools import wraps

_logger = logging.getLogger(__name__)

# ============================================================================
# CONSTANTES DE CONFIGURACIÓN
# ============================================================================

# URLs de los servidores de licencia
LICENSE_SERVER_STAGE = 'https://destinyodoo-odoo-destiny-stage-28210784.dev.odoo.com'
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
KEY_LICENSE_TOKEN = 'destiny.license.token'
KEY_LICENSE_EXPIRATION = 'destiny.license.expiration'
KEY_LICENSE_VALIDATED = 'destiny.license.last_validated'
KEY_DATABASE_UUID_STORED = 'destiny.license.db_uuid'
KEY_DOMAIN_STORED = 'destiny.license.domain'
KEY_LICENSE_DATA = 'destiny.license.data'


# ============================================================================
# FUNCIONES DE UTILIDAD
# ============================================================================

def _get_config_param(env, key, default=None):
    """Obtiene un parámetro de configuración"""
    return env['ir.config_parameter'].sudo().get_param(key, default=default)


def _set_config_param(env, key, value):
    """Establece un parámetro de configuración"""
    env['ir.config_parameter'].sudo().set_param(key, value)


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


def _store_license_data(env, token, expiration, license_data):
    """Almacena los datos de la licencia de forma segura"""
    db_uuid = _get_database_uuid(env)
    domain = _get_database_domain(env)
    
    _set_config_param(env, KEY_LICENSE_TOKEN, token)
    _set_config_param(env, KEY_LICENSE_EXPIRATION, expiration)
    _set_config_param(env, KEY_LICENSE_VALIDATED, datetime.now().isoformat())
    _set_config_param(env, KEY_DATABASE_UUID_STORED, db_uuid)
    _set_config_param(env, KEY_DOMAIN_STORED, domain)
    _set_config_param(env, KEY_LICENSE_DATA, json.dumps(license_data))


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


def _has_data_changed(env):
    """
    Verifica si el UUID de la BD o el dominio han cambiado
    desde la última validación.
    
    Esta es una medida de seguridad para detectar si el cliente
    intentó mover la instalación a otro servidor.
    """
    current_uuid = _get_database_uuid(env)
    current_domain = _get_database_domain(env)
    
    stored_data = _get_stored_license_data(env)
    stored_uuid = stored_data.get('stored_uuid')
    stored_domain = stored_data.get('stored_domain')
    
    # Si no hay datos almacenados, es la primera vez
    if not stored_uuid or not stored_domain:
        return True
    
    # Verificar cambios
    uuid_changed = current_uuid != stored_uuid
    domain_changed = current_domain != stored_domain
    
    return uuid_changed or domain_changed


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
                'modules': data.get('modules')
            }
            
            _store_license_data(env, token, expiration, license_info)
            
            _logger.info('✅ Licencia validada exitosamente')
            
            return True, data.get('message', 'Licencia válida')
        else:
            error_msg = data.get('message', 'Error desconocido')
            _logger.error(f'❌ Validación de licencia fallida: {error_msg}')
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
        stored_data = _get_stored_license_data(env)
        
        token = stored_data.get('token')
        expiration_str = stored_data.get('expiration')
        last_validated_str = stored_data.get('last_validated')
        
        if not token or not expiration_str:
            return False, {'error': 'No hay licencia almacenada'}
        
        # Parsear fecha de expiración
        try:
            expiration = datetime.fromisoformat(expiration_str.replace('Z', '+00:00'))
        except:
            expiration = datetime.now() - timedelta(days=1)  # Expirado por defecto
        
        # Verificar si ha expirado
        now = datetime.now(expiration.tzinfo) if expiration.tzinfo else datetime.now()
        
        # Añadir periodo de gracia
        expiration_with_grace = expiration + timedelta(days=VALIDATION_GRACE_PERIOD_DAYS)
        
        if now > expiration_with_grace:
            return False, {'error': 'Licencia expirada'}
        
        # Verificar si los datos del sistema han cambiado
        if _has_data_changed(env):
            return False, {'error': 'Datos del sistema han cambiado. Re-validación requerida.'}
        
        # Licencia válida
        license_data = stored_data.get('license_data', {})
        
        return True, {
            'license_type': license_data.get('license_type', 'unknown'),
            'client_name': license_data.get('client_name', 'unknown'),
            'expiration_date': expiration_str,
            'last_validation': last_validated_str,
            'modules': license_data.get('modules', '')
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

Ver el archivo /app/destiny_license_client/docs/OBFUSCATION_GUIDE.md
para instrucciones detalladas.
"""