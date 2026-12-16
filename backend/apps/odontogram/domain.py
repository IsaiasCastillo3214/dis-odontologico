"""Reglas del odontograma. FDI/ISO 3950 para dentición normal.

Las piezas adicionales tienen identificador interno SN-0001, etc., NO código FDI.
Una posición dibujada no implica presencia, ausencia ni salud: empieza UNASSESSED.
"""

PERMANENT_QUADRANTS = (
    ('1', range(8, 0, -1)), ('2', range(1, 9)),
    ('4', range(8, 0, -1)), ('3', range(1, 9)),
)
PRIMARY_QUADRANTS = (
    ('5', range(5, 0, -1)), ('6', range(1, 6)),
    ('8', range(5, 0, -1)), ('7', range(1, 6)),
)
PERMANENT = tuple(f'{q}{n}' for q, nums in PERMANENT_QUADRANTS for n in nums)
PRIMARY = tuple(f'{q}{n}' for q, nums in PRIMARY_QUADRANTS for n in nums)
ALL_FDI = PERMANENT + PRIMARY
ALL_FDI_SET = frozenset(ALL_FDI)

STATES = {
    'PRESENT': 'Presente',
    'MISSING': 'Ausente (causa no determinada)',
    'EXTRACTED': 'Extraída',
    'AGENESIS': 'Agenesia',
    'UNERUPTED': 'No erupcionada',
    'IMPACTED': 'Incluida o retenida',
    'IMPLANT': 'Implante',
}
FINDINGS = {
    'CARIES': 'Caries',
    'RESTORATION': 'Restauración',
    'SEALANT': 'Sellante',
    'CROWN': 'Corona',
    'ENDODONTIC': 'Endodoncia',
    'FRACTURE': 'Fractura',
    'WEAR': 'Desgaste',
    'MOBILITY': 'Movilidad',
    'OTHER': 'Otro hallazgo',
}
SURFACES = {'M', 'D', 'V', 'L', 'O', 'I', 'WHOLE'}


def tooth_dentition(tooth_code, extra_reference=''):
    target = extra_reference if tooth_code.startswith('SN-') else tooth_code
    return 'PRIMARY' if target in PRIMARY else 'PERMANENT'


def valid_surface(tooth_code, surface, reference=''):
    if not isinstance(surface, str) or surface not in SURFACES:
        return False
    if surface == 'WHOLE':
        return True
    position = reference if tooth_code.startswith('SN-') else tooth_code
    if position not in ALL_FDI_SET:
        return False
    if surface == 'O':
        return int(position[1]) >= 4
    if surface == 'I':
        return int(position[1]) <= 3
    return True


def build_snapshot(events):
    """Reconstruye la vista actual a partir de eventos inmutables, incluidos rectificados."""
    events = list(events)
    voided = {row.target_event_id for row in events if row.action == 'VOID_EVENT'}
    teeth = {
        code: {'code': code, 'dentition': tooth_dentition(code), 'reference_tooth': '',
               'state': 'UNASSESSED', 'findings': [], 'last_update': None}
        for code in ALL_FDI
    }
    active_findings = {}
    for event in events:
        if event.id in voided or event.action == 'VOID_EVENT':
            continue
        if event.action == 'ADD_SUPERNUMERARY':
            teeth[event.tooth_code] = {
                'code': event.tooth_code, 'dentition': tooth_dentition(event.tooth_code, event.reference_tooth),
                'reference_tooth': event.reference_tooth, 'state': 'PRESENT',
                'findings': [], 'last_update': event.created_at.isoformat(),
            }
            continue
        tooth = teeth.get(event.tooth_code)
        if not tooth:
            continue
        if event.action == 'SET_STATE':
            tooth['state'] = event.state
            tooth['last_update'] = event.created_at.isoformat()
        elif event.action == 'ADD_FINDING':
            active_findings[event.pk] = {
                'id': str(event.pk), 'tooth_code': event.tooth_code,
                'finding': event.finding, 'surface': event.surface,
                'note': event.note, 'author': event.author.username,
                'created_at': event.created_at.isoformat(),
            }
            tooth['last_update'] = event.created_at.isoformat()
        elif event.action == 'RESOLVE_FINDING':
            active_findings.pop(event.target_event_id, None)
            tooth['last_update'] = event.created_at.isoformat()
    for finding in active_findings.values():
        if finding['tooth_code'] in teeth:
            teeth[finding['tooth_code']]['findings'].append(finding)
    for tooth in teeth.values():
        tooth['findings'].sort(key=lambda item: (item['created_at'], item['id']))
    return teeth
