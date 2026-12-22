# Christmas lights

Open `http://raspberrypi.local:5000/` on the same network as the Pi.
The old `/static/index.html` bookmark works too. The phone checks about
once a second for the last signal sent to each relay. A quick flash can
happen between checks. The Pi has no sensor to tell if a bulb lit up.

Choose a nickname on your first visit. The browser remembers it for this
address. Tap your name on the home page or in the Memory lobby to change it.

## Jingle Bells

On the home page, tap **Play show** under **Music & lights**. Keep the page
open and the phone volume up. Another phone can choose **Join audio** at
any point. **Mute this phone** leaves the other listeners and the lights
alone. **Stop show** ends it for everyone.

The Pi stops the old pattern and remembers the eight switch positions.
After the song or **Stop show**, it restores those positions as steady
lights. To run a pattern again, tap its name. Manual controls, games
and the daily schedule can take over immediately.

The tune is James Lord Pierpont’s public-domain *Jingle Bells* (1857).
This project includes a new royalty-free instrumental rendition made
from synthesized sounds, without third-party recordings or samples.
Both files live in `static/music` on the Pi.

- `jingle-bells.mp3` runs for 74 seconds at 120 beats per minute.
- `Jingle Bells.csv` uses the same eight columns and row durations as
  the regular patterns. Its 114 rows include chases, pairs and groups.

The phone loads the whole song before asking the Pi to start. The Pi
gives it a 1.5-second lead and times each row from the same starting
point. The phone estimates the Wi-Fi delay and checks its playback
position during the show. Phone speakers usually have less delay than
Bluetooth speakers. No speaker or audio package is needed on the Pi.

**Try a prediction.** A beat lasts half a second. How many beats will
a row with a time of 1.5 hold? If you edit the CSV, keep the total at
74 seconds so the lights and music finish together.

## Christmas Light Memory

Open **Light Memory** on each phone or tablet before you start. One player
taps **Start game**. Friends have five seconds to tap **Join game** using
different nicknames. You can play solo too. Late arrivals can watch.

1. Watch the house. The Pi flashes one decoration, and the screens keep
   the answer hidden.
2. When **Your turn!** appears, everyone taps the pictures independently
   in the order the lights flashed. You have two seconds per light in
   total. A four-light pattern gives everyone eight seconds to finish.
3. Each complete pattern earns one point. When everyone has answered
   or time runs out, the Pi repeats the pattern and adds one light.
4. A wrong tap or a timeout knocks you out. You can still watch and
   check **Players**. The last player keeps going until they miss too.
5. When everyone is out, all eight lights flash three times and stay off.
   Check the scores or tap **Play again** for a new countdown.

Refreshing the page keeps your place and the original deadline. **Lights**
takes you back to the controller. A manual command, another game or the
scheduled switch-off stops the game.

The Pi keeps the ten highest personal bests in
`~/.christmas-lights-memory.json` for the account running the service.
Nicknames ignore capitalisation, so Holly and holly share a record.

**Try a prediction.** If the pattern has five lights and you spend six
seconds remembering the first one, how much time is left for the other
four? Look for `SECONDS_PER_LIGHT` in `memory.py`.

## Whack-a-Light

Tap the mallet on the home page, or bookmark
`http://raspberrypi.local:5000/static/whack.html` on your phone.
Opening the board leaves the show alone. Choose **Easy** (3 seconds per
light), **Medium** (2 seconds, the default), **Hard** (1 second) or
**Ultra Hard** (0.5 seconds).
**Start game** stops the show and gives you a three-second countdown.
Everyone shares the same time limit for all 16 turns. You can change
the difficulty before tapping **Play again**.

1. Look at the house to see which decoration lights up. The phone
   keeps all eight pictures the same and hides the switch states during play.
2. Tap the matching picture before time runs out for one point. Only
   the first tap counts. A wrong tap or a timeout costs that turn.
3. After 16 turns, see your score, accuracy and longest run of hits.
   All eight lights stay off until the next command or scheduled change.

Everyone on the same Pi shares one round and score. A second phone can
join in. Reloading the page or going back to **Lights** lets the round
continue. **End game** stops it early. The regular controls and scheduled
switch-off can interrupt the game too.

**Try a prediction.** In `whack.py`, find the two shuffled packs. How
many times can the snowman light up in one game? Why do we check the
last card of the first pack before adding the second pack?

## Last Light Standing

Pick a decoration to cheer for, then tap the trophy. All eight lights flash
twice. Every two seconds a random light drops out and its picture fades.
Tap the trophy on another phone or tablet to watch the same round. Tap
**Lights** to leave the scoreboard while the game carries on.

The winner flashes four times, stays on for five seconds, then all eight
lights come back on. The winner stays on the board until you play again
or change the lights. **Restart** starts a fresh round. **All Off**, a
manual change, another game or the scheduled switch-off cancels the round
and its final reset.

**Try a prediction.** How many lights must drop out to leave one winner?
Look at the `while` loop in `last_light_standing` in `games.py`. Why can't
the same decoration drop out twice?

## Daily schedule

The Pi uses its own local clock. Run `date` on the Pi to check the time.

- **15:30** starts One By One. All eight lights join in.
- **22:30** stops any pattern or game and turns all eight lights off.

The web page works all day. Manual changes last until the next scheduled
switch or a service restart. For example, tapping All Off at 19:00 ends
the show early. Restarting at 19:00 starts it again. Restarting at 23:00
leaves all eight lights off.

The clock runs inside the existing service, even with no phones connected.
No extra cron job or systemd timer is needed. To change the hours, edit
`LIGHTS_ON` and `LIGHTS_OFF` in `app.py` and restart the service.
Keep both times on the same day, with the start before the end.

## Relay map

| Relay | Physical pin | Decoration | CSV column |
| --- | --- | --- | --- |
| 1 | 7 | Christmas Tree | `tree` |
| 2 | 11 | Present | `present` |
| 3 | 12 | Ho Ho Ho Train | `train` |
| 4 | 13 | Dangly Lights | `dangly` |
| 5 | 15 | Ladder | `ladder` |
| 6 | 16 | Candy Cane | `candy` |
| 7 | 18 | Snowman | `snowman` |
| 8 | 22 | Holly | `holly` |

One By One starts with all the lights off. Each second another light
joins in, from Christmas Tree through Holly. Then the lights switch off
in the same order. One At A Time lights just one decoration at a time.
All eight decorations are also in the In or Out game.

To make your own pattern, copy a CSV in `sequences/`. Use the column
names above, even for older patterns you want to keep. Each row gives
the time in seconds and a TRUE or FALSE for each decoration. A missing
column leaves that decoration off.

## Follow the All Off button

Try a prediction first. If One By One is playing and
you tap **All Off**, how many lights get an off signal?

1. In `static/index.html`, find **All Off**. A tap sends a POST message to
   `/api/all-off`.
2. Find that address in `server.py`. The function below it calls
   `app.all_off()`. The parentheses tell Python to run the function.
3. Open `app.py` and find `def all_off`. First it stops the pattern.
   Then `for light in self.lights` visits all eight lights, one at a time.
4. In `lights.py`, follow `off` to `set_light`. The Pi sends LOW to the
   pin and remembers `False` for the phone.

**Try a second prediction.** What could happen if we let the pattern
keep playing while we turned off the lights? Look at the loop in
`run_sequence` and follow it to the next row.

## Try it without switching any real lights

With Flask installed, run `python3 -m unittest -v test_server test_memory test_music` in this
folder. The tests use a pretend Pi. Look for `test_all_off` in
`test_server.py` to see how Python checks the signals on all eight pins.

## Start automatically on Raspberry Pi OS

Use the account that normally runs the lights. These commands assume the
checkout is in `~/christmas-lights` and the system Python has Flask and GPIO
access. Check for previous startup jobs and running copies first.

```sh
crontab -l
sudo crontab -l
sudo grep -nE 'christmas-lights|server.py' /etc/crontab /etc/cron.d/* /etc/rc.local
pgrep -af 'server.py|christmas-lights'
```

Comment out any matching boot entry with `crontab -e` or `sudo crontab -e`
as appropriate. Stop the old controller before starting another copy.
The service sets all eight pins LOW before checking the time.

```sh
cd ~/christmas-lights
/usr/bin/python3 -c 'import flask, RPi.GPIO'
mkdir -p ~/.config/systemd/user
cp christmas-lights.service ~/.config/systemd/user/
sudo loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now christmas-lights
systemctl --user status christmas-lights
```

If the import check fails, use the working Python interpreter's absolute
path in the service before copying it. Lingering starts the user service
at boot without a desktop login. After the next reboot check
`journalctl --user -u christmas-lights -b -n 30`.
Open `http://raspberrypi.local:5000/` using the Pi's actual
hostname or IP. Playback works offline. Loading the page needs internet.

To choose another evening pattern, put the exact CSV name without its
extension in `~/christmas-lights/startup.txt`. The Pi reads it when the
show starts. An empty file gives steady lights during the scheduled hours.
Manual relay control interrupts playback.

## Update from a phone

Enable SSH in Raspberry Pi settings or via `sudo raspi-config`. Connect
over home Wi-Fi using an SSH app such as Termius. If the Pi tracks your
remote branch, edit and commit in the GitHub web editor and save this
command as an SSH snippet.

```sh
cd ~/christmas-lights && git pull --ff-only && systemctl --user restart christmas-lights && systemctl --user is-active christmas-lights
```

Check `git status` first for edits made over VNC. Save those before pulling.
For changes to the service itself, repeat the copy and daemon-reload steps
before restarting. For direct edits use `nano` over SSH and restart without
pulling.
