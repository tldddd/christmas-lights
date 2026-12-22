// The Pi decides which light is on, how much time is left and who scored.
// This page draws the latest answer. It never invents a point on its own.
const board = document.querySelector('#board')
const difficulty = document.querySelector('#difficulty')
const levels = { 3: 'Easy', 2: 'Medium', 1: 'Hard', 0.5: 'Ultra Hard' }
const message = document.querySelector('#message')
const hint = document.querySelector('#hint')
const action = document.querySelector('#action')
const timer = document.querySelector('#time-left')
const progress = document.querySelector('#progress')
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
      showTap(button)
      request('tap', { game: game.id, turn: game.turn, light: light.id })
    }
    board.append(button)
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

function selectedSeconds() {
  return Number(difficulty.querySelector('input:checked').value)
}

difficulty.onchange = instructions

action.onclick = () => {
  // Don't turn a double tap on Start into a start followed by a stop.
  if (sending || performance.now() - lastAction < 500) return
  lastAction = performance.now()
  if (active()) {
    request('stop', { game: game.id })
  } else if (connected) {
    request('start', { seconds: selectedSeconds() })
  }
}

function showText(title, detail) {
  // Leave live regions alone when nothing changed. A screen reader
  // shouldn't have to announce the same prompt five times a second.
  if (message.textContent !== title) message.textContent = title
  if (hint.textContent !== detail) hint.textContent = detail
}

function instructions() {
  if (!connected) {
    showText('Reconnecting…', 'Waiting for the Pi before accepting taps.')
    return
  }
  if (!game) {
    const seconds = selectedSeconds()
    const time = seconds === 1 ? '1 second' : seconds + ' seconds'
    showText(stopped ? 'Game stopped' : 'Watch the house!',
             'Tap the matching picture within ' + time + '.')
    return
  }
  const next = game.turn === game.total ? 'Last turn complete!' : 'Watch for the next light.'
  switch (game.phase) {
    case 'ready':
      showText('Get ready… ' + Math.max(1, Math.ceil((deadline - performance.now()) / 1000)),
               'Watch the lights on the house.')
      break
    case 'lit':
      if (sending) showText('One moment…', sending === 'tap' ? 'Checking your tap…' : 'Ending the game…')
      else if (performance.now() >= deadline) showText('Time’s up!', 'Waiting for the Pi…')
      else showText('Which light is on?', 'Look at the house, then tap its picture.')
      break
    case 'hit':
      showText('Yes! +1', next)
      break
    case 'wrong':
      showText('Not quite!', next)
      break
    case 'miss':
      showText('Time’s up!', next)
      break
    case 'finished':
      showText(game.score === game.total ? 'Perfect score!' : 'Round complete!',
               levels[game.seconds] + ' · ' + game.score + ' out of ' + game.total + ' lights.')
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
  // Pick a level before starting or replaying. During the round
  // everyone sees the time set by the phone that started the game.
  difficulty.hidden = Boolean(active())
  difficulty.disabled = !connected || Boolean(sending) || Boolean(active())
  document.querySelector('.readout').hidden = !active()
  if (active()) {
    document.querySelector('#level').textContent = levels[game.seconds] + ' · ' + game.seconds + 's'
  }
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

  // Every picture looks the same throughout the turn. Show feedback
  // above the board so nobody can spot the answer on another phone.
  const enabled = canTap()
  for (const button of board.children) {
    button.setAttribute('aria-disabled', !enabled)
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
  // an older reply can never put the previous turn back on screen.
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
    if (!board.childElementCount) makeBoard(status.lights)
    stopped = !status.whack && (stopped || Boolean(active()))
    // Copy the shared choice only once per game. Later status checks
    // must leave the player's choice for the next round alone.
    if (status.whack && status.whack.id !== game?.id) {
      for (const choice of difficulty.elements) {
        choice.checked = Number(choice.value) === status.whack.seconds
      }
    }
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
      let delay = connected && active() ? 180 : 1000
      // Half a second goes quickly! Check again as the countdown or
      // feedback ends so players get as much of the next turn as possible.
      if (connected && active() && game.seconds === 0.5 && game.phase !== 'lit') {
        const untilNextTurn = deadline - performance.now()
        delay = Math.min(delay, Math.max(40, untilNextTurn))
      }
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
