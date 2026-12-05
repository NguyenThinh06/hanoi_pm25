import { useMemo, useState } from 'react'
import { url, useGet } from './api.js'
import { commonDates, compareGrids, comparisonPair, nearestDate } from './lib.js'
import CellPanel from './CellPanel.jsx'
import Legend from './Legend.jsx'
import MapView from './MapView.jsx'

const control = 'rounded border border-gray-300 bg-white px-2 py-1 text-sm disabled:opacity-40'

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
