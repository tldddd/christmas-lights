// The Pi decides which light is on, how much time is left and who scored.
// This page draws the latest answer. It never invents a point on its own.
const board = document.querySelector('#board')
const message = document.querySelector('#message')
const hint = document.querySelector('#hint')
const action = document.querySelector('#action')
const timer = document.querySelector('#time-left')
const progress = document.querySelector('#progress')
const tiles = new Map()
let game = null
let connected = false
let sending = ''
let lastAction = -Infinity
let deadline = 0
let requestNumber = 0
let nextCheck
let animation
let pressedTurn = ''
let stopped = false

function makeBoard(lights) {
  for (const light of lights) {
    const button = document.querySelector('#tile').content.firstElementChild.cloneNode(true)
    const picture = button.querySelector('img')
    picture.src = '/static/decorations/' + light.seq_code + '.svg'
    // The name is always readable, even if one picture can't load.
    picture.onerror = () => { picture.style.visibility = 'hidden' }
    button.querySelector('.label').textContent = light.name

    // A finger can land just before one light goes out and lift after
    // the next comes on. Only accept a touch that belongs to one turn.
    button.onpointerdown = () => { pressedTurn = turnKey() }
    // A held Enter key should not play the next turn for you.
    button.onkeydown = event => {
      if (event.repeat && event.key === 'Enter') event.preventDefault()
    }
    button.onclick = event => {
      if (event.detail && pressedTurn !== turnKey()) return
      if (!canTap()) return
      request('tap', { game: game.id, turn: game.turn, light: light.id })
    }
    board.append(button)
    tiles.set(light.id, { button, name: light.name, mark: button.querySelector('.mark') })
  }
}

function active() {
  return game && game.phase !== 'finished'
}

function canTap() {
  return connected && !sending && game?.phase === 'lit' && performance.now() < deadline
}

function turnKey() {
  return canTap() ? game.id + '/' + game.turn : ''
}

action.onclick = () => {
  // Don't turn a double tap on Start into a start followed by a stop.
  if (sending || performance.now() - lastAction < 500) return
  lastAction = performance.now()
  if (active()) {
    request('stop', { game: game.id })
  } else if (connected) {
    request('start')
  }
}

function showText(title, detail) {
  // Leave live regions alone when nothing changed. A screen reader
  // shouldn't have to announce the same target five times a second.
  if (message.textContent !== title) message.textContent = title
  if (hint.textContent !== detail) hint.textContent = detail
}

function instructions() {
  if (!connected) {
    showText('Reconnecting…', 'Waiting for the Pi before accepting taps.')
    return
  }
  if (!game) {
    showText(stopped ? 'Game stopped' : 'Tap the glowing picture!',
             'One tap per light · 2 seconds to score')
    return
  }
  const name = tiles.get(game.target)?.name
  switch (game.phase) {
    case 'ready':
      showText('Get ready… ' + Math.max(1, Math.ceil((deadline - performance.now()) / 1000)),
               'Tap the picture that lights up.')
      break
    case 'lit':
      if (sending) showText(name, 'Checking your tap…')
      else if (performance.now() >= deadline) showText('Time’s up!', 'Waiting for the Pi…')
      else showText(name, 'Tap the golden tile!')
      break
    case 'hit':
      showText('Got it! +1', name)
      break
    case 'wrong':
      showText('Not quite!', 'It was ' + name + '.')
      break
    case 'miss':
      showText('Time’s up!', 'It was ' + name + '.')
      break
    case 'finished':
      showText(game.score === game.total ? 'Perfect score!' : 'Round complete!',
               'You got ' + game.score + ' out of ' + game.total + ' lights.')
      break
  }
}

function showResult() {
  // Count the longest run of hits without a miss.
  let streak = 0
  let best = 0
  for (const result of game.results) {
    if (result === 'hit') streak++
    else streak = 0
    best = Math.max(streak, best)
  }
  document.querySelector('.final').textContent = game.score === 1 ? '1 point' : game.score + ' points'
  document.querySelector('#streak').textContent = best
  document.querySelector('#missed').textContent = game.total - game.score
  document.querySelector('#accuracy').textContent = Math.round(100 * game.score / game.total) + '%'
}

function draw() {
  let phase = connected ? game?.phase : null
  if (phase === 'lit' && !sending && performance.now() >= deadline) phase = 'waiting'
  const finished = game?.phase === 'finished'
  board.hidden = finished
  document.querySelector('#summary').hidden = !finished
  if (finished) showResult()
  document.body.dataset.phase = phase || 'idle'
  document.querySelector('#score').textContent = game?.score || 0
  document.querySelector('#turn').textContent = (game?.turn || 0) + ' / ' + (game?.total || 16)
  // One short dash per turn. Green means a point, red means a miss.
  const total = game?.total || 16
  if (progress.childElementCount !== total) {
    progress.replaceChildren()
    for (let i = 0; i < total; i++) progress.append(document.createElement('i'))
  }
  for (let i = 0; i < total; i++) {
    const current = phase === 'lit' && game.turn === i + 1
    progress.children[i].className = game?.results[i] || (current ? 'current' : '')
  }

  for (const [id, tile] of tiles) {
    let state = ''
    if (id === game?.target && connected && phase !== 'waiting') {
      state = phase === 'wrong' ? 'answer' : phase
    }
    if (phase === 'wrong' && id === game.picked) state = 'wrong'
    const marks = { lit: '★', answer: '★', hit: '+1', miss: '⌛', wrong: '×' }
    tile.button.className = 'tile ' + state
    tile.button.setAttribute('aria-disabled', !canTap())
    tile.mark.textContent = marks[state] || ''
  }

  action.classList.toggle('stop', Boolean(active()))
  action.disabled = sending || (!connected && !active())
  if (sending === 'start') action.textContent = 'Starting…'
  else if (sending === 'stop') action.textContent = 'Stopping…'
  else if (active()) action.textContent = 'End game'
  else action.textContent = phase === 'finished' ? 'Play again' : 'Start game'
  instructions()

  cancelAnimationFrame(animation)
  if (phase === 'lit') drawTime()
  else timer.style.transform = 'scaleX(0)'
}

function drawTime() {
  // Only the small time bar moves. The buttons stay in the same places.
  const left = deadline - performance.now()
  if (left <= 0) {
    timer.style.transform = 'scaleX(0)'
    // On slow Wi-Fi a target can expire before the next reply arrives.
    if (!sending) draw()
    return
  }
  timer.style.transform = 'scaleX(' + left / (1000 * game.seconds) + ')'
  animation = requestAnimationFrame(drawTime)
}

async function request(command, data) {
  // A tap can overtake a status check on Wi-Fi. Number the requests so
  // an older reply can never put the previous target back on screen.
  clearTimeout(nextCheck)
  const number = ++requestNumber
  const abort = new AbortController()
  const timeout = setTimeout(() => abort.abort(), 2200)
  const start = performance.now()
  let address = '/api/status'
  const options = { signal: abort.signal, cache: 'no-store' }
  if (command) {
    sending = command
    draw()
    address = '/api/whack/' + command
    options.method = 'POST'
    options.headers = { 'Content-Type': 'application/json' }
    options.body = JSON.stringify(data || {})
  }

  try {
    const response = await fetch(address, options)
    if (!response.ok) throw new Error('No game status')
    const status = await response.json()
    if (number !== requestNumber) return
    if (!tiles.size) makeBoard(status.lights)
    stopped = !status.whack && (stopped || Boolean(active()))
    game = status.whack
    connected = true
    // Allow for the return trip from the Pi. Scoring uses its own clock.
    const now = performance.now()
    deadline = game ? now + game.remaining * 1000 - (now - start) / 2 : 0
  } catch {
    if (number === requestNumber) connected = false
  } finally {
    clearTimeout(timeout)
    if (number === requestNumber) {
      sending = ''
      draw()
      // Don't repeat a failed tap. Read the Pi's answer instead.
      const delay = connected && active() ? 180 : 1000
      if (!document.hidden) nextCheck = setTimeout(() => request(), delay)
    }
  }
}

// When a phone wakes up, check the Pi before letting anyone score.
document.addEventListener('visibilitychange', () => {
  clearTimeout(nextCheck)
  connected = false
  draw()
  if (!document.hidden && !sending) request()
})
window.addEventListener('pageshow', () => request())
