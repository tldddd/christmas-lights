// The phone plays the music. The Pi plays the CSV. Neither needs a
// separate Wi-Fi message for every beat.
const musicShow = (() => {
  let context, buffer, source
  let audioStart = 0

  function silence() {
    if (source) source.stop()
    source = null
  }

  return {
    data() {
      return { music: null, listening: false, loadingSong: false, songError: '' }
    },
    computed: {
      songTime() {
        if (!this.music) return '1:14'
        if (this.music.elapsed < 0) return 'Starting…'
        const s = Math.floor(this.music.elapsed)
        return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0')
      }
    },
    methods: {
      async listen() {
        if (this.loadingSong) return
        this.loadingSong = true
        this.songError = ''
        const joining = this.music?.id
        try {
          // Open the speaker on the tap itself, as required by mobile Safari.
          if (!context) context = new (window.AudioContext || window.webkitAudioContext)()
          await context.resume()
          if (!buffer) {
            const file = await axios.get('/static/music/jingle-bells.mp3', {
              responseType: 'arraybuffer', timeout: 20000
            })
            buffer = await context.decodeAudioData(file.data)
          }
          // Only start the relays once the entire MP3 is ready.
          if (!joining) await axios.post('/api/music/start')
          this.listening = true
          await this.refresh()
          if (joining && this.music?.id !== joining) this.muteSong()
        } catch {
          this.muteSong()
          this.songError = 'Could not play the song. Check your connection and try again.'
        } finally {
          this.loadingSong = false
        }
      },
      muteSong() {
        silence()
        this.listening = false
      },
      syncSong(show, roundTrip) {
        if (!show || (this.music && show.id !== this.music.id)) this.muteSong()
        this.music = show
        if (!this.listening) return
        // Half the round trip estimates how long the reply took to arrive.
        // Also allow for the phone's audio output delay, when available.
        const position = show.elapsed + roundTrip / 2000 + (context.outputLatency || 0)
        const now = context.currentTime
        if (position >= buffer.duration) return
        if (source) {
          // Don't let one slow reply cause a jump in the song.
          if (roundTrip > 180 || Math.abs(now - audioStart - position) < 0.10) return
          silence()
        }
        audioStart = now - position
        source = context.createBufferSource()
        source.buffer = buffer
        source.connect(context.destination)
        // Start in the future, or skip to the right note for a late listener.
        source.start(Math.max(now, audioStart), Math.max(0, position))
      },
      async endSong() {
        const id = this.music.id
        this.muteSong()
        await this.send('/api/music/stop', { id })
      }
    }
  }
})()
