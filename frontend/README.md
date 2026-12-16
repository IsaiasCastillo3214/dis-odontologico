# DIS Odontológico — Frontend 0.5.0 / Ficha Clínica 1.0

Frontend completo React + TypeScript + Vite, compatible con Agenda 3.0 y Horarios 4.0 (incluye hotfix de motivos).

## Desarrollo local

```powershell
cd C:\Annularity\dis-odontologico\frontend
npm install
npm run build
npm run dev
```

La aplicación usa el proxy de Vite `/api/v1` hacia Django, por defecto `http://127.0.0.1:8000`.

El módulo clínico requiere que esté instalada y migrada la aplicación Django `apps.clinical` incluida en el ZIP. Revisa **LEEME_INSTALACION.md** en la raíz del paquete antes de instalarlo.

**No utiliza `localStorage` para almacenar antecedentes clínicos** ni acepta que perfiles exclusivamente administrativos entren a esa sección. El backend verifica autorización para cada petición; ocultar el menú no constituye una barrera de seguridad.

Versión de desarrollo para **pruebas con información ficticia**, no habilitada para atención clínica real sin verificaciones adicionales.

## Presupuestos 1.0 (frontend v0.8.0)

Nueva pestaña **Ficha clínica → Presupuestos**. Consulta la guía del paquete `LEEME_INSTALACION.md` para configurar la app Django `apps.estimates` y ejecutar las migraciones.

Los valores se expresan como enteros CLP y se ingresan manualmente; este módulo no cobra, no determina impuestos y no sustituye la firma o consentimiento del paciente.
