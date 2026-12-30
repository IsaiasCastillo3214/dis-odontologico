"""Instalador incremental del DIS: Agendas profesionales, sillones y hold 5 min.

Doble clic en INSTALAR.cmd. Hace respaldos, conserva cambios ajenos, agrega
archivos completos y aplica migraciones del nuevo módulo sobre PostgreSQL.
"""
from __future__ import annotations

import argparse
import difflib
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RELEASE = Path(__file__).resolve().parent
FILES = [
    'backend/apps/bookings/services.py',
    'backend/apps/bookings/views.py',
    'backend/apps/bookings/serializers.py',
    'frontend/src/lib/api.ts',
    'frontend/src/types.ts',
    'frontend/src/components/AdminCatalogWorkspace.tsx',
    'frontend/src/components/AdministrationWorkspace.tsx',
    'frontend/src/App.tsx',
    'frontend/src/components/BookingModal.tsx',
]
NEW_DIRS = ['backend/apps/agenda_resources']
NEW_FILES = [
    'frontend/src/components/ChairManagementWorkspace.tsx',
    'frontend/src/components/ProfessionalAgendaEditor.tsx',
    'frontend/src/components/MyScheduleViewer.tsx',
    'frontend/src/agenda_resources_styles.css',
]


def reconcile(current: str, old: str, new: str, filename: str) -> str:
    if current == new:
        return current
    if current == old:
        return new
    # Aplicar únicamente los cambios del parche conservando modificaciones
    # ajenas. Un hunk sin coincidencia exacta provoca una detención segura.
    left = old.splitlines(keepends=True)
    right = new.splitlines(keepends=True)
    merged = current
    groups = list(difflib.SequenceMatcher(None, left, right, autojunk=False).get_grouped_opcodes(n=4))
    for group in reversed(groups):
        start_old, end_old = group[0][1], group[-1][2]
        start_new, end_new = group[0][3], group[-1][4]
        anchor = ''.join(left[start_old:end_old])
        replacement = ''.join(right[start_new:end_new])
        if not anchor or merged.count(anchor) != 1:
            raise RuntimeError(
                f'{filename}: contiene cambios en una sección que hay que actualizar. '
                'No se sobrescribirá. Envía este archivo para preparar un parche compatible.'
            )
        merged = merged.replace(anchor, replacement, 1)
    return merged


def find_project(explicit: str | None):
    candidates = ([Path(explicit)] if explicit else []) + [
        Path(r'C:\Annularity\dis-odontologico'),
        RELEASE.parent / 'dis-odontologico',
        RELEASE.parent,
    ]
    for candidate in candidates:
        if (candidate / 'backend/manage.py').exists() and (candidate / 'frontend/src/App.tsx').exists():
            return candidate.resolve()
    raise RuntimeError('No se encontró C:\\Annularity\\dis-odontologico. Coloca el paquete al lado del proyecto o usa --project RUTA.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', help='Ruta del proyecto DIS; por defecto C:\\Annularity\\dis-odontologico')
    parser.add_argument('--dry-run', action='store_true', help='Solo comprobar compatibilidad; no escribe archivos')
    parser.add_argument('--skip-migrate', action='store_true', help='Uso técnico: omitir migración durante comprobación local')
    args = parser.parse_args()
    target = find_project(args.project)
    print(f'\nDIS · Instalación de Agendas 1.2\nProyecto: {target}\n')

    pending: dict[str, bytes] = {}
    original: dict[str, bytes | None] = {}
    for rel in FILES:
        path = target / rel
        if not path.is_file():
            raise RuntimeError(f'Falta el archivo del proyecto: {rel}')
        old = (RELEASE / 'baselines' / rel).read_text(encoding='utf-8')
        new = (RELEASE / 'patched' / rel).read_text(encoding='utf-8')
        actual = path.read_text(encoding='utf-8')
        result = reconcile(actual, old, new, rel)
        if actual != result:
            pending[rel] = result.encode('utf-8')
            original[rel] = path.read_bytes()

    # Compatibilidad con las dos estructuras históricas del DIS:
    # config/settings.py y config/settings/base.py. Seleccionar un archivo que
    # realmente declare INSTALLED_APPS (sin crear configuraciones paralelas).
    config_rel = 'backend/config/urls.py'
    config_path = target / config_rel
    if not config_path.is_file():
        raise RuntimeError(f'No se encontró el archivo de rutas Django: {config_rel}')

    settings_candidates = [
        'backend/config/settings.py',
        'backend/config/settings/base.py',
    ]
    available_settings = [
        rel for rel in settings_candidates
        if (target / rel).is_file()
        and 'INSTALLED_APPS' in (target / rel).read_text(encoding='utf-8-sig')
    ]
    if not available_settings:
        raise RuntimeError(
            'No se encontró INSTALLED_APPS en backend/config/settings.py ni '
            'backend/config/settings/base.py. Revisa la configuración Django.'
        )

    # Si existen ambos formatos, respetar el módulo de settings establecido
    # por manage.py. config.settings.local utiliza settings/base.py en el DIS.
    manage_content = (target / 'backend/manage.py').read_text(encoding='utf-8-sig')
    if len(available_settings) == 2 and ('config.settings.local' in manage_content or 'config.settings.production' in manage_content):
        settings_rel = 'backend/config/settings/base.py'
    else:
        settings_rel = available_settings[0]
    settings_path = target / settings_rel
    print(f'Configuración Django detectada: {settings_rel}')
    settings_text = settings_path.read_text(encoding='utf-8')
    config_text = config_path.read_text(encoding='utf-8')
    if '"apps.agenda_resources"' not in settings_text and "'apps.agenda_resources'" not in settings_text:
        if 'INSTALLED_APPS' not in settings_text:
            raise RuntimeError('No se encontró INSTALLED_APPS; no se alterará la configuración.')
        new_text = settings_text.rstrip() + '\n\n# Agendas 1.2 · recursos odontológicos opcionales\nINSTALLED_APPS += ["apps.agenda_resources"]\n'
        pending[settings_rel] = new_text.encode('utf-8')
        original[settings_rel] = settings_path.read_bytes()
    if 'apps.agenda_resources.urls' not in config_text:
        if 'urlpatterns' not in config_text or 'include' not in config_text or 'path' not in config_text:
            raise RuntimeError('No se pudo identificar la configuración de rutas; instalación cancelada.')
        new_text = config_text.rstrip() + '\n\n# Agendas 1.2 · API de retenciones y sillones\nurlpatterns.append(path("api/v1/", include("apps.agenda_resources.urls")))\n'
        pending[config_rel] = new_text.encode('utf-8')
        original[config_rel] = config_path.read_bytes()

    for rel in NEW_FILES:
        source = RELEASE / rel
        dest = target / rel
        if not source.exists():
            raise RuntimeError(f'El paquete está incompleto: {rel}')
        content = source.read_bytes()
        if dest.exists() and dest.read_bytes() != content:
            raise RuntimeError(f'Ya existe {rel} con cambios distintos. No se sobrescribirá.')
        if not dest.exists():
            pending[rel] = content
            original[rel] = None

    module_dir = RELEASE / NEW_DIRS[0]
    if not module_dir.is_dir():
        raise RuntimeError('No se encontró apps/agenda_resources dentro del ZIP.')
    for path in module_dir.rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts:
            continue
        rel = path.relative_to(RELEASE).as_posix()
        dest = target / rel
        if dest.exists() and dest.read_bytes() != path.read_bytes():
            raise RuntimeError(f'Ya existe {rel} y tiene cambios distintos. No se sobrescribirá.')
        if not dest.exists():
            pending[rel] = path.read_bytes()
            original[rel] = None

    print('Comprobación de compatibilidad: CORRECTA')
    print(f'Archivos pendientes de actualizar: {len(pending)}')
    if args.dry_run:
        print('Modo --dry-run: no se modificó el proyecto.')
        return
    if not pending:
        print('Los archivos de código ya estaban instalados. Revisaré las migraciones.')

    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup = Path.home() / 'DIS_backups' / f'Agendas_1_2_{stamp}'
    backup.mkdir(parents=True, exist_ok=True)
    for rel, prior in original.items():
        if prior is not None:
            path = backup / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(prior)
    print(f'Respaldo del código: {backup}')

    completed = []
    try:
        for rel, content in pending.items():
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            completed.append(rel)
    except Exception:
        for rel in reversed(completed):
            old = original.get(rel)
            if old is None:
                (target / rel).unlink(missing_ok=True)
            else:
                (target / rel).write_bytes(old)
        raise

    py = target / 'backend/.venv/Scripts/python.exe'
    if not py.is_file():
        py = Path(sys.executable)
    if args.skip_migrate:
        print('Omitiendo migraciones por opción técnica --skip-migrate.')
    else:
        commands = [
            [str(py), 'manage.py', 'check'],
            [str(py), 'manage.py', 'makemigrations', 'agenda_resources', '--noinput'],
            [str(py), 'manage.py', 'migrate', 'agenda_resources', '--noinput'],
        ]
        for cmd in commands:
            print('\nEjecutando:', ' '.join(cmd[1:]))
            rc = subprocess.run(cmd, cwd=target/'backend', check=False).returncode
            if rc != 0:
                raise RuntimeError(
                    'Django informó un error. Los archivos y respaldos se conservaron para diagnóstico. '
                    'No reviertas archivos manualmente si alguna migración llegó a ejecutarse.'
                )
    print('\nInstalación finalizada. Ejecuta npm run build y luego las pruebas de Django.\n')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'\nERROR: {exc}', file=sys.stderr)
        sys.exit(1)
