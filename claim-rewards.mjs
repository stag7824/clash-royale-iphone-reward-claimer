// Codex Computer Use adapter. Terminal users can run claim-rewards.py directly.
import { readFile } from 'node:fs/promises'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const delay = ms => new Promise(resolve => setTimeout(resolve, ms))
const app = 'iPhone Mirroring'

function matches(frame, pattern, dy = 0) {
  const { points, tolerance = 35, fraction = 0.88 } = pattern
  let hits = 0
  for (const [x, y, red, green, blue] of points) {
    const offset = ((y + dy) * frame.width + x) * 4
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
    if (frame.width !== 544 || frame.height !== 1202) return { counts, reason: 'Mirror size changed' }
    const control = findControl(frame, rules)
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
