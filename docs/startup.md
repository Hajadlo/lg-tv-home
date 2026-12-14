# Start TV Home when you turn on the TV

On compatible LG TVs, webOS can open TV Home as the most recent input.
That lets the TV start the app before a computer can connect to it. It also
works without root. The remote's **Home** button is a separate feature.

We verified the server edition on an LG OLED C5 with firmware 43.22.04.
After a shutdown from YouTube and a network wake, the TV requested the
page before the remote connection was ready. The watcher sent no launch
command. This checks the startup path, not how long the panel takes to light up.
Other models and firmware may reject the input. Lite includes the same
input flag, but its power-on path hasn't been verified on hardware.

## 1. Install an input-capable build

- **Lite** needs [0.2.0 or later](https://github.com/Hajadlo/lg-tv-home/releases/latest).
  Follow [the Lite install steps](../lite/README.md). You only need the
  computer for setup.
- **Server edition** needs the updated TV app (0.2.1 or later). Update
  this checkout, then run `tv/install --no-launch` from its root. Keep
  your existing app ID and server URL. Updating the hosted page alone
  leaves the old TV package in place.

## 2. Register and check the input

Download or clone this repository on a computer with Python 3.11+ and
LG's webOS CLI. Run the commands from the repository root in a terminal.
If you installed Lite with Dev Manager, you still need the CLI for this
optional step. With **Key Server** enabled in Developer Mode, register the
TV once, replacing `<tv-ip>` with its address. Skip the first three commands
if the CLI is already paired.

```sh
npm install -g @webos-tools/cli
ares-setup-device -a tv -i "host=<tv-ip>" -i "port=9922" -i "username=prisoner"
ares-novacom --device tv --getkey
ares-device --device tv --system-info
```

Record your current input and **Power On Screen** setting first. Registration
can change the last input. Use **one** of the following pairs of commands.

**Lite** uses the device named `tv`. Substitute your own device name if needed.

```sh
python3 tv/native-input add --lite --device tv
python3 tv/native-input status --lite --device tv
```

**Server edition** reads `[tv] ares_device` and `app_id` from your config.

```sh
python3 tv/native-input add
python3 tv/native-input status
```

Wait for **Ready** before changing Power On Screen. The helper uses the
TV's input manager and checks the connected input and last source. Some
firmware accepts registration without creating an input.

- **Missing or disconnected** means the installed package may lack
  `supportGIP`, or this firmware may not allow the input. Keep the existing
  startup setting if reinstalling the new package doesn't help.
- **Registered but another input is last** means you should select the app
  in the TV's Inputs menu and run `status` again.
- If the command fails to connect, check Developer Mode and the device name.
  If **Recent Input** is unavailable, skip this feature.

## 3. Tell the TV what to open

On the C5 open **All Settings → General → System → Additional Settings →
Home Settings → Power On Screen** and choose **Recent Input**. Menu names
vary by model. [LG’s menu guide](https://www.lg.com/us/support/help-library/lg-tv-choosing-your-power-on-screen-CT10000018-20154564868839)
covers earlier versions. YouTube and Jellyfin left TV Home selected on the test TV.
HDMI or Live TV can change the last input. Select TV Home again to restore it.

**Lite** is ready. The remote's Home button still opens LG's launcher.

**Server edition** users can now set the following in the existing `[tv]`
section of `~/.config/tv-home/config.toml`.

```toml
native_startup = true
takeover = true
```

Keep `takeover` false if you prefer the original Home button. Restart both
user services after changing the config.

```sh
systemctl --user restart tv-home.service tv-home-autolaunch.service
journalctl --user -u tv-home -u tv-home-autolaunch -f
```

The watcher connects once when the service starts. After shutdown it waits
for the TV's `/api/home` request instead of polling in standby. Both services
must run as the same user. The server must see the TV's configured IP as the
client address. A reverse proxy can hide it. If SSAP starts late, the watcher
retries after 1, 2, 4 and 8 seconds, then waits for another page request.
If the TV starts on HDMI and never requests Home, open TV Home once to
reconnect the remote.

## 4. Verify or undo

Turn off the TV from a streaming app and turn it on again. Check that TV Home
opens. With the server edition, look for a page request and `connected` with
no `power-on-launch`. With takeover on, press Home from another app to test
the button. Pressing Home from TV Home itself leaves LG's launcher available
for two minutes.

To undo, restore your previous **Power On Screen** setting and input. For
the server edition set `native_startup = false` and restart the two services.
Remove the registration **before** uninstalling the app. Use the command
for your edition. This leaves the app and its settings installed.

```sh
python3 tv/native-input remove --lite --device tv  # Lite
python3 tv/native-input remove                     # server edition
```
