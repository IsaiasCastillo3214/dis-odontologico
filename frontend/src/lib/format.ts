const tz = 'America/Santiago'

export function chileToday(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(new Date())
  const get = (name: string) => parts.find((part) => part.type === name)?.value || ''
  return `${get('year')}-${get('month')}-${get('day')}`
}

/** Fecha civil del evento en la zona horaria de Chile, independiente del equipo del usuario. */
export function isoDateChile(iso: string): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(new Date(iso))
  const get = (name: string) => parts.find((part) => part.type === name)?.value || ''
  return `${get('year')}-${get('month')}-${get('day')}`
}

/** Avanza o retrocede meses, ajustando el día al último día válido. */
export function addMonths(iso: string, delta: number): string {
  const source = dateObject(iso)
  const day = source.getDate()
  const target = new Date(source.getFullYear(), source.getMonth() + delta, 1, 12)
  const last = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate()
  target.setDate(Math.min(day, last))
  return `${target.getFullYear()}-${String(target.getMonth() + 1).padStart(2, '0')}-${String(target.getDate()).padStart(2, '0')}`
}

export function dateObject(iso: string): Date {
  return new Date(`${iso}T12:00:00`)
}

export function addDays(iso: string, days: number): string {
  const date = dateObject(iso)
  date.setDate(date.getDate() + days)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

export function weekDates(iso: string): string[] {
  const day = dateObject(iso).getDay()
  const monday = addDays(iso, -(day === 0 ? 6 : day - 1))
  return Array.from({ length: 7 }, (_, index) => addDays(monday, index))
}

export function fullDate(iso: string): string {
  return new Intl.DateTimeFormat('es-CL', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(dateObject(iso))
}

export function shortDate(iso: string): string {
  return new Intl.DateTimeFormat('es-CL', { day: '2-digit', month: 'short' }).format(dateObject(iso))
}

export function timeChile(iso: string): string {
  return new Intl.DateTimeFormat('es-CL', {
    timeZone: tz, hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(new Date(iso))
}

export function dateChile(iso: string): string {
  return new Intl.DateTimeFormat('es-CL', { timeZone: tz, day: '2-digit', month: 'short', year: 'numeric' }).format(new Date(iso))
}

export function initials(value: string): string {
  return value.trim().split(/\s+/).slice(0, 2).map((word) => word.charAt(0)).join('').toUpperCase() || '—'
}
