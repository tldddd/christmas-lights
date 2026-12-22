// The same nickname works on the controller and both game pages.
// A random player number lets a refresh find the right seat in a game.
const playerProfile = (() => {
  const key = 'christmas-player'
  let player
  try {
    player = JSON.parse(localStorage.getItem(key))
  } catch {
    // A private browser may have turned off storage.
  }
  if (!player || typeof player.name !== 'string' || !player.name.trim() || !player.id) {
    player = { id: crypto.getRandomValues(new Uint32Array(4)).join('-'), name: '' }
  }

  const dialog = document.createElement('dialog')
  dialog.className = 'nickname'
  dialog.setAttribute('aria-labelledby', 'nickname-title')
  dialog.innerHTML = `
    <form>
      <img src="/static/decorations/memory.svg" alt="">
      <h2 id="nickname-title">Who’s playing?</h2>
      <p>Choose a name for the leaderboard. This browser will remember it.</p>
      <label for="nickname">Nickname</label>
      <input id="nickname" maxlength="16" autocomplete="nickname" placeholder="Your nickname" required>
      <button type="submit">Continue</button>
    </form>`
  document.body.append(dialog)
  const input = dialog.querySelector('input')
  const save = dialog.querySelector('button')

  function edit() {
    input.value = player.name
    save.disabled = !input.value.trim()
    if (dialog.showModal) dialog.showModal()
    else dialog.setAttribute('open', '')
    input.focus()
    input.select()
  }

  function showName() {
    for (const button of document.querySelectorAll('[data-nickname]')) {
      // textContent treats a name as letters, never as HTML.
      button.textContent = player.name
      button.setAttribute('aria-label', 'Change nickname, currently ' + player.name)
      button.onclick = edit
    }
  }

  // A new visitor must enter a name. Someone editing can press Escape.
  dialog.oncancel = event => {
    if (!player.name) event.preventDefault()
  }
  input.oninput = () => {
    save.disabled = !input.value.trim()
  }
  dialog.querySelector('form').onsubmit = event => {
    event.preventDefault()
    if (!input.value.trim()) return
    player.name = input.value.trim()
    try {
      localStorage.setItem(key, JSON.stringify(player))
    } catch {
      // Keep playing with this name until the page closes.
    }
    if (dialog.close) dialog.close()
    else dialog.removeAttribute('open')
    showName()
    window.dispatchEvent(new Event('nicknamechange'))
  }

  // The Back button can restore an old copy of the page. Pick up a
  // nickname changed on another page without changing seats mid-game.
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return
    try {
      const saved = JSON.parse(localStorage.getItem(key))
      if (saved?.id === player.id && saved.name) player.name = saved.name
    } catch {
      // No local storage available.
    }
    showName()
  })
  showName()
  if (!player.name) edit()
  return player
})()
