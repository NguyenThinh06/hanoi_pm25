import { useEffect, useRef, useState } from 'react'
import { url, useGet } from './api.js'
import { fmt, fmtDate, fmtDifference, nearestReportingStation, yearWindow } from './lib.js'
import HistoryChart from './HistoryChart.jsx'

const control = 'rounded border border-gray-300 bg-white px-2 py-1 text-sm disabled:opacity-40'

export default function CellPanel({
  feature, model, date, range, value, comparison, loading, stationRequest, selectedStation, onStation, onClose,
}) {
  const { grid_id, centroid_lon, centroid_lat } = feature.properties
  const panelRef = useRef(null)
  const singleMonth = Boolean(range.min && range.max && range.min.slice(0, 7) === range.max.slice(0, 7))
  const [period, setPeriod] = useState('year')
  const effectivePeriod = singleMonth ? 'month' : period
  const [start, end] = yearWindow(date, range.min, range.max, effectivePeriod)

  useEffect(() => {
    if (typeof window !== 'undefined' && window.matchMedia('(max-width: 767px)').matches) {
      panelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
  }, [grid_id])
  const gridPath = `/api/grids/${encodeURIComponent(grid_id)}`
  const history = useGet(
    comparison ? null :
      url(`${gridPath}/history`, { model_id: model.model_id, start, end }),
  )
  const observations = useGet(comparison ? null : url(`${gridPath}/observations`, { start, end }))
  const dailyStations = stationRequest.currentData?.data
  const stations = (dailyStations ?? []).filter((s) => s.grid_id === grid_id)
  const nearest = nearestReportingStation(centroid_lat, centroid_lon, dailyStations ?? [])
  const stationHistory = new Map()
  for (const station of [...stations, ...(selectedStation ? [selectedStation] : [])]) {
    stationHistory.set(station.station_id, { ...station, rows: [] })
  }
  for (const row of observations.currentData?.data ?? []) {
    if (!stationHistory.has(row.station_id)) stationHistory.set(row.station_id, { ...row, rows: [] })
    stationHistory.get(row.station_id).rows.push(row)
  }
  const historyStationId = selectedStation?.station_id
    ?? [...stationHistory].find(([, station]) => station.rows.length)?.[0]
    ?? stationHistory.keys().next().value
  const historyStation = stationHistory.get(historyStationId)
  const stationOptions = [...stationHistory]
  const duplicateName = historyStation && stationOptions.filter(([, s]) => s.station_name === historyStation.station_name).length > 1

  return (
    <aside ref={panelRef} className="w-full shrink-0 border-t border-gray-200 bg-white p-4 md:w-96 md:overflow-y-auto md:border-t-0 md:border-l">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="font-semibold break-all">{grid_id}</h2>
          <p className="text-xs text-gray-600">
            {centroid_lat.toFixed(4)}, {centroid_lon.toFixed(4)}
          </p>
        </div>
        <button className="px-2 text-lg text-gray-500" onClick={onClose} aria-label="Đóng">
          ×
        </button>
      </div>

      {comparison ? (
        <section className="mt-3" aria-label="So sánh hai mô hình">
          <p className="text-xs text-gray-600">Ước tính cho ô 1 km · {fmtDate(date)}</p>
          <dl className="mt-1 space-y-1 text-sm tabular-nums">
            <div className="flex justify-between gap-2">
              <dt>Baseline 1</dt><dd>{loading ? '…' : `${fmt(comparison.baseline1)} µg/m³`}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt>Baseline 2</dt><dd>{loading ? '…' : `${fmt(comparison.baseline2)} µg/m³`}</dd>
            </div>
            <div className="flex justify-between gap-2 border-t border-gray-200 pt-1 font-semibold">
              <dt>Baseline 2 − Baseline 1</dt><dd>{loading ? '…' : `${fmtDifference(value)} µg/m³`}</dd>
            </div>
          </dl>
        </section>
      ) : (
        <section className="mt-3">
          <p className="text-xs text-gray-600">
            Ước tính mô hình cho ô 1 km · {fmtDate(date)} · {model.label}
          </p>
          <p className="text-2xl font-semibold tabular-nums">
            {loading ? '…' : `${fmt(value)} µg/m³`}
          </p>
          {!loading && value != null && (
            <p className="text-xs text-gray-500 tabular-nums">Giá trị API: {value}</p>
          )}
        </section>
      )}

      <section className="mt-3 rounded border border-gray-200 p-2" aria-label="Trạm có số đo gần nhất">
        <h3 className="text-xs font-medium">Trạm có số đo đạt chuẩn gần tâm ô nhất</h3>
        <p className="mt-1 text-sm">
          {nearest ? (
            <>
              <b>{nearest.station.station_name}</b> · {fmt(nearest.distanceKm)} km ·{' '}
              <b>{fmt(nearest.station.pm25_observed)} µg/m³</b>
            </>
          ) : stationRequest.loading ? 'Đang tải số đo ngày…' : stationRequest.error ? (
            <button className="underline" onClick={stationRequest.retry}>Tải lại số đo ngày</button>
          ) : 'Không có trạm nào có số đo đạt chuẩn trong ngày này.'}
        </p>
        <p className="mt-1 text-xs text-gray-600">{fmtDate(date)} · Ngày đạt chuẩn có từ 18 giờ đo hợp lệ.</p>
      </section>

      {stations.length > 0 && (
        <section className="mt-3 rounded border border-gray-200 p-2">
          <p className="text-xs font-medium">Quan trắc tại trạm trong ô (số đo thực)</p>
          <ul className="mt-1.5 space-y-2">
            {stations.map((s) => (
              <li key={s.station_id} className="text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="min-w-0 font-medium">{s.station_name}</span>
                  <span className="shrink-0 tabular-nums">
                    {s.has_observation ? <b>{fmt(s.pm25_observed)} µg/m³</b> : (
                      <span className="text-gray-500">không có số đo</span>
                    )}
                  </span>
                </div>
                {s.has_observation && (
                  <p className="text-xs text-gray-600">
                    Số giờ hợp lệ: {s.pm25_valid_hours ?? '—'}/24
                    {!s.is_valid_day && (
                      <span className="text-amber-700"> · ⚠ Dưới 18 giờ, không đạt chuẩn ngày</span>
                    )}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {!comparison && (
        <section className="mt-4">
          <h3 className="mb-1 text-sm font-medium">
            Lịch sử PM2.5 (µg/m³)
          </h3>
          <div className="mb-2 flex flex-wrap gap-2">
            <label className="flex flex-col gap-1 text-xs text-gray-600">
              Khoảng thời gian
              <select
                className={control}
                value={effectivePeriod}
                disabled={singleMonth}
                onChange={(e) => setPeriod(e.target.value)}
              >
                <option value="month">Tháng đang xem</option>
                {!singleMonth && <option value="year">Năm đang xem</option>}
              </select>
            </label>
            {historyStation && (
              <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-gray-600">
                Trạm quan trắc
                <select className={control} value={historyStationId} onChange={(e) => {
                  const station = stationHistory.get(e.target.value)
                  onStation({ station_id: station.station_id, station_name: station.station_name })
                }}>
                  {stationOptions.map(([id, station]) => (
                    <option key={id} value={id}>{station.station_name} · {id}</option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <p className="mb-2 text-xs text-gray-600">
            {fmtDate(start)} – {fmtDate(end)}{duplicateName && ` · ${historyStationId}`}
          </p>
          {observations.error ? (
            <p className="mb-2 text-xs text-red-700">
              {observations.error}{' '}<button className="underline" onClick={observations.retry}>Tải lại số đo</button>
            </p>
          ) : observations.loading ? (
            <p role="status" className="mb-2 text-xs text-gray-600">Đang tải số đo tại trạm…</p>
          ) : !historyStation?.rows.length && (
            <p className="mb-2 text-xs text-gray-600">
              {historyStation ? 'Trạm này' : 'Ô này'} không có số đo đạt chuẩn trong khoảng đã chọn.
            </p>
          )}
          {history.error ? (
            <p className="text-sm text-red-700">
              {history.error}{' '}
              <button className="underline" onClick={history.retry}>
                Thử lại
              </button>
            </p>
          ) : history.currentData ? (
            <HistoryChart key={`${model.model_id}/${start}/${end}/${historyStationId}`}
              series={history.currentData.data} observed={historyStation?.rows} date={date} />
          ) : (
            <p className="text-sm text-gray-500">Đang tải…</p>
          )}
        </section>
      )}
    </aside>
  )
}
