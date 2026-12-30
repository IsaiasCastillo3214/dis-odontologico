# DIS odontológico · Administración 1.2 + Agenda 4.1 + Reservas 4.2

Actualización incremental que reutiliza `ProfessionalSchedule`, `ProfessionalUnavailability` y `Appointment`. No instala otro sistema de agenda.

## Instalación en Windows

1. **Respalda PostgreSQL** y detén Django y Vite antes de comenzar.
2. Descomprime el ZIP fuera del proyecto, en una carpeta nueva.
3. Haz doble clic en **`INSTALAR.cmd`**. El instalador detecta `C:\Annularity\dis-odontologico`, crea respaldo del código en `%USERPROFILE%\DIS_backups` y ejecuta `check`, `makemigrations agenda_resources` y `migrate agenda_resources` con el entorno virtual de Django.
4. Inicia Django y Vite como antes.
5. Revisa el checklist de abajo y ejecuta las pruebas automáticas.

**No copies manualmente la carpeta `backend` sobre el proyecto.** El instalador agrega una nueva aplicación y modifica algunos archivos existentes de forma incremental. Si detecta modificaciones incompatibles, **se detiene sin sobrescribirlas**. No elimina ni reinicia PostgreSQL.

### Comprobaciones

```powershell
cd C:\Annularity\dis-odontologico\backend
.\.venv\Scripts\Activate.ps1
python manage.py check
python manage.py showmigrations agenda_resources
python manage.py test apps.agenda_resources apps.bookings apps.appointments
```

```powershell
cd C:\Annularity\dis-odontologico\frontend
npm run build
npm run dev
```

**PostgreSQL es obligatorio para las pruebas de solapamiento:** las restricciones `ExclusionConstraint` no funcionan en SQLite.

## Cambios visibles

- **Administración → Profesionales → Configurar / Crear perfil**: agrega jornadas semanales por sucursal. Los odontólogos solo pueden consultar su jornada en **Mi jornada**; no pueden modificarla.
- **Administración → Sillones dentales**: habilitación opcional por sucursal, sillas numeradas y asignaciones por día y turno. En sucursales que no utilizan sillones, las reservas siguen funcionando sin ellos.
- **Nueva reserva**: calendario mensual, días sin jornada (grises), horarios ocupados o retenidos (rojos), libres (verdes) y retención temporal durante cinco minutos. La retención es una fila temporal en PostgreSQL, no un reloj exclusivo del navegador.

## Reglas importantes

- La modalidad de sillones **solo puede cambiar si no hay citas futuras vigentes en la sucursal**. Esto evita dejar reservas antiguas sin sillón al activar la opción. Para clínicas en operación con citas futuras habrá que diseñar una migración explícita de asignaciones.
- Antes de habilitar sillones, créalos y asigna sus turnos a profesionales que tengan jornada activa.
- La retención vence automáticamente por `expires_at`: los registros vencidos no bloquean nuevas citas aunque aún existan en la tabla. La cancelación manual libera de inmediato.
- La reserva definitiva comprueba estado y propiedad del bloqueo, ámbito, horarios, sillón y conflictos de citas dentro de una transacción. PostgreSQL mantiene la restricción de exclusión para los sillones.
- Las jornadas iniciales creadas junto al perfil se guardan después de crear el perfil mediante las API de horarios existentes. **Si falla una jornada, el perfil puede quedar creado:** el sistema lo avisa para corregir desde el perfil. No hay transacción única entre ambas solicitudes HTTP.
- Las citas existentes sin sillón se conservan. Si una sucursal mantiene la modalidad desactivada, no se solicita un sillón.

## Checklist de aceptación

- [ ] 1. El instalador termina sin errores y `showmigrations agenda_resources` muestra `[X]`.
- [ ] 2. `manage.py check`, tests Django y `npm run build` finalizan correctamente.
- [ ] 3. Al crear un odontólogo, puedes agregar jornadas por día, hora y sucursal.
- [ ] 4. Al editar el perfil puedes ver, agregar, modificar y desactivar jornadas.
- [ ] 5. El odontólogo ve **Mi jornada**, pero recibe `403` al intentar editarla.
- [ ] 6. Un día sin jornada aparece gris y sin horas para reservar.
- [ ] 7. Una hora ocupada/bloqueada aparece roja; horas libres aparecen verdes.
- [ ] 8. En una sucursal sin sillones, las reservas funcionan normalmente.
- [ ] 9. Creas cinco sillones en una sucursal y asignas turnos no superpuestos.
- [ ] 10. No puedes asignar la misma silla a dos odontólogos con horarios superpuestos.
- [ ] 11. Una reserva exige sillón asignado cuando esa opción está activada.
- [ ] 12. Recepcionista A selecciona una hora: aparece un contador de cinco minutos.
- [ ] 13. Recepcionista B, en otro navegador/sesión, no puede reservar ese cupo.
- [ ] 14. Al cancelar o vencer el hold, el cupo vuelve a estar disponible.
- [ ] 15. Al confirmar la reserva, el hold se consume y el sillón queda ocupado.
- [ ] 16. Al cancelar la cita, el sillón vuelve a quedar disponible.
- [ ] 17. Usuarios de otra clínica no pueden acceder ni modificar sillones o retenciones ajenas.
- [ ] 18. Las funciones anteriores de Horarios, Agenda, Presupuestos y Caja siguen funcionando.

### Prueba específica de concurrencia

Abre dos navegadores con **cuentas de recepción diferentes de la misma sucursal** y selecciona el mismo odontólogo, fecha y hora. A debe bloquear primero; B debe ver la hora retenida, y si intenta escribir directamente a la API, Django debe rechazarlo. Repite con dos odontólogos distintos que comparten silla en turnos que no se superponen (no permitas dos usos simultáneos del mismo sillón).

## Pendiente fuera de esta versión

- Asignación masiva de sillones a citas futuras de clínicas ya operativas.
- Filtros por especialidad en la pantalla nueva de búsqueda de cupos (se mantienen los filtros existentes del DIS).
- Métricas e informes, consentimientos, recordatorios y HIS/FHIR.

## Commit sugerido

`feat: integrar jornadas profesionales sillones opcionales y retencion temporal de citas`
