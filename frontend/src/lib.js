// Thang màu cố định theo nồng độ µg/m³, KHÔNG phải hạng AQI.
// Ngưỡng 15–75 lấy từ mức hướng dẫn và các mức trung gian 24 giờ của WHO 2021.
export const BINS = [
  { max: 15, color: '#fde8d8' },
  { max: 25, color: '#fbcfb0' },
  { max: 37.5, color: '#f7ae82' },
  { max: 50, color: '#f08a5a' },
  { max: 75, color: '#e0633c' },
  { max: 100, color: '#c23f2a' },
  { max: 150, color: '#92271f' },
  { max: Infinity, color: '#5c1616' },
]
export const NO_DATA = '#d1d5db'

export const DIFFERENCE_BANDS = [
  { label: '< −10', color: '#14547e' },
  { label: '−10 đến < −5', color: '#3584b4' },
  { label: '−5 đến < −1', color: '#a8d6ed' },
  { label: '−1 đến +1', color: '#fff9ea' },
  { label: '> +1 đến +5', color: '#edbf90' },
  { label: '> +5 đến +10', color: '#c6773d' },
  { label: '> +10', color: '#89391f' },
]

export function differenceColor(value) {
  if (!Number.isFinite(value)) return NO_DATA
  const magnitude = Math.abs(value)
  const band = magnitude <= 1 ? 0 : magnitude <= 5 ? 1 : magnitude <= 10 ? 2 : 3
  return DIFFERENCE_BANDS[3 + Math.sign(value) * band].color
}

export function comparisonPair(models, preferredVersion) {
  const baseline1 = new Map(
    models.filter((m) => m.model_id.startsWith('Baseline_1_OpenAQ_Meteo:'))
      .map((m) => [m.model_version, m]),
  )
  const baseline2 = models.filter((m) =>
    m.model_id.startsWith('Baseline_2_OpenAQ_Meteo_Sat:') && baseline1.has(m.model_version))
  const b2 = baseline2.find((m) => m.model_version === preferredVersion)
    ?? baseline2.find((m) => m.is_default) ?? baseline2[0]
  return b2 ? { baseline1: baseline1.get(b2.model_version), baseline2: b2 } : null
}

export function commonDates(first, second) {
  const other = new Set(second)
  return first.filter((day) => other.has(day))
}

export function compareGrids(baseline1, baseline2) {
  const differences = new Map()
  for (const [grid, value2] of baseline2) {
    const value1 = baseline1.get(grid)
    if (Number.isFinite(value1) && Number.isFinite(value2)) {
      differences.set(grid, value2 - value1)
    }
  }
  return differences
}

export const colorFor = (v) =>
  v == null ? NO_DATA : BINS.find((b) => v < b.max).color

export const binLabel = (i) => {
  const lo = BINS[i - 1]?.max
  const hi = BINS[i].max
  if (lo === undefined) return `< ${hi}`
  return hi === Infinity ? `≥ ${lo}` : `${lo}–${hi}`
}

export const fmt = (v) =>
  v == null
    ? '—'
    : v.toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export const fmtDifference = (value) => {
  if (!Number.isFinite(value)) return '—'
  const magnitude = fmt(Math.abs(value))
  const sign = Math.abs(value) < 0.005 ? '' : value < 0 ? '−' : '+'
  return `${sign}${magnitude}`
}

// Ngày là chuỗi lịch Hà Nội; tính trên UTC để không bị lệch múi giờ của trình duyệt.
export const dayNum = (iso) => Date.parse(`${iso}T00:00:00Z`) / 86400000

export const fmtDate = (iso) => iso.split('-').reverse().join('/')

export function nearestReportingStation(latitude, longitude, stations) {
  const rad = Math.PI / 180
  const lat = latitude * rad
  let nearest = null
  for (const station of stations) {
    if (!station.is_valid_day || !(station.pm25_valid_hours >= 18) || !Number.isFinite(station.pm25_observed)
      || !Number.isFinite(station.latitude) || !Number.isFinite(station.longitude)) continue
    const stationLat = station.latitude * rad
    const a = Math.sin((stationLat - lat) / 2) ** 2
      + Math.cos(lat) * Math.cos(stationLat) * Math.sin((station.longitude - longitude) * rad / 2) ** 2
    const distanceKm = 6371.0088 * 2 * Math.asin(Math.min(1, Math.sqrt(a)))
    if (!nearest || distanceKm < nearest.distanceKm) nearest = { station, distanceKm }
  }
  return nearest
}

// Ngày có dữ liệu gần nhất, ưu tiên ngày sau; `dates` tăng dần.
export const nearestDate = (dates, target) =>
  dates.find((d) => d >= target) ?? dates.at(-1)

// Cửa sổ lịch sử: cả năm chứa ngày chọn, luôn ≤ 366 ngày theo giới hạn API.
export const yearWindow = (date, min, max, period = 'year') => {
  const y = date.slice(0, 4)
  const month = date.slice(0, 7)
  const start = period === 'month' ? `${month}-01` : `${y}-01-01`
  const end = period === 'month'
    ? new Date(Date.UTC(+y, +month.slice(5), 0)).toISOString().slice(0, 10)
    : `${y}-12-31`
  return [start < min ? min : start, end > max ? max : end]
}
