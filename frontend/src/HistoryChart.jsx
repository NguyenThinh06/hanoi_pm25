import { useState } from 'react'
import { dayNum, fmt, fmtDate } from './lib.js'

const W = 360
const H = 190
const LEFT = 30
const RIGHT = 8
const TOP = 10
const BOTTOM = 22

const lines = [
  { field: 'pm25_pred', label: 'Ước tính của mô hình', color: '#2563eb' },
  { field: 'pm25_observed', label: 'Số đo đạt chuẩn tại trạm', color: '#9a3412', dash: '5 3' },
]

export default function HistoryChart({ series, observed = [], date }) {
  const [hover, setHover] = useState(null)
  const byDate = new Map(series.map((row) => [row.date, { ...row }]))
  for (const row of observed) {
    byDate.set(row.date, { ...byDate.get(row.date), date: row.date, pm25_observed: row.pm25_observed })
  }
  const points = [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date))
  const visibleLines = lines
    .map((line) => ({ ...line, points: points.filter((p) => Number.isFinite(p[line.field])) }))
    .filter((line) => line.points.length)
  if (!visibleLines.length) return <p className="text-sm text-gray-500">Không có dữ liệu lịch sử.</p>

  const first = points[0].date
  const last = points.at(-1).date
  const d0 = dayNum(first)
  const days = dayNum(last) - d0
  const maxValue = Math.max(50, ...visibleLines.flatMap(({ field, points }) => points.map((p) => p[field])))
  const step = maxValue <= 100 ? 25 : maxValue <= 200 ? 50 : 100
  const yMax = Math.ceil(maxValue / step) * step
  const yTicks = Array.from({ length: yMax / step + 1 }, (_, i) => i * step)
  const x = (iso) => LEFT + ((dayNum(iso) - d0) / Math.max(days, 1)) * (W - LEFT - RIGHT)
  const y = (v) => H - BOTTOM - (v / yMax) * (H - TOP - BOTTOM)
  const tickDates = Array.from({ length: days + 1 }, (_, index) =>
    new Date((d0 + index) * 86400000).toISOString().slice(0, 10),
  )
  const xTicks = days > 62
    ? tickDates.filter((iso) => iso.endsWith('-01') && (days < 200 || +iso.slice(5, 7) % 2 === 1))
    : tickDates.filter((_, i) => i % 7 === 0)
  const xLabel = (iso) => (days > 62 ? `T${+iso.slice(5, 7)}` : `${iso.slice(8)}/${iso.slice(5, 7)}`)

  function onMove(e) {
    const r = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - r.left) / r.width) * W
    setHover(points.reduce((a, b) => (Math.abs(x(b.date) - px) < Math.abs(x(a.date) - px) ? b : a)))
  }

  const hoverLeft = hover ? (x(hover.date) / W) * 100 : 0
  const selected = byDate.get(date)

  return (
    <div>
      <ul className="mb-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-700">
        {visibleLines.map(({ field, label, color, dash }) => (
          <li key={field} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="w-4 border-t-2" style={{ borderColor: color, borderStyle: dash ? 'dashed' : 'solid' }} />
            {label}
          </li>
        ))}
      </ul>
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="block w-full"
          role="img"
          aria-label={`Lịch sử PM2.5 từ ${fmtDate(first)} đến ${fmtDate(last)}. ${visibleLines.map(({ label }) => label).join(" và ")}.`}
          onPointerMove={onMove}
          onPointerLeave={() => setHover(null)}
        >
          {yTicks.map((t) => (
            <g key={t}>
              <line x1={LEFT} x2={W - RIGHT} y1={y(t)} y2={y(t)} stroke="#e5e7eb" />
              <text x={LEFT - 4} y={y(t) + 3} textAnchor="end" fontSize="9" fill="#6b7280">
                {t}
              </text>
            </g>
          ))}
          {xTicks.map((iso) => (
            <text key={iso} x={x(iso)} y={H - 8} textAnchor="middle" fontSize="9" fill="#6b7280">
              {xLabel(iso)}
            </text>
          ))}
          {visibleLines.map(({ field, color, dash, points }) => (
            <g key={field}>
              <path
                d={points.map((p, i) => {
                  const joined = i > 0 && dayNum(p.date) - dayNum(points[i - 1].date) === 1
                  return `${joined ? 'L' : 'M'}${x(p.date).toFixed(1)} ${y(p[field]).toFixed(1)}`
                }).join('')}
                fill="none" stroke={color} strokeWidth="2" strokeDasharray={dash} strokeLinejoin="round"
              />
              {points.filter((p, i) =>
                dayNum(p.date) - (i > 0 ? dayNum(points[i - 1].date) : -Infinity) !== 1 &&
                (i + 1 < points.length ? dayNum(points[i + 1].date) : Infinity) - dayNum(p.date) !== 1
              ).map((p) => <circle key={p.date} cx={x(p.date)} cy={y(p[field])} r="2.4" fill={color} />)}
            </g>
          ))}
          {selected && <line x1={x(date)} x2={x(date)} y1={TOP} y2={H - BOTTOM} stroke="#111827" strokeDasharray="2 3" />}
          {hover && (
            <g pointerEvents="none">
              <line x1={x(hover.date)} x2={x(hover.date)} y1={TOP} y2={H - BOTTOM} stroke="#9ca3af" />
              {visibleLines.filter(({ field }) => Number.isFinite(hover[field])).map(({ field, color }) => (
                <circle key={field} cx={x(hover.date)} cy={y(hover[field])} r="4" fill={color} stroke="#fff" strokeWidth="2" />
              ))}
            </g>
          )}
        </svg>
        {hover && (
          <div
            className="pointer-events-none absolute top-0 rounded bg-gray-900 px-2 py-1 text-xs whitespace-nowrap text-white"
            style={{
              left: `${hoverLeft}%`,
              transform: hoverLeft > 50 ? 'translateX(calc(-100% - 8px))' : 'translateX(8px)',
            }}
          >
            <div>{fmtDate(hover.date)} · µg/m³</div>
            {visibleLines.map(({ field }) => (
              <div key={field}>{field === 'pm25_pred' ? 'Ước tính' : 'Số đo'} {fmt(hover[field])}</div>
            ))}
          </div>
        )}
      </div>
      <p className="mt-1 text-xs text-gray-600">
        Vạch dọc đánh dấu ngày đang chọn. Khoảng trống là ngày thiếu dữ liệu.
      </p>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-gray-600">Xem bảng số liệu</summary>
        <div className="mt-1 max-h-48 overflow-y-auto">
          <table className="w-full border-collapse">
            <thead className="sticky top-0 bg-white">
              <tr className="border-b border-gray-200 text-left text-gray-500">
                <th className="py-1 font-medium">Ngày</th>
                <th className="py-1 text-right font-medium">Ước tính (µg/m³)</th>
                {observed.length > 0 && <th className="py-1 text-right font-medium">Số đo (µg/m³)</th>}
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.date} className="border-b border-gray-100">
                  <td className="py-0.5">{fmtDate(p.date)}</td>
                  <td className="py-0.5 text-right tabular-nums">{fmt(p.pm25_pred)}</td>
                  {observed.length > 0 && <td className="py-0.5 text-right tabular-nums">{fmt(p.pm25_observed)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
