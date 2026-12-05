import { useState } from 'react'
import { BINS, DIFFERENCE_BANDS, NO_DATA, binLabel } from './lib.js'

export default function Legend({ showStations, comparing }) {
  const [open, setOpen] = useState(() =>
    typeof window === 'undefined' ? true : window.matchMedia('(min-width: 768px)').matches,
  )
  const bands = comparing ? DIFFERENCE_BANDS : BINS.map((bin, i) => ({ ...bin, label: binLabel(i) }))
  return (
    <div className="absolute bottom-6 left-2 z-10 max-w-[calc(100%-1rem)] rounded bg-white/95 text-xs shadow">
      <button
        type="button"
        className="flex w-full items-center justify-between gap-3 px-2.5 py-1.5 text-left font-medium"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span>{comparing ? 'Chú giải chênh lệch (µg/m³)' : 'Chú giải PM2.5 (µg/m³)'}</span>
        <span className="text-gray-500" aria-hidden="true">{open ? '−' : '+'}</span>
      </button>
      {open && (
        <div className="border-t border-gray-200 px-2.5 pt-1.5 pb-2">
          {comparing && <p className="mb-1 text-[11px] text-gray-600">Baseline 2 − Baseline 1</p>}
          {bands.map((b) => (
            <div key={b.color} className="flex items-center gap-2">
              <span className="h-3 w-5 shrink-0" style={{ background: b.color }} />
              {b.label}
            </div>
          ))}
          <div className="flex items-center gap-2">
            <span className="h-3 w-5 shrink-0" style={{ background: NO_DATA }} />
            Không có dữ liệu
          </div>
          {showStations && (
            <div className="mt-2 border-t border-gray-200 pt-1">
              <p className="mb-1 font-medium">Trạm (số đo thực)</p>
              <div className="flex items-center gap-2">
                <span className="ml-1 h-3 w-3 shrink-0 rounded-full border-2 border-gray-900 bg-orange-300" />
                Đạt chuẩn ngày
              </div>
              <div className="flex items-center gap-2">
                <span className="ml-1 h-3 w-3 shrink-0 rounded-full border-2 border-dashed border-gray-900 bg-orange-300" />
                ⚠ Dưới 18 giờ hợp lệ
              </div>
              <div className="flex items-center gap-2">
                <span className="ml-1 h-3 w-3 shrink-0 rounded-full border border-gray-600 bg-white" />
                Không có số đo
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
