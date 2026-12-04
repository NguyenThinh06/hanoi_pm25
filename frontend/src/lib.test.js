import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  BINS, DIFFERENCE_BANDS, NO_DATA, binLabel, colorFor, commonDates, compareGrids, comparisonPair,
  dayNum, differenceColor, fmtDate, fmtDifference, nearestDate, nearestReportingStation, yearWindow,
} from './lib.js'

test('thang màu: biên thuộc bin trên, thiếu dữ liệu không thành 0', () => {
  assert.equal(colorFor(0), BINS[0].color)
  assert.equal(colorFor(14.99), BINS[0].color)
  assert.equal(colorFor(15), BINS[1].color)
  assert.equal(colorFor(1000), BINS.at(-1).color)
  assert.equal(colorFor(null), NO_DATA)
  assert.equal(colorFor(undefined), NO_DATA)
})

test('nhãn chú giải', () => {
  assert.equal(binLabel(0), '< 15')
  assert.equal(binLabel(2), '25–37.5')
  assert.equal(binLabel(BINS.length - 1), '≥ 150')
})

test('chênh lệch dùng cặp cùng phiên bản và ngày chung', () => {
  const b1 = { model_id: 'Baseline_1_OpenAQ_Meteo:v1', model_version: 'v1' }
  const b2 = { model_id: 'Baseline_2_OpenAQ_Meteo_Sat:v1', model_version: 'v1' }
  const newer = { model_id: 'Baseline_2_OpenAQ_Meteo_Sat:v2', model_version: 'v2', is_default: true }
  assert.deepEqual(comparisonPair([newer, b1, b2], 'v2'), { baseline1: b1, baseline2: b2 })
  assert.equal(comparisonPair([newer, b1], 'v2'), null)
  assert.deepEqual(commonDates(['2024-01-01', '2024-01-02'], ['2024-01-02', '2024-01-03']), ['2024-01-02'])
})

test('chênh lệch tính B2 − B1 và giữ nguyên ô thiếu dữ liệu', () => {
  const b1 = new Map([['a', 0], ['b', 5], ['c', 5], ['d', null], ['f', 3]])
  const b2 = new Map([['a', 2], ['b', 5], ['c', 2], ['d', 3], ['e', 2]])
  assert.deepEqual([...compareGrids(b1, b2)], [['a', 2], ['b', 0], ['c', -3]])
  assert.equal(differenceColor(0), DIFFERENCE_BANDS[3].color)
  assert.equal(differenceColor(-1), differenceColor(1))
  assert.equal(differenceColor(-5), DIFFERENCE_BANDS[2].color)
  assert.equal(differenceColor(5), DIFFERENCE_BANDS[4].color)
  assert.equal(differenceColor(-10), DIFFERENCE_BANDS[1].color)
  assert.equal(differenceColor(10), DIFFERENCE_BANDS[5].color)
  assert.equal(differenceColor(-11), DIFFERENCE_BANDS[0].color)
  assert.equal(differenceColor(11), DIFFERENCE_BANDS[6].color)
  assert.equal(differenceColor(undefined), NO_DATA)
  assert.equal(fmtDifference(-0.001), fmtDifference(0))
  assert.ok(fmtDifference(2).startsWith('+'))
  assert.ok(fmtDifference(-2).startsWith('−'))
})

test('ngày không lệch múi giờ', () => {
  assert.equal(dayNum('2024-03-01') - dayNum('2024-02-29'), 1)
  assert.equal(fmtDate('2024-01-15'), '15/01/2024')
})

test('nearestDate chọn ngày kế tiếp, hết thì ngày cuối', () => {
  const d = ['2024-01-01', '2024-01-03']
  assert.equal(nearestDate(d, '2024-01-02'), '2024-01-03')
  assert.equal(nearestDate(d, '2023-01-01'), '2024-01-01')
  assert.equal(nearestDate(d, '2025-01-01'), '2024-01-03')
})

test('yearWindow kẹp theo min/max và không vượt 366 ngày', () => {
  assert.deepEqual(yearWindow('2026-05-01', '2021-01-01', '2026-09-30'), ['2026-01-01', '2026-09-30'])
  assert.deepEqual(yearWindow('2024-06-01', '2024-01-05', '2024-01-31'), ['2024-01-05', '2024-01-31'])
  const [s, e] = yearWindow('2024-06-01', '2021-01-01', '2026-09-30')
  assert.ok(dayNum(e) - dayNum(s) + 1 <= 366)
})

test('trạm gần nhất dùng số đo hữu hạn và đủ 18 giờ của ngày đã chọn', () => {
  const valid = { station_id: 'valid', latitude: 0, longitude: 0.1, is_valid_day: true,
    pm25_valid_hours: 18, pm25_observed: 0 }
  const stations = [
    { ...valid, station_id: 'partial', longitude: 0, pm25_valid_hours: 17 },
    { ...valid, station_id: 'missing', longitude: 0, pm25_observed: null },
    { ...valid, station_id: 'far', longitude: 1 },
    valid,
  ]
  const nearest = nearestReportingStation(0, 0, stations)
  assert.equal(nearest.station, valid)
  assert.ok(Math.abs(nearest.distanceKm - 11.1195) < 0.001)
  assert.equal(nearestReportingStation(0, 0, stations.slice(0, 2)), null)
})
