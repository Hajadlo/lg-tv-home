# TV Home: the webOS side

A thin packaged app on the TV that shows the page served by the TV Home
server, plus the scripts that keep it in front and keep Developer Mode alive.
Setup steps are in `../SETUP.md`; this file explains how it works.

| Path | What |
|---|---|
| `app/` | The webOS app: `appinfo.json`, icons, `index.html` + `shell.js` + `shell.css` (probe, offline fallback), `bridge.js` (`window.tvHome`) |
| `render.py` | Fills `bridge.js` and `appinfo.json` from config.toml (used by `install`) |
| `install` | Render, package with ares, install, launch |
| `native-input` | Register, verify or remove the app as a TV input |
| `autolaunch.py` | SSAP watcher: open TV Home on power-on; with `[tv] takeover`, on the Home button too |
| `ssap_pair.py` | One-time SSAP pairing (accept the prompt on the TV) |
| `close-app` | Closes an app over ares (Moonlight before a stream) |
| `devmode-renew` | Renews the Dev Mode session (daily timer) |
| `tvctl` | Send remote keys, take screenshots, launch apps and inspect the foreground app |
| `twitch-adfree-patch`, `twitch-tvhome.js` | Version-guarded Twitch AdFree 1.6.6 channel launch, chat and quality fix |
| `moonlight-controller-filter` | Version-guarded C5 remote exclusion for Moonlight 1.6.36 |
| `youtube-recovery-install`, `youtube-startup-recovery.js` | Version-guarded YouTube AdFree 0.5.3 startup recovery |

## How the app works

On launch the shell (`index.html`, from the app package) probes `[server] url`
for 2.5 s. If it answers, the shell navigates to it (`location.replace`), so
the page you see is served by the server and design changes need no
reinstall. If not, it shows a small packaged fallback (clock, app tiles,
settings) and retries every 10 s.

A page loaded this way keeps the app's webOS privileges: `PalmServiceBridge`
works in it and Luna calls run with the app's identity (checked on webOS 25).
That is how the page launches apps and opens settings. `window.tvHome` (from
`bridge.js`) reaches the page two ways:

1. `ui/index.html` loads `/tv/bridge.js` from the server at once. On the TV it
   defines `window.tvHome`; in a desktop browser it defines nothing and the UI
   loads its mock (`ui/js/bridge-mock.js`).
2. `install` also packs the same file as `webOSUserScripts/userScript.js`,
   which webOS injects into the app's top page after its `load` event, on
   versions that support user scripts. It sees the bridge already there and
   stops.

`appinfo.json` sets `handlesRelaunch` (launching TV Home while it runs fires
`webOSRelaunch`; `bridge.js` then calls `PalmSystem.activate()`, without
which it stays behind the current app) and `disableBackHistoryAPI` (Back
arrives as keydown 461).

## What the bridge does (checked on a 2025 LG OLED, webOS 25)

| Call | How |
|---|---|
| `tvHome.launch('jellyfin')` | `applicationManager/launch {id}`; the Jellyfin app reads no launch params, so items are played through Jellyfin's remote control by the server |
| `tvHome.launch('youtube', {videoId})` | `{id, params: {target: "v=<id>"}}`; YouTube AdFree (youtube-webos) opens that video, also when already running |
| `tvHome.launch('moonlight')` | `{id, params: {host_uuid, host_app_id}}`; moonlight-tv reads these only on a cold start, so the server closes a running Moonlight first (`close-app`) |
| `tvHome.openSettings(target)` | `com.palm.app.settings` with `target` `picture`, `sound`, `system` (Network lives under System), or `com.webos.app.quickinputpicker` for Inputs |
| `tvHome.lgHome()` | `com.webos.app.home` with `launchType: "homeKey"` |

Both `luna://com.webos.applicationManager/launch` and
`luna://com.webos.service.applicationmanager/launch` are tried. A dev app may
not list apps, read the foreground app or close other apps (`Denied method
call`); that is why `autolaunch.py` and `close-app` run on the server, over
SSAP and ares.

YouTube AdFree shows "Who's watching?" on every deep link unless its own
option "Bypass initial account selection on startup" is on (green button in
YouTube AdFree, then the option). Turn it on once if you want one-press video
starts.

## Auto-launch and the Home button (`autolaunch.py`)

See [direct startup](../docs/startup.md) for the Recent Input method.
With `[tv] native_startup = true`, webOS handles startup. The watcher
waits for the TV to request the page and handles the remote.

By default, the watcher tracks the TV's power state and foreground app over SSAP (aiowebostv, key
in `~/.config/tv-home/ssap-client-key`). A power-on is a change from an off
state (`Active Standby`, `Suspend`, `Power Off`) to `Active`; screen-off is
not. After a short settle it launches TV Home if the app in front is the one
webOS resumed or a passive one (LG home, Live TV, boot logo). It does nothing
if the user put another app in front meanwhile (Netflix button, cast, an
HDMI device over CEC).

With `[tv] takeover = true`, when LG's launcher comes to the front the
watcher relaunches TV Home (about half a second of LG's launcher shows
first). Leaving TV Home for LG's launcher on purpose ("LG apps" on the home
page, or the Home button while in TV Home) opens a 120 s bypass. If the
server is down, the Home button simply shows LG's launcher.

## Developer Mode (`devmode-renew`)

LG's Developer Mode session lasts up to 1000 h. When it runs out, the next
real reboot (unplugging, a firmware update; standby is not a reboot) turns
Developer Mode off and deletes every dev-installed app. `devmode-renew` reads
the session token from the TV over the Dev Mode SSH (`ares-novacom --run cat
/var/luna/preferences/devmode_enabled`, cached in
`~/.config/tv-home/devmode-token`), then calls LG's
`CheckDevModeSession.dev` and `ResetDevModeSession.dev` and prints one JSON
line with `before_hours` and `after_hours`. On failure, or under 72 h left,
it sends one ntfy and exits 1. `--check` only reports; `--via-app` uses LG's
visible method (`ares-launch com.palmdts.devmode -p extend=true`).

If the session has already expired, LG answers `ERR_005` and only a restart
of the TV plus switching Dev Mode on again in the Developer Mode app helps;
then reinstall the dev apps.

## Install and test

```sh
tv/install                    # render, package, install, launch
tv/install --no-launch
tv/install --ui-url http://<server-ip>:8799/     # point at a test server
ares-launch --device tv <app_id> -p '{"uiUrl":"…","mode":"navigate|iframe|fallback"}'
ares-install --device tv --remove <app_id>
```

Close the app first (`ares-launch --device tv -c <app_id>`) or launch params
arrive as a relaunch.

## YouTube preloaded startup recovery

YouTube AdFree 0.5.3 can occasionally open its home screen on a cold start
instead of the requested video. `youtube-startup-recovery.js` is a recovery
script for that specific version: after five seconds it checks the preloaded
launch target and redirects only if the requested video is missing. The
script has a loop guard. It is not installed by TV Home's installer. Run `tv/youtube-recovery-install --device tv --check` to check the
installed hashes without a backup or any changes. Exit code 0 means the
recovery is present. For installation, back up
YouTube AdFree 0.5.3 into a tar archive containing its app directory, then run
`tv/youtube-recovery-install --device <ares-device> --backup <archive>`.
The installer verifies the app files and backup against known hashes before
repackaging and installing it. Keep the backup to restore the original.
Reinstalling or updating YouTube AdFree removes the patch. This workaround was
verified on one TV but the race is intermittent.

TV Home's hosted UI starts on Jellyfin when enabled (otherwise the first
configured section), and returns there on relaunch. The default server startup mode retries a lost connection every second. After updating an
existing installation, reinstall its generated unit and run systemd's
`daemon-reload` and restart the watcher.

## Twitch and game shortcuts

Set `[twitch] browser_profile` and optionally `ssh_host` to the Firefox-family
profile signed in to Twitch. The server copies only `.twitch.tv` cookies into
a separate mode-600 store. Install Twitch AdFree and run
`tv/twitch-adfree-patch --device <ares-device>` for the supported 1.6.6
version; `--check` and `--restore` are available. The checksum-guarded patch
opens selected channels and controls chat and quality. Reapply it after a
reinstall; other versions are refused.

Add `[[steam.shortcuts]]` entries to configure Sunshine app IDs and optional
art URLs. The Games section also lists installed Steam games, including games
not yet played. A Steam game tile opens Big Picture; a configured Sunshine
shortcut launches its selected app. IDs and art are supplied by the user.

For the C5 remote appearing as a Moonlight controller,
`tv/moonlight-controller-filter --device <ares-device>` patches only the
known Moonlight 1.6.36 SDL build; `--check` and `--restore` are available.
Other builds are rejected.
