import { useEffect, useMemo, useRef, useState } from 'react'
import { url, useGet } from './api.js'
import {
  BINS, DIFFERENCE_BANDS, NO_DATA, binLabel, commonDates, compareGrids, comparisonPair,
  fmt, fmtDate, fmtDifference, nearestDate, nearestReportingStation, yearWindow,
} from './lib.js'
import MapView from './MapView.jsx'
import HistoryChart from './HistoryChart.jsx'

const control = 'rounded border border-gray-300 bg-white px-2 py-1 text-sm disabled:opacity-40'

function Legend({ showStations, comparing }) {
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

function CellPanel({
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

export default function App() {
  const [pickedModel, setPickedModel] = useState(null)
  const [pickedDate, setPickedDate] = useState(null)
  const [compare, setCompare] = useState(false)
  const [showStations, setShowStations] = useState(true)
  const [cell, setCell] = useState(null)
  const [selectedStation, setSelectedStation] = useState(null)

  const models = useGet('/api/models')
  const grids = useGet('/api/grids')
  const modelList = models.data?.data ?? []
  const model =
    modelList.find((m) => m.model_id === pickedModel) ??
    modelList.find((m) => m.is_default) ??
    modelList[0]
  const pair = comparisonPair(modelList, model?.model_version)
  const comparing = compare && Boolean(pair)
  const modelId = comparing ? pair.baseline2.model_id : model?.model_id
  const baseline1Id = comparing ? pair.baseline1.model_id : null

  const dates = useGet(modelId ? url('/api/dates', { model_id: modelId }) : null)
  const baseline1Dates = useGet(baseline1Id ? url('/api/dates', { model_id: baseline1Id }) : null)
  const dateList = useMemo(() => {
    const primary = dates.currentData?.data ?? []
    return comparing ? commonDates(primary, baseline1Dates.currentData?.data ?? []) : primary
  }, [comparing, dates.currentData, baseline1Dates.currentData])
  const date = dateList.length ? nearestDate(dateList, pickedDate ?? dateList.at(-1)) : null
  const index = dateList.indexOf(date)

  const map = useGet(date ? url('/api/map', { date, model_id: modelId }) : null)
  const baseline1Map = useGet(date && baseline1Id ? url('/api/map', { date, model_id: baseline1Id }) : null)
  const stations = useGet(date && (showStations || cell) ? url('/api/stations', { date }) : null)

  const mapData = map.currentData ?? (!comparing && map.data?.model_id === modelId ? map.data : undefined)
  const primaryValues = useMemo(
    () => new Map(mapData?.data?.map((d) => [d.grid_id, d.pm25_pred]) ?? []),
    [mapData],
  )
  const baseline1Values = useMemo(
    () => new Map(baseline1Map.currentData?.data?.map((d) => [d.grid_id, d.pm25_pred]) ?? []),
    [baseline1Map.currentData],
  )
  const values = useMemo(
    () => comparing ? compareGrids(baseline1Values, primaryValues) : primaryValues,
    [comparing, baseline1Values, primaryValues],
  )
  const stationList = stations.currentData?.data
  const gridId = cell?.properties.grid_id

  const requests = [models, grids, dates, baseline1Dates, map, baseline1Map, stations]
  const failed = requests.filter((r) => r.error)
  const busy = requests.some((r) => r.loading)
  let notice = null
  if (models.data?.count === 0) {
    notice = 'Chưa có mô hình nào được nạp dữ liệu.'
  } else if (comparing && dates.currentData && baseline1Dates.currentData && !dateList.length) {
    notice = 'Hai mô hình không có ngày dữ liệu chung.'
  } else if (comparing && map.currentData && baseline1Map.currentData && !values.size) {
    notice = 'Ngày đã chọn không có ô với đủ hai ước tính.'
  } else if (dates.currentData?.count === 0) {
    notice = 'Mô hình này chưa có dữ liệu ngày.'
  } else if (map.currentData?.count === 0) {
    notice = 'Không có dữ liệu cho ngày đã chọn.'
  }

  return (
    <div className="flex min-h-dvh flex-col bg-white text-gray-900 md:h-dvh">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-gray-200 px-4 py-2">
        <div className="min-w-64 flex-1">
          <h1 className="font-semibold">PM2.5 Hà Nội, lưới 1 km</h1>
          <p className="text-xs text-gray-600">
            Ước tính hồi cứu trung bình ngày (µg/m³). Không phải dự báo, không phải chỉ số AQI.
          </p>
        </div>

        <label className="flex max-w-full items-center gap-2 text-sm whitespace-nowrap">
          Mô hình
          <select
            className={`${control} min-w-0`}
            value={model?.model_id ?? ''}
            disabled={comparing}
            onChange={(e) => setPickedModel(e.target.value)}
          >
            {modelList.map((m) => (
              <option key={m.model_id} value={m.model_id}>
                {m.label}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={comparing} disabled={!pair} onChange={(e) => setCompare(e.target.checked)} />
          Chênh lệch Baseline 2 − Baseline 1
        </label>

        <div className="flex items-center gap-1 text-sm">
          <label htmlFor="date">Ngày</label>
          <button
            className={control}
            disabled={index <= 0}
            onClick={() => setPickedDate(dateList[index - 1])}
            aria-label="Ngày trước"
          >
            ‹
          </button>
          <input
            id="date"
            type="date"
            className={control}
            value={date ?? ''}
            min={dateList[0]}
            max={dateList.at(-1)}
            onChange={(e) => e.target.value && setPickedDate(e.target.value)}
          />
          <button
            className={control}
            disabled={index < 0 || index >= dateList.length - 1}
            onClick={() => setPickedDate(dateList[index + 1])}
            aria-label="Ngày sau"
          >
            ›
          </button>
        </div>

        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={showStations} onChange={(e) => setShowStations(e.target.checked)} />
          Lớp trạm quan trắc
        </label>
      </header>

      {failed.length > 0 && (
        <div role="alert" className="flex items-center gap-3 bg-red-50 px-4 py-2 text-sm text-red-800">
          {failed[0].error}
          <button className="underline" onClick={() => failed.forEach((r) => r.retry())}>
            Thử lại
          </button>
        </div>
      )}

      <main className="flex flex-1 flex-col md:min-h-0 md:flex-row">
        <div
          className={
            cell
              ? 'relative h-[60vh] shrink-0 md:h-auto md:min-h-0 md:flex-1 md:shrink'
              : 'relative min-h-[60vh] flex-1 md:min-h-0'
          }
        >
          <MapView
            geojson={grids.data}
            values={values}
            comparing={comparing}
            stations={showStations ? stationList : undefined}
            selectedId={cell?.properties.grid_id}
            onSelect={(feature, station = null) => {
              setCell(feature)
              setSelectedStation(station)
            }}
          />
          <Legend showStations={showStations} comparing={comparing} />
          {(busy || notice) && (
            <div
              role="status"
              className="absolute top-2 left-1/2 z-10 -translate-x-1/2 rounded bg-white/95 px-3 py-1 text-xs shadow"
            >
              {busy ? 'Đang tải…' : notice}
            </div>
          )}
        </div>

        {cell && model && date && (
          <CellPanel
            key={cell.properties.grid_id}
            feature={cell}
            model={model}
            date={date}
            range={{ min: dateList[0], max: dateList.at(-1) }}
            value={values.get(gridId)}
            comparison={comparing ? { baseline1: baseline1Values.get(gridId), baseline2: primaryValues.get(gridId) } : null}
            loading={map.loading || baseline1Map.loading}
            stationRequest={stations}
            selectedStation={selectedStation}
            onStation={setSelectedStation}
            onClose={() => setCell(null)}
          />
        )}
      </main>
    </div>
  )
}
