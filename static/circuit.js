// BOARD is the number printed on our diagram. BCM is the GPIO number
// used on most Pi pinout charts. The server tells us which pins it uses.
const gpio = {
  3: 2, 5: 3, 7: 4, 8: 14, 10: 15, 11: 17, 12: 18, 13: 27,
  15: 22, 16: 23, 18: 24, 19: 10, 21: 9, 22: 25, 23: 11, 24: 8,
  26: 7, 27: 0, 28: 1, 29: 5, 31: 6, 32: 12, 33: 13, 35: 19,
  36: 16, 37: 26, 38: 20, 40: 21
}
const get = id => document.getElementById(id)
const routes = []
let selected = null
let timer
let pending

// Draw each pin just once. Updating the colours later keeps the diagram
// still while a sequence is playing or a finger is tracing a wire.
for (let number = 1; number <= 40; number++) {
  const pin = document.createElement('span')
  pin.textContent = number
  get('pins').append(pin)
}

function build(lights) {
  for (const light of lights) {
    const row = get('channel').content.firstElementChild.cloneNode(true)
    const pin = get('pins').children[light.pin - 1]
    pin.className = 'used'
    const wire = document.createElementNS('http://www.w3.org/2000/svg', 'path')
    get('wires').append(wire)
    const label = row.querySelector('.signal')
    label.querySelector('b').textContent = 'Pin ' + light.pin
    label.querySelector('small').textContent = 'GPIO ' + gpio[light.pin]
    row.querySelector('.module b').textContent = 'R' + light.id
    row.querySelector('.decoration-box b').textContent = light.name
    row.querySelector('img').src = '/static/decorations/' + light.seq_code + '.svg'
    get('channels').append(row)
    const route = { light, row, pin, wire, label, status: row.querySelector('.decoration-box small') }
    routes.push(route)
    pin.onclick = row.onclick = () => trace(selected === route ? null : route)
  }
  get('diagram').hidden = false
  new ResizeObserver(drawWires).observe(get('diagram'))
  drawWires()
}

// Start each line at the centre of its actual pin. Odd pins reach the
// edge through the gap between two rows so they don't touch an even pin.
function drawWires() {
  const box = get('diagram').getBoundingClientRect()
  const edge = get('pins').getBoundingClientRect().right - box.left
  for (const { pin, wire, label, light } of routes) {
    const start = pin.getBoundingClientRect()
    const end = label.getBoundingClientRect()
    const x = start.left + start.width / 2 - box.left
    const y = start.top + start.height / 2 - box.top
    const out = light.pin % 2 ? y - get('pins').clientHeight / 40 : y
    const right = end.left - box.left
    const target = end.top + end.height / 2 - box.top
    const mid = (edge + right) / 2
    wire.setAttribute('d', 'M' + x + ' ' + y + ' V' + out + ' H' + edge +
      ' C' + mid + ' ' + out + ' ' + mid + ' ' + target + ' ' + right + ' ' + target)
  }
}

function trace(route) {
  selected = route
  for (const item of routes) {
    item.row.setAttribute('aria-pressed', item === route)
    item.pin.classList.toggle('chosen', item === route)
    item.wire.classList.toggle('chosen', item === route)
  }
  get('diagram').classList.toggle('tracing', !!route)
  if (route) {
    // Paint the chosen wire last so it stays visible over its neighbours.
    get('wires').append(route.wire)
    const light = route.light
    get('trace').textContent = 'Pin ' + light.pin + ' (GPIO ' + gpio[light.pin] +
      ') → Relay ' + light.id + ' → ' + light.name
  } else {
    get('trace').textContent = 'Tap a pin or light to trace its wire. This page won’t switch the lights.'
  }
}

function show(status) {
  const lights = status?.lights
  if (lights && !routes.length) build(lights)
  // The games deliberately hide the answers. A hidden value is neither
  // HIGH nor LOW. We use the same neutral colour if the connection drops.
  const hidden = lights?.some(light => light.state === null)
  const message = !status ? 'Reconnecting…' : hidden ? 'Game in progress' : 'Live'
  // Announce a change just once to people using a screen reader.
  if (get('connection').textContent !== message) get('connection').textContent = message
  get('connection').className = status && !hidden ? 'online' : ''
  get('mode').textContent = status?.playing || 'Raspberry Pi'
  get('count').textContent = !status ? 'No signal' : hidden ? 'Signals hidden' :
    lights.filter(light => light.state).length + ' of ' + lights.length + ' on'
  get('notice').textContent = !status ? 'Waiting for the Pi. The last readings may be out of date.' :
    hidden ? 'Signals are hidden so players have to watch the house.' :
    'Showing the last commands sent by the Pi. The Pi can’t confirm if a light is glowing.'
  for (const { light, row, wire, pin, status: text } of routes) {
    const value = lights?.find(item => item.id === light.id)?.state
    const state = value === true ? 'high' : value === false ? 'low' : 'unknown'
    if (row.dataset.state === state) continue
    row.dataset.state = wire.dataset.state = pin.dataset.state = state
    text.textContent = state === 'high' ? 'On · HIGH' : state === 'low' ? 'Off · LOW' : 'Unknown'
    row.setAttribute('aria-label', light.name + ', relay ' + light.id + ', pin ' +
      light.pin + ', GPIO ' + gpio[light.pin] + ', ' + text.textContent)
  }
}

// Only ask for status. No control commands are sent from this page.
async function refresh() {
  const request = new AbortController()
  pending = request
  const timeout = setTimeout(() => request.abort(), 2500)
  let delay = 1000
  try {
    const reply = await fetch('/api/status', { cache: 'no-store', signal: request.signal })
    if (!reply.ok) throw new Error('No status')
    const status = await reply.json()
    if (pending !== request) return
    show(status)
    delay = status.playing ? 150 : 500
  } catch {
    if (pending === request) show(null)
  } finally {
    clearTimeout(timeout)
    if (pending === request && !document.hidden) timer = setTimeout(refresh, delay)
  }
}

document.addEventListener('visibilitychange', () => {
  clearTimeout(timer)
  pending?.abort()
  if (!document.hidden) refresh()
})
refresh()
