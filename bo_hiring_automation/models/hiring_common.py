# -*- coding: utf-8 -*-

import re
import unicodedata

from odoo import _
from odoo.exceptions import UserError

GROUP_USER = 'bo_hiring_automation.group_bo_hiring_user'
GROUP_MANAGER = 'bo_hiring_automation.group_bo_hiring_manager'

# Late funnel must appear in this order on the recruitment statusbar/kanban.
HIRING_LATE_FUNNEL_STAGE_ORDER = (
    'offer',
    'contract',
    'onboarding',
)

# More specific aliases first. Keys drive applicant header button visibility.
HIRING_WORKFLOW_STAGE_RULES = (
    ('preselection', (
        'preseleccion',
        'pre selection',
        'pre-seleccion',
        'preselection',
    )),
    ('feedback_rejected', (
        'feedback a los candidatos no seleccionados',
        'candidatos no seleccionados',
        'feedback no seleccionados',
        'not selected feedback',
    )),
    ('leader_interview', (
        'entrevista con lideres de areas',
        'entrevista con lideres de area',
        'entrevista con lideres',
        'entrevista lideres',
        'entrevista con leaders',
        'leader interview',
        'leaders interview',
        'lideres de areas',
        'lideres de area',
    )),
    ('decision', (
        'toma de decisiones',
        'decision making',
        'decision',
    )),
    ('tendisc', (
        'tendisc',
        'ten disc',
        'ten-disc',
    )),
    # Offer / contract before onboarding so compound names like
    # "Oferta - Onboarding" or "Contratación / Onboarding" do not skip ahead.
    ('offer', (
        'oferta',
        'offer',
    )),
    ('contract', (
        'contratacion',
        'contrato',
        'contract',
        'hiring contract',
        'hiring',
    )),
    ('onboarding', (
        'onboarding',
        'incorporacion',
        'induccion',
    )),
    ('selection', (
        'seleccion',
        'selection',
    )),
    ('new', (
        'nuevo',
        'new',
        'inicial',
        'initial',
    )),
    # Destiny / extended stage often named only "DISC"
    ('tendisc', (
        'disc',
    )),
)


def check_hiring_user(env):
    user = env.user
    if not (user.has_group(GROUP_USER) or user.has_group(GROUP_MANAGER)):
        raise UserError(_('You need the Hiring Automation user group.'))


def ensure_object(result):
    if not isinstance(result, dict):
        raise UserError(_('The AI agent returned an unexpected response.'))
    return result


def as_record_id(value):
    """Return a positive integer id, or 0 when the AI value is unusable."""
    if isinstance(value, bool) or value in (None, ''):
        return 0
    try:
        record_id = int(value)
    except (TypeError, ValueError):
        try:
            record_id = int(float(value))
        except (TypeError, ValueError):
            return 0
    return record_id if record_id > 0 else 0


def normalize_hiring_text(value):
    """Lowercase ASCII-ish text for stage name matching."""
    text = unicodedata.normalize('NFKD', value or '')
    text = ''.join(char for char in text if not unicodedata.combining(char))
    text = text.lower()
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def match_hiring_workflow_stage(stage_name):
    """Map a recruitment stage label to the Hiring Automation workflow key."""
    normalized = normalize_hiring_text(stage_name)
    if not normalized:
        return 'unknown'
    padded = ' %s ' % normalized
    for key, aliases in HIRING_WORKFLOW_STAGE_RULES:
        for alias in aliases:
            alias_norm = normalize_hiring_text(alias)
            if not alias_norm:
                continue
            if key == 'selection' and 'preseleccion' in normalized:
                continue
            if padded.find(' %s ' % alias_norm) != -1 or normalized == alias_norm:
                return key
    return 'unknown'