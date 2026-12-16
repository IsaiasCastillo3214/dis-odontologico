# Parche frontend — Odontograma 1.0

Esta actualización sirve cuando la pestaña **Odontograma** no existe en **Ficha clínica** y la búsqueda de `odontogram` bajo `frontend/src` no devuelve resultados.

Incluye solo CINCO archivos completos de frontend y un instalador seguro. NO modifica `package.json`, `tsconfig`, Django ni PostgreSQL.

## Instalación recomendada

1. Detén Vite (`Ctrl+C`).
2. Extrae el ZIP en una carpeta cualquiera, por ejemplo `Descargas\DIS_Odontograma_Parche`.
3. Abre PowerShell en esa carpeta, donde aparece `INSTALAR_PESTANA_ODONTOGRAMA.ps1`.
4. Ejecuta `Set-ExecutionPolicy -Scope Process Bypass` y luego `.\INSTALAR_PESTANA_ODONTOGRAMA.ps1`.
5. El script respalda los archivos existentes y únicamente copia los cinco archivos del odontograma dentro de `C:\Annularity\dis-odontologico\frontend`.
6. En el frontend, ejecuta `npm run build` y, si termina bien, `npm run dev`.
7. Pulsa `Ctrl + F5`, inicia sesión como odontólogo, entra a Ficha clínica > Paciente > Odontograma.

## Verificación

```powershell
cd C:\Annularity\dis-odontologico\frontend
Test-Path .\src\components\OdontogramWorkspace.tsx
Select-String -Path .\src\components\ClinicalWorkspace.tsx -Pattern 'Odontograma'
npm run build
```

## Si aparece un error de API (404)

Este parche corrige SOLO el frontend. Comprueba por separado que también instalaste la app `apps.odontogram` y sus URLs en el backend con el paquete de Odontograma 1.0. NO ejecutes de nuevo instaladores sin revisar la configuración.

## Notas

- El paquete está basado en el frontend de Ficha Clínica 1.0 que recibiste antes y en los archivos oficiales del ZIP Odontograma 1.0.
- Reemplaza únicamente los 5 archivos indicados, sin eliminar la carpeta frontend ni `node_modules`, `.env`, `package.json` o tsconfigs.
- Si personalizaste esos archivos después de la versión entregada, revisa el respaldo antes de sobrescribirlos.
