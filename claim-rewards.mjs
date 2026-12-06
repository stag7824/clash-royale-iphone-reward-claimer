// Codex Computer Use adapter. Terminal users can run claim-rewards.py directly.
import { readFile } from 'node:fs/promises'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const delay = ms => new Promise(resolve => setTimeout(resolve, ms))
const app = 'iPhone Mirroring'

// Mirror chrome stays fixed in Mac points as the phone display scales.
function sampleAxis(reference, pixels, before, after, backingScale) {
  const start = before * backingScale
  const ratio = (pixels - start - after * backingScale) / (reference - 2 * (before + after))
  return Array.from({ length: reference }, (_, i) =>
    Math.min(pixels - 1, Math.max(0, Math.round(start + (i - 2 * before) * ratio))))
}

function matches(frame, pattern, dy = 0) {
  const { points, tolerance = 35, fraction = 0.88 } = pattern
  let hits = 0
  for (const [x, y, red, green, blue] of points) {
    const offset = (frame.rows[y + dy] * frame.width + frame.columns[x]) * 4
    const rgb = frame.data
    if (Math.max(Math.abs(rgb[offset] - red), Math.abs(rgb[offset + 1] - green),
      Math.abs(rgb[offset + 2] - blue)) <= tolerance) hits++
  }
  return hits >= points.length * fraction
}

function findControl(frame, rules) {
  for (const rule of rules) {
    if (!rule.patterns.every(pattern => matches(frame, pattern))) continue
    if (!rule.movingButton) return { rule, tap: rule.tap }
    const { pattern, minY, maxY } = rule.movingButton
    for (let y = minY; y <= maxY; y++) {
      if (matches(frame, pattern, y - rule.tap[1])) return { rule, tap: [rule.tap[0], y] }
    }
  }
}

function findScaledControl(frame, rules) {
  // Sky exposes screenshot pixels directly. Try the Retina and standard
  // backing scales and use the mapping that recognized the whole reward.
  for (const backingScale of [2, 1]) {
    const columns = sampleAxis(544, frame.width, 8, 8, backingScale)
    const rows = sampleAxis(1202, frame.height, 38, 8, backingScale)
    const control = findControl({ ...frame, columns, rows }, rules)
    if (control) {
      const [x, y] = control.tap
      return { rule: control.rule, tap: [columns[x], rows[y]] }
    }
  }
}

export async function claimRewards({ maxActions = 1000, maxMisses = 5, checkOnly = false, onAction = () => {} } = {}) {
  const { sky } = await import('@oai/sky')
  const { default: jpeg } = await import('jpeg-js')
  const rules = JSON.parse(await readFile(new URL('./reward-screens.json', import.meta.url), 'utf8'))
  const counts = {}
  let misses = 0
  for (let actions = 0; actions < maxActions;) {
    const state = await sky.get_app_state({ app })
    if (!state.screenshot) return { counts, reason: 'Mirror unavailable' }
    const frame = jpeg.decode(await readFile(fileURLToPath(state.screenshot.url)), { useTArray: true })
    const control = findScaledControl(frame, rules)
    if (checkOnly) return { reason: control?.rule.name || 'No recognized reward control' }
    if (!control) {
      if (++misses >= maxMisses) return { counts, reason: 'No recognized reward control' }
      await delay(400)
      continue
    }
    misses = 0
    const { rule, tap: [x, y] } = control
    await sky.click({ app, x, y })
    counts[rule.name] = (counts[rule.name] || 0) + 1
    actions++
    onAction(rule.name)
    await delay(rule.delay || 300)
  }
  return { counts, reason: 'Batch complete' }
}

if (typeof process !== 'undefined' && process.argv?.[1] &&
    pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const { spawnSync } = await import('node:child_process')
  const script = fileURLToPath(new URL('./claim-rewards.py', import.meta.url))
  const result = spawnSync('/usr/bin/python3', [script, ...process.argv.slice(2)], { stdio: 'inherit' })
  process.exitCode = result.status ?? 1
}
