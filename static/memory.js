// Only the Pi knows the pattern. Every screen gets the same clock,
// but the Pi checks each player's taps separately.
const byId = id => document.getElementById(id)
let game = null
let me = null
let best = null
let connected = false
let joining = false
let deadline = 0
let busy = false
let nextCheck
const messages = []

function write(id, text) {
  // Avoid repeated announcements from the phone's screen reader.
  const element = byId(id)
  if (element.textContent !== String(text)) element.textContent = text
}

function remaining() {
  return Math.max(0, deadline - performance.now()) / 1000
}

function canPlay() {
  return connected && game?.phase === 'answer' && me?.state === 'playing' && remaining() > 0
}

function makeBoard(lights) {
  for (const light of lights) {
    const tile = document.createElement('button')
    tile.className = 'tile'
    const image = document.createElement('img')
    image.src = '/static/decorations/' + light.seq_code + '.svg'
    image.alt = ''
    image.draggable = false
    const label = document.createElement('span')
    label.className = 'label'
    label.textContent = light.name
    tile.append(image, label)
    byId('board').append(tile)

    tile.onkeydown = event => {
      if (event.repeat) event.preventDefault()
    }
    tile.onclick = () => {
      if (!canPlay()) return
      // Queued taps include the one currently travelling to the Pi.
      // Number them so even quick taps arrive in the right order.
      const index = game.count + messages.length
      if (index >= game.round) return
      showTap(tile)
      messages.push({ command: 'tap', game: game.id, round: game.round, index, light: light.id })
      check()
    }
  }
}

byId('start').onclick = () => {
  if (joining || !connected || !playerProfile.name) return
  joining = true
  byId('start').disabled = true
  byId('error').hidden = true
  messages.push({ command: 'join', name: playerProfile.name, game: game?.id || null })
  check()
}

const group = byId('group')
byId('players').onclick = () => {
  if (group.showModal) group.showModal()
  else group.setAttribute('open', '')
}
function closeGroup() {
  if (group.close) group.close()
  else group.removeAttribute('open')
}
byId('close').onclick = closeGroup
window.addEventListener('nicknamechange', () => {
  byId('error').hidden = true
  draw()
})

// Build the names as plain text so punctuation in nicknames stays harmless.
function list(id, rows) {
  const box = byId(id)
  // Most replies only change the timer. Leave the names in place.
  const contents = JSON.stringify(rows)
  if (box.dataset.last === contents) return
  box.dataset.last = contents
  const labels = { wrong: 'Wrong light', timeout: 'Timed out', done: 'Correct', playing: 'In' }
  box.replaceChildren()
  for (const row of rows) {
    const line = document.createElement('li')
    const name = document.createElement('span')
    name.textContent = row.name + (row.you ? ' (you)' : '')
    line.append(name)
    if (row.state) {
      const state = document.createElement('em')
      state.textContent = labels[row.state]
      line.append(state)
    }
    const score = document.createElement('strong')
    score.textContent = row.score
    line.append(score)
    box.append(line)
  }
}

function showLobby() {
  const waiting = game?.phase === 'joining'
  const ending = game?.phase === 'over'
  byId('roster').hidden = !game
  byId('start').disabled = !connected || !playerProfile.name || joining || ending || (waiting && !!me)
  const picture = '/static/decorations/' + (game && !waiting ? 'trophy' : 'memory') + '.svg'
  if (byId('cards').getAttribute('src') !== picture) byId('cards').src = picture
  document.querySelector('[data-nickname]').disabled = waiting && !!me
  if (!connected) {
    write('title', 'Reconnecting…')
    write('description', 'Waiting for the Pi.')
    return
  }
  if (waiting) {
    write('description', 'Watch the house. You get 2 seconds per light to repeat the order.')
    write('start', me ? 'You’re in!' : 'Join game')
    write('tip', me ? 'Friends can still join on their phones.' : 'Join before the countdown ends.')
  } else if (game) {
    write('title', 'Game over')
    const reason = me?.state === 'wrong' ? 'Wrong light.' : 'Time’s up!'
    write('description', me ? reason + ' You scored ' + me.score + (me.score === 1 ? ' point.' : ' points.')
                            : 'Everyone is out. See the final scores below.')
    write('start', ending ? 'Finishing…' : 'Play again')
    write('tip', best ? 'High score · ' + best.name + ' · ' + best.score : 'Each complete sequence earns one point.')
  } else {
    write('title', 'Remember the lights')
    write('description', 'Watch the house, then tap the pictures in the same order. Each round adds one light.')
    write('start', 'Start game')
    write('tip', 'Play solo or invite friends to join within 5 seconds.')
  }
}

function showBoard() {
  write('round', game.round)
  write('score', me ? me.score : '–')
  write('players', 'Players · ' + game.players.length)
  const out = me?.state === 'wrong' || me?.state === 'timeout'
  let title = 'Watch the house'
  let hint = 'Remember ' + (game.round === 1 ? 'the first light.' : 'all ' + game.round + ' lights in order.')
  if (!connected) {
    title = 'Reconnecting…'
    hint = 'Waiting for the Pi.'
  } else if (!me || out) {
    title = !me ? 'Spectating' : me.state === 'wrong' ? 'Wrong light!' : 'Time’s up!'
    const left = game.players.filter(p => p.state === 'playing' || p.state === 'done').length
    hint = left + (left === 1 ? ' player left' : ' players left') + ' · Watch the house.'
  } else if (game.phase === 'next') {
    title = 'Correct! +1'
    hint = 'Watch for one more light.'
  } else if (me.state === 'done') {
    title = 'Correct! +1'
    hint = 'Waiting for the other players.'
  } else if (game.phase === 'answer') {
    title = 'Your turn!'
    hint = 'Tap in order · ' + game.count + ' of ' + game.round + ' correct'
  }
  write('message', title)
  write('hint', hint)
  const enabled = canPlay()
  for (const button of byId('board').children) button.disabled = !enabled
}

function draw() {
  const playing = ['watch', 'answer', 'next'].includes(game?.phase)
  if (playing !== byId('lobby').hidden) {
    window.scrollTo(0, 0)
    if (group.hasAttribute('open')) closeGroup()
  }
  byId('lobby').hidden = playing
  byId('play').hidden = !playing
  if (playing) {
    byId('error').hidden = true
    showBoard()
  } else showLobby()
  tick()
}

// Animate the clock locally between replies. Only the Pi decides whether
// a tap is on time, so everyone's deadline stays the same.
function tick() {
  if (game?.phase === 'joining' && connected) {
    write('title', 'Starting in ' + Math.ceil(remaining()))
  }
  if (byId('play').hidden) return
  const timed = connected && game?.phase === 'answer'
  const left = timed ? remaining() : 0
  write('clock', timed ? left.toFixed(1) + 's' : '')
  byId('time-left').style.transform = 'scaleX(' + (timed ? left / game.seconds : 0) + ')'
  if (timed && !left) {
    for (const button of byId('board').children) button.disabled = true
  }
}

function update(status, elapsed) {
  if (!byId('board').childElementCount) makeBoard(status.lights)
  const previous = game
  game = status.game
  me = game?.players.find(player => player.you)
  deadline = performance.now() + (game?.remaining || 0) * 1000 - elapsed / 2
  if (previous && !game) {
    write('error', 'Game stopped by the lights controller.')
    byId('error').hidden = false
  } else if (game && previous?.id !== game.id) {
    byId('error').hidden = true
  }
  if (game) {
    list('names', game.players)
    list('live', game.players)
  }
  list('leaders', status.leaders)
  best = status.leaders[0]
  write('best', best?.score || 0)
  byId('empty').hidden = status.leaders.length > 0
  write('warning', status.warning)
  byId('warning').hidden = !status.warning
}

// Send one request at a time. A status reply can never overtake a tap.
async function check() {
  if (busy) return
  clearTimeout(nextCheck)
  busy = true
  const message = messages[0]
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 2500)
  const start = performance.now()
  try {
    let path = '/api/memory'
    const options = {
      signal: controller.signal, cache: 'no-store',
      headers: { 'X-Player': playerProfile.id }
    }
    if (message) {
      path += '/' + message.command
      options.method = 'POST'
      options.headers['Content-Type'] = 'application/json'
      options.body = JSON.stringify(message)
    }
    const response = await fetch(path, options)
    const status = await response.json()
    if (message) messages.shift()
    if (message?.command === 'join') joining = false
    if (response.ok) {
      connected = true
      update(status, performance.now() - start)
    } else {
      write('error', status.error)
      byId('error').hidden = false
    }
    // If a tap eliminated us, drop any more taps from that round.
    if (messages[0]?.command === 'tap' && !canPlay()) messages.length = 0
  } catch {
    connected = false
    joining = false
    messages.length = 0
  } finally {
    clearTimeout(timeout)
    busy = false
    draw()
    const live = connected && game && game.phase !== 'finished'
    if (messages.length) check()
    else if (!document.hidden) nextCheck = setTimeout(check, live ? 160 : 800)
  }
}

document.addEventListener('visibilitychange', () => {
  clearTimeout(nextCheck)
  if (!document.hidden) {
    connected = false
    draw()
    check()
  }
})
setInterval(tick, 100)
window.addEventListener('pageshow', check)
