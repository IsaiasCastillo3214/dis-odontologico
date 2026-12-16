# DIS Odontológico — Odontograma Interactivo 1.0

**Versión del frontend:** 0.6.0. **Estado:** desarrollo para datos ficticios; sin validación de uso clínico real.

## Qué incorpora

- Odontograma interactivo dentro de **Ficha clínica → Odontograma**.
- Dentición permanente (32 posiciones FDI habituales), temporal (20) y mixta (ambas, sin asumir que están presentes).
- Cinco superficies con elección contextual **Oclusal** para posteriores e **Incisal** para anteriores, más mesial, distal, vestibular y lingual/palatina. Se puede registrar un hallazgo de **pieza completa**.
- Estados explícitos: presente, ausente, extraída, agenesia, no erupcionada, incluida/retenida e implante.
- Hallazgos: caries, restauración, sellante, corona, endodoncia, fractura, desgaste, movilidad y otros.
- Piezas supernumerarias con **identificador interno SN-0001**, etc., y referencia a una posición FDI; no se hacen pasar por códigos FDI oficiales.
- Eventos *append-only*: la API no borra ni reescribe anotaciones, se pueden registrar resoluciones y rectificaciones justificadas. La versión del odontograma previene conflictos simultáneos HTTP 409.
- Misma autorización clínica que Ficha Clínica 1.0: odontólogo con membresía y cita asignada, o superusuario de desarrollo. Recepción/administración sin rol clínico no pueden leer ni escribir.
- Historial en pantalla (los 150 eventos recientes; la base conserva todos). Cada evento incluye sucursal, usuario y hora a nivel servidor.

**No incluido en esta etapa:** firma electrónica avanzada, firma clínica, consentimiento, imágenes radiográficas, anotaciones de raíces/múltiples caras, diagnóstico ICD/SNOMED, procedimientos presupuestados, integración HIS/FHIR, modelo de alta clínica ni importación de odontogramas externos.

## 1. Realizar respaldos

```powershell
cd C:\Annularity\dis-odontologico
git status
git add .
git commit -m "chore: respaldar sistema antes del odontograma"
```

Si no existen cambios pendientes, el commit no es necesario. **Respalda también PostgreSQL antes de aplicar migraciones.** Detén Django y Vite; mantén PostgreSQL funcionando.

## 2. Instalar archivos

Extrae `DIS_Odontograma_1_0.zip`. **No borres las carpetas existentes.** Combina su contenido en el repositorio:

- Copia la carpeta **`frontend` completa** desde el ZIP sobre `C:\Annularity\dis-odontologico\frontend`, combinando archivos. Esto incluye `package.json`, `tsconfig.json`, Vite, componentes y estilos, para evitar los errores de versiones anteriores. **Conserva tu archivo `frontend/.env` y `node_modules` existentes**.
- Copia la **carpeta nueva** `backend/apps/odontogram` dentro de `backend/apps/`.
- Copia `INSTALAR_ODONTOGRAMA.py` al directorio `C:\Annularity\dis-odontologico`.
- El ZIP **no** reemplaza `apps/clinical`, `apps/patients`, `apps/bookings`, `apps/appointments` ni `backend/config`. El instalador añade referencias a la app y rutas existentes de forma idempotente, guardando copias de seguridad.

## 3. Backend (migración necesaria)

En PowerShell:

```powershell
cd C:\Annularity\dis-odontologico
.\backend\.venv\Scripts\Activate.ps1
python INSTALAR_ODONTOGRAMA.py
cd backend
python manage.py check
python manage.py makemigrations odontogram
python manage.py showmigrations odontogram
python manage.py migrate
python manage.py test apps.odontogram apps.clinical apps.bookings apps.patients
python manage.py runserver
```

**Importante:** no se incluye migración `0001_initial.py` generada para otro entorno. `makemigrations odontogram` debe crear la migración inicial según las dependencias reales de `accounts`, `patients` y `organizations` de tu instalación. **Antes de `migrate`, revisa que solo se creen las dos tablas nuevas `DentalChart` y `DentalChartEvent`, sin modificar o eliminar datos anteriores.**

El instalador solo agrega la referencia a `INSTALLED_APPS` y otra URL `api/v1/clinical/` para el nuevo submódulo. Deja respaldos `*.py.bak_odontogram_1`.

## 4. Frontend

En otra consola:

```powershell
cd C:\Annularity\dis-odontologico\frontend
npm install
npm run build
npm run dev
```

Entra en `http://127.0.0.1:5173` con un odontólogo autorizado; selecciona clínica y sucursal. Abre **Ficha clínica**, escoge un paciente con cita asignada y entra en la pestaña **Odontograma**.

## 5. Checklist de pruebas manuales

1. Comprobar 32 posiciones FDI permanentes, 20 temporales y ambos grupos en modo mixto. Ninguna pieza se marca como presente o sana por defecto: todas empiezan «Sin evaluar».
2. Seleccionar la pieza **11**, registrar estado **Presente** con motivo y comprobar que el cambio persiste tras Ctrl+F5.
3. Seleccionar la pieza **11**, agregar hallazgo **Caries**, superficie **Incisal**, con explicación. La superficie debe colorearse y aparecer en la ficha de la pieza.
4. Intentar crear hallazgo en la pieza 11 con superficie **Oclusal** directamente por API: **HTTP 400**. El selector del frontend solo debe mostrar Incisal.
5. Resolver el hallazgo con explicación. Desaparece de los activos, pero conserva su evento histórico.
6. Marcar 18 como **Ausente**, indicando motivo. Debe quedar tachada; no desaparece la posición.
7. Registrar una pieza **Supernumeraria** con referencia FDI **11** y motivo. Debe aparecer como `SN-0001`, sin falsificar el código 11.
8. Registrar cambio de estado en la pieza supernumeraria y comprobar persistencia.
9. Abrir **Historial**, comprobar quién, cuándo, acción y motivo. Rectificar un estado con una justificación y verificar que la entrada original sigue visible como rectificada.
10. Abrir una segunda pestaña, registrar cambio desde la primera e intentar guardar desde la segunda sin actualizar: debe devolver aviso de conflicto de versión **409**.
11. Iniciar sesión como usuario exclusivamente de **Recepción** o **Administración**: no debe ver odontograma ni acceder directamente por API; debe recibir **404** si está autenticado.
12. Iniciar sesión con odontólogo de otra clínica o sin cita asignada al paciente: la API debe responder **404** sin devolver datos clínicos.

Para confirmar el endpoint en PowerShell, con sesión clínica autenticada:

```powershell
$branchId = 'UUID_DE_SUCURSAL'
$patientId = 'UUID_DE_PACIENTE_AUTORIZADO'
Invoke-RestMethod -Uri "$baseUrl/api/v1/clinical/patients/$patientId/odontogram/?branch=$branchId" -WebSession $session | ConvertTo-Json -Depth 4
```

No compartas información clínica real al reportar errores. Para las pruebas usa datos ficticios.

## 6. Si falla

- `No module named apps.odontogram`: verifica que copiaste la carpeta en `backend/apps/odontogram`.
- `NoReverseMatch`: ejecuta de nuevo el instalador desde la raíz; es idempotente.
- `makemigrations: no changes`: confirma la app activa con `python manage.py showmigrations odontogram`.
- `HTTP 404`: si la sesión está activa, revisa permisos clínicos, sucursal y cita asignada; si la ruta no aparece, reinicia Django.
- `HTTP 409`: otra pestaña o profesional guardó cambios, pulsa **Actualizar** antes de continuar.
- `TS...` en `npm run build`: envía el mensaje completo; no repongas `package.json` desde una versión antigua del repositorio.

## 7. Git / Continuum

Después de pasar las pruebas:

```powershell
cd C:\Annularity\dis-odontologico
git status
git add frontend backend/apps/odontogram backend/config INSTALAR_ODONTOGRAMA.py
git commit -m "feat: implementar odontograma interactivo con FDI y trazabilidad clínica"
git push
```

**Ticket Continuum**: `Frontend/Backend — Odontograma interactivo 1.0`; estado `En validación` hasta pasar pruebas, después `Completado`.

## Limitaciones y seguridad antes de producción

- La vista de superficies es una **representación diagramática esquemática**, no una imagen diagnóstica de anatomía dental ni un sustituto de la evaluación clínica.
- Hay estados clínicos simplificados y sus semánticas deben validarse con odontólogos. La posición «Sin evaluar» no equivale a «Presente».
- Una sola referencia FDI no define formalmente la nomenclatura universal de supernumerarios. Se usa un ID local distinto, con posición, para no atribuirle un código FDI inventado. Antes de intercambio con HIS debe mapearse la terminología según el estándar de destino.
- No habilitar con datos reales hasta efectuar revisión técnica/legal en Chile: control de acceso, auditoría robusta, cifrado, backups, políticas de retención, derechos de pacientes, firmas, consentimiento y pruebas de seguridad. La app no constituye una certificación normativa.

## Referencia normativa técnica

ISO 3950:2016, *Dentistry — Designation system for teeth and areas of the oral cavity* (identificación de piezas normales con dos dígitos). https://www.iso.org/standard/68292.html
