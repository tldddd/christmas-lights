# christmas-lights

## Parts of the software

1. Web interface
2. Web API
3. Driver
4. Hardware API

Hardware API functions:

- Turn on a

Need codes for each thing

- Candy canes CC
- Christmas trees CT
- Waving santa WS
- Snowman SM
- Icicles IC
- Sleigh SL
- Motorbike santa MS
- Ho Ho lights HH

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
The service drives all eight pins HIGH at startup. One By One changes only
channels 1, 2, 3, 4, 5 and 7. Channels 6 and 8 stay HIGH.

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
Open `http://raspberrypi.local:5000/static/index.html` using the Pi's actual
hostname or IP. Playback works offline. Loading the page needs internet.

The service starts One By One on every restart. To override it, put the
exact CSV name without its extension in `~/christmas-lights/startup.txt`
and restart the service. An empty file disables automatic playback.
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
