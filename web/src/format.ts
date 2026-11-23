const time = new Intl.DateTimeFormat('fr-FR', {
  day: '2-digit',
  month: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
})
const day = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit' })

/** API datetimes are UTC without a "Z" (SQLite): mark them as UTC before parsing. */
function parse(value: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
}

export const formatTime = (value: string) => time.format(parse(value))
export const formatDay = (value: string) => day.format(new Date(`${value}T12:00:00`))
export const formatQty = (q: number | null, unit: string | null) =>
  q === null ? '?' : `${Number.isInteger(q) ? q : q.toFixed(2)} ${unit ?? ''}`.trim()
