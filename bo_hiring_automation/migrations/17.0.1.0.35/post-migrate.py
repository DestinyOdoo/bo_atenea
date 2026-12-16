# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    if 'bo.hiring.project.type' not in env:
        return
    Type = env['bo.hiring.project.type']
    Novelty = env['hr.novelty']
    novelties = Novelty.search([
        ('project_type', '!=', False),
        ('bo_hiring_project_type_id', '=', False),
    ])
    cache = {rec.name: rec for rec in Type.search([])}
    for novelty in novelties:
        label = (novelty.project_type or '').strip().splitlines()[0].strip()
        if not label:
            continue
        label = label[:200]
        project_type = cache.get(label)
        if not project_type:
            project_type = Type.create({'name': label})
            cache[label] = project_type
        novelty.with_context(tracking_disable=True).write({
            'bo_hiring_project_type_id': project_type.id,
        })
