// Both games call this on the player's own device, before waiting for Wi-Fi.
// Gold means "you tapped here". Only the Pi can decide if it was correct.
let lastTile
let clearHighlight

function showTap(tile) {
  // A quick Memory sequence should highlight only the most recent tap.
  clearTimeout(clearHighlight)
  if (lastTile) lastTile.classList.remove('tapped')
  lastTile = tile
  tile.classList.add('tapped')
  clearHighlight = setTimeout(() => tile.classList.remove('tapped'), 260)
}
