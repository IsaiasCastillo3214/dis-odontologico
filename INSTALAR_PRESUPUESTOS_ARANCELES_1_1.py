"""Instalación segura y repetible de Presupuestos 1.1 (sin migraciones).

Uso: python INSTALAR_PRESUPUESTOS_ARANCELES_1_1.py C:\\Annularity\\dis-odontologico
El ZIP debe estar extraído: este archivo toma los cambios desde su propia carpeta.
Nunca sobreescribe un frontend con modificaciones desconocidas.
"""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import shutil
import sys
import os

SOURCE = Path(__file__).resolve().parent
def localizar_proyecto():
    """Detecta la instalación existente sin tener que escribir rutas."""
    rutas = []
    if len(sys.argv) > 1:
        rutas.append(Path(sys.argv[1]).expanduser())
    if os.environ.get('DIS_PROJECT_ROOT'):
        rutas.append(Path(os.environ['DIS_PROJECT_ROOT']).expanduser())
    rutas.extend([SOURCE, *SOURCE.parents, Path.cwd(), *Path.cwd().parents])
    rutas.append(Path(r'C:\Annularity\dis-odontologico'))
    rutas.extend([
        Path.home() / 'dis-odontologico',
        Path.home() / 'Documents' / 'dis-odontologico',
    ])
    for ruta in rutas:
        ruta = ruta.resolve()
        if (ruta / 'backend' / 'manage.py').is_file() and (ruta / 'frontend' / 'src').is_dir():
            return ruta
    raise SystemExit(
        'No encuentro el proyecto DIS. La ruta esperada es '
        r'C:\Annularity\dis-odontologico. '
        'Si está en otra ubicación, ejecuta: '
        'python INSTALAR_PRESUPUESTOS_ARANCELES_1_1.py RUTA_DEL_PROYECTO'
    )


ROOT = None
BASE_ESTIMATE_COMPONENT_SHA256 = 'ba6c7e51dd667355b6c8a1198feed32eb0e6e21cff9d50773b86735c84337f57'

ROUTES_APPEND = '''\n\n# DIS Presupuestos 1.1: asociación explícita de aranceles vigentes.\nfrom .tariff_views import EstimateTariffCatalogView, EstimateApplyTariffView\nurlpatterns += [\n    path('patients/<uuid:patient_id>/estimates/tariffs/',\n         EstimateTariffCatalogView.as_view(), name='tariff-catalog'),\n    path('patients/<uuid:patient_id>/estimates/<uuid:estimate_id>/apply-tariff/',\n         EstimateApplyTariffView.as_view(), name='apply-tariff'),\n]\n'''


def norm_text(path):
    return path.read_text(encoding='utf-8-sig').replace('\r\n', '\n')


def norm_hash(value):
    return sha256(value.encode('utf-8')).hexdigest()


def plan_changes():
    paths = {
        'backend_modules': ROOT / 'backend/apps/estimates',
        'backend_catalog': ROOT / 'backend/apps/admin_catalog/models.py',
        'api': ROOT / 'frontend/src/lib/api.ts',
        'component': ROOT / 'frontend/src/components/EstimateWorkspace.tsx',
        'urls': ROOT / 'backend/apps/estimates/urls.py',
    }
    for key, path in paths.items():
        if not path.exists():
            raise SystemExit(f'Falta {key}: {path}. Revisa Administración 1.1 y Presupuestos 1.0.')
    api = norm_text(paths['api'])
    comp = norm_text(paths['component'])
    urls = norm_text(paths['urls'])
    extra = norm_text(SOURCE / 'frontend/src/lib/estimate_tariffs_api_append.txt')
    updated_component = norm_text(SOURCE / 'frontend/src/components/EstimateWorkspace.tsx')
    if 'def __' in urls:  # no-op: retains all existing routes
        pass
    if 'app_name = ' not in urls or 'urlpatterns' not in urls or 'from django.urls import path' not in urls:
        raise SystemExit('La configuración de rutas de estimates cambió. No se reemplazó nada.')
    if 'estimatePath' not in api or 'export function saveEstimate' not in api:
        raise SystemExit('No se identificó la API de presupuestos en frontend/src/lib/api.ts.')
    if ('export function estimateCatalogTariffs' in api) != ('export function applyEstimateTariff' in api):
        raise SystemExit('La API tiene una instalación parcial. Revisar antes de continuar.')
    if 'export function estimateCatalogTariffs' not in api:
        api = api.rstrip() + '\n' + extra

    if 'api.applyEstimateTariff(' in comp:
        if norm_hash(comp) != norm_hash(updated_component):
            raise SystemExit('El componente ya fue modificado después de instalar 1.1. No lo sobrescribo.')
    elif norm_hash(comp) == BASE_ESTIMATE_COMPONENT_SHA256:
        comp = updated_component
    else:
        raise SystemExit('EstimateWorkspace.tsx difiere de la versión validada con la corrección CLP. '
                         'No se sobrescribió. Comparte ese archivo para integrar los cambios conservando tu versión.')
    if 'EstimateApplyTariffView' not in urls:
        urls = urls.rstrip() + ROUTES_APPEND
    elif 'tariff-catalog' not in urls or 'apply-tariff' not in urls:
        raise SystemExit('Rutas de aranceles parcialmente instaladas. Revisión manual necesaria.')
    targets = {
        paths['api']: api,
        paths['component']: comp,
        paths['urls']: urls,
    }
    for relative in (
        'backend/apps/estimates/tariff_views.py',
        'backend/apps/estimates/test_tariff_integration.py',
        'frontend/src/estimate_tariff_styles.css',
    ):
        dest = ROOT / relative
        content = norm_text(SOURCE / relative)
        if dest.exists() and norm_text(dest) != content:
            raise SystemExit(f'Archivo existente con cambios distintos: {dest}. No se sobrescribe.')
        targets[dest] = content
    return {path: data for path, data in targets.items() if not path.exists() or norm_text(path) != data}


def main():
    global ROOT
    ROOT = localizar_proyecto()
    print('Proyecto encontrado:', ROOT)
    changes = plan_changes()
    if not changes:
        print('Presupuestos 1.1 ya está instalado. Sin cambios.'); return
    for path, content in changes.items():
        if path.suffix == '.py':
            compile(content, str(path), 'exec')
    backup = ROOT.parent / '_dis_backups' / ('presupuestos_1_1_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
    if backup.exists():
        raise SystemExit(f'Respaldo existente: {backup}')
    backup.mkdir(parents=True)
    applied = []
    try:
        for path, data in changes.items():
            relative = path.relative_to(ROOT)
            if path.exists():
                before = backup / relative
                before.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, before)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding='utf-8', newline='\n')
            applied.append(path)
            print('Actualizado:', relative)
    except Exception:
        for path in reversed(applied):
            original = backup / path.relative_to(ROOT)
            if original.exists():
                shutil.copy2(original, path)
            elif path.exists():
                path.unlink()
        raise
    print('\nActualización instalada, respaldo en:', backup)
    print('No requiere migraciones. Ejecuta python manage.py check y pruebas.')


if __name__ == '__main__':
    try:
        main()
    finally:
        # Conserva el mensaje visible si se abre el .py directamente en Windows.
        if os.name == 'nt' and sys.stdin.isatty() and not os.environ.get('DIS_INSTALLER_NO_PAUSE'):
            input('\nPresiona Enter para cerrar esta ventana...')
