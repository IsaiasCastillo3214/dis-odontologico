# DIS Odontológico — Panel de Administración 1.0

**Versión frontend:** `0.9.0`  
**Nuevo módulo Django:** `apps.administration`  
**Alcance:** gestión de usuarios, membresías, roles, sucursales, clínicas y bitácora, restringida por organización. **No administra contraseñas existentes, perfiles de odontólogo ni licencias/permisos globales del servidor.**

## Funcionalidades

- Menú **Administración** visible para usuarios con rol `ADMIN` en su clínica o superusuarios.
- Usuarios: crear cuenta, asignar uno o más roles autorizados, limitar acceso a sucursales, activar/desactivar acceso y editar datos de contacto.
- Usuarios con rol `DENTIST` requieren también crear su **perfil profesional** y asignación a sucursal mediante el flujo profesional actual; asignar un rol no crea por sí solo la ficha del odontólogo.
- Clínica: ver y actualizar razón social, correo y teléfono. El superusuario también puede crear clínicas y actualizar nombre/RUT y estado.
- Sucursales: crear, editar y desactivar cuando no existan citas futuras vigentes.
- Auditoría: registra actor, acción, objeto y fecha, sin contraseñas.
- Seguridad: un administrador de clínica no puede consultar otra clínica, otorgar el rol `ADMIN`, editar otro administrador, cambiar cuentas superusuario ni modificar su propia cuenta. Las acciones se verifican **en Django**, no solamente en React.
- No se eliminan cuentas ni registros administrativos físicamente; se desactivan.

## Instalación segura — Windows 11

**IMPORTANTE:** detener `runserver` y Vite, comprobar `git status` y realizar respaldo de PostgreSQL antes de modificar archivos.

1. Extraer el ZIP a una carpeta temporal **fuera** de `C:\Annularity\dis-odontologico`.
2. Copiar **solo** `backend\apps\administration` del ZIP a `C:\Annularity\dis-odontologico\backend\apps\administration`. No reemplazar otros módulos Django.
3. Copiar el **contenido** de la carpeta `frontend` del ZIP dentro de `C:\Annularity\dis-odontologico\frontend`, combinando archivos. **No eliminar** el directorio actual ni sus `.env`, `node_modules` y archivos propios. El ZIP contiene el frontend **completo**, incluidos `package.json` y `tsconfig.json`.
4. Copiar `INSTALAR_ADMINISTRACION.py` a `C:\Annularity\dis-odontologico` (raíz).

### Terminal 1 — Backend

```powershell
cd C:\Annularity\dis-odontologico
.\backend\.venv\Scripts\Activate.ps1

python INSTALAR_ADMINISTRACION.py
cd backend
python manage.py check
python manage.py migrate administration
python manage.py test apps.administration
python manage.py test apps.accounts apps.organizations apps.professionals apps.bookings apps.patients apps.clinical apps.odontogram apps.treatment apps.estimates
python manage.py runserver
```

El paquete contiene la migración `administration/0001_initial.py` para la **bitácora**. No es necesario ejecutar `makemigrations administration` si Django reconoce la migración incluida.

### Terminal 2 — Frontend

```powershell
cd C:\Annularity\dis-odontologico\frontend
npm install
npm run build
npm run dev
```

Abre `http://127.0.0.1:5173` → inicia sesión con superusuario o administrador de clínica → menú **Administración**.

## Checklist manual de validación

- [ ] 01. Carga el menú y muestra únicamente tus clínicas autorizadas.
- [ ] 02. Crear sucursal de prueba con nombre/código y verificar que aparezca también en el selector superior después de actualizar.
- [ ] 03. Crear recepcionista de prueba con correo único, contraseña segura y una sucursal; iniciar sesión con esa cuenta.
- [ ] 04. Editar sucursales permitidas y confirmar que el nuevo alcance se aplique al volver a iniciar sesión.
- [ ] 05. Desactivar la membresía del recepcionista y comprobar que pierde acceso a la clínica sin borrar la cuenta.
- [ ] 06. Como administrador de clínica, intentar asignar `ADMIN`: no debe estar disponible en selector y la API debe rechazarlo con HTTP 400.
- [ ] 07. Como administrador de clínica Demo2, intentar consultar o modificar usuarios/sucursales de Demo: debe devolver HTTP 404.
- [ ] 08. Desde un usuario solo `RECEPTION`, consultar la API administrativa: debe recibir 403 o 404, sin datos.
- [ ] 09. Intentar que el administrador modifique su propio rol o se desactive: debe recibir HTTP 403.
- [ ] 10. Verificar que las creaciones y modificaciones figuran en **Bitácora** con actor y fecha.
- [ ] 11. Como superusuario, crear una clínica ficticia y su primera sucursal.
- [ ] 12. Intentar desactivar una sucursal con reservas futuras activas: debe ser rechazado con HTTP 400.

## Limitaciones y próximos desarrollos

- **Profesionales y especialidades:** gestionables visualmente en Administración 1.1, tras verificar sus asociaciones existentes.
- **Aranceles:** catálogo separado en 1.1, antes de Caja y Pagos.
- **Roles disponibles:** la primera versión permite asignar `RECEPTION` y `DENTIST` por administrador de clínica. Solo un superusuario puede asignar `ADMIN`.
- **Usuarios compartidos entre clínicas:** por seguridad, un administrador de clínica no puede editar la identidad global de una cuenta que también pertenece a otra organización; sí puede gestionar su membresía en la organización autorizada.
- **Cambios administrativos:** se auditan las modificaciones realizadas por esta API. No se registra en esta bitácora todo cambio realizado desde Django Admin u otras API. Antes de producción debe implementarse auditoría transversal.
- **Listado de usuarios:** la API inicial devuelve hasta 500 membresías por clínica; incorporar paginación para clínicas grandes.
- **Contraseñas:** la creación admite contraseña inicial con la validación de Django; todavía falta un flujo propio de invitación, recuperación de acceso y cambio forzado de contraseña. No compartir claves por chat.
- **Seguridad de despliegue:** utilizar HTTPS, configurar límites de sesión, 2FA administrativo, controles antiabuso, auditoría transversal, backups cifrados y revisar cumplimiento chileno antes de datos reales.

## Estado de las comprobaciones

- Código Python: **sintaxis comprobada** mediante `py_compile`.
- React/TypeScript: **sintaxis comprobada** mediante compilador TypeScript.
- Instalador: probado en una estructura temporal y ejecución repetida.
- ZIP: contenido e integridad verificados.
- **Pendiente en tu PC:** ejecución real de Django, migración, pruebas y `npm run build`. El entorno de generación no consiguió acceder al registro npm.

## Commit sugerido (después de aprobar pruebas)

```powershell
cd C:\Annularity\dis-odontologico
git status
git add frontend backend/apps/administration backend/config INSTALAR_ADMINISTRACION.py
git commit -m "feat: implementar panel de administración con roles y sucursales"
git push
```
