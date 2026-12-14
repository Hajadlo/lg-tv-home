"""Exercise the actual command line, including misleading successful registrations."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "tv"))
import autolaunch
import render
import tvconfig
import tvwake


@pytest.fixture
def tv(tmp_path, monkeypatch):
    cfg = tmp_path / "config.toml"
    cfg.write_text('[tv]\nares_device = "screen"\napp_id = "net.test.home"\n')
    monkeypatch.setenv("TVHOME_CONFIG", str(cfg))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    monkeypatch.chdir(tmp_path)
    cli = tmp_path / "ares-novacom"
    cli.write_text('''#!/usr/bin/env python3
from pathlib import Path
import json, os, shlex, sys
device = sys.argv[2]
cmd, arg = shlex.split(sys.argv[4])[-2:]
method = cmd.rsplit("/", 1)[-1]
with open("calls", "a") as out:
    print(device, method, file=out)
state = Path("state")
reply = {"returnValue": True}
if method == "addDevice" and not os.getenv("IGNORE_ADD"):
    state.write_text(json.loads(arg)["appId"])
if method == "deleteDevice":
    assert json.loads(arg)["appId"] == state.read_text()
    state.unlink()
if method == "getAllInputStatus":
    reply["devices"] = [{"id":"MVPD_IP-"+state.read_text(),"connected":True}] if state.exists() else []
if method == "getLastInput":
    reply["lastSourceAppId"] = os.getenv("OTHER_INPUT", state.read_text())
print("[Info] Set target device", device)
print(json.dumps(reply))
''')
    cli.chmod(0o755)
    return lambda *args: subprocess.run([ROOT / "tv/native-input", *args], capture_output=True, text=True)


@pytest.mark.parametrize("args,device,app", [
    ([], "screen", "net.test.home"),
    (["--device", "other", "--lite"], "other", "com.tvhome.lite"),
])
def test_add_check_remove(tv, args, device, app, monkeypatch):
    assert tv("add", *args).returncode == 0
    assert Path("state").read_text() == app
    assert Path("calls").read_text().splitlines()[0] == device + " addDevice"
    monkeypatch.setenv("OTHER_INPUT", "com.webos.app.hdmi1")
    assert tv("status", *args).returncode == 1
    assert tv("remove", *args).returncode == 0
    assert not Path("state").exists()


def test_add_must_appear_in_inputs(tv, monkeypatch):
    monkeypatch.setenv("IGNORE_ADD", "1")
    r = tv("add")
    assert r.returncode == 1 and "missing or disconnected" in r.stderr


def test_both_manifests_allow_input_registration(tmp_path):
    cfg = tvconfig.from_dict({"tv": {"app_id": "net.test.home"}})
    assert not cfg["tv"]["native_startup"]
    render.render(tmp_path, cfg, "http://example.test/")
    for path in [tmp_path, ROOT / "lite/app"]:
        assert json.loads((path / "appinfo.json").read_text())["supportGIP"] is True


def test_native_mode_never_launches_on_wake_but_handles_remote():
    p = autolaunch.Policy(native=True, takeover=True)
    p.on_power({"state": "Suspend"}, 0)
    p.on_power({}, 1)
    assert p.power == "off"
    p.on_power({"state": "Active"}, 2)
    assert not p.tick(12)
    p.on_disconnect(13)
    p.on_reconnect({"state": "Active"}, autolaunch.LG_HOME_ID, 14)
    assert not p.tick(28)
    p.on_app("org.jellyfin.webos", 29)
    assert any(r.get("action") == "launch" for r in p.on_app(autolaunch.LG_HOME_ID, 30))
    p.on_app(autolaunch.HOME_ID, 31)
    assert not any(r.get("action") for r in p.on_app(autolaunch.LG_HOME_ID, 32))


def test_notify_waits_after_power_off_and_exhausted_retries(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))

    async def check():
        attempts = []
        idle = asyncio.Event()

        async def session(wake):
            attempts.append("try")
            if len(attempts) in (1, 4):
                idle.set()
            return "off" if len(attempts) == 1 else "failed"

        tvwake.notify()  # a stopped watcher must not prevent a page load
        with tvwake.listen() as wake:
            task = asyncio.create_task(autolaunch.watch_native(wake, session, retries=(0, 0)))
            try:
                await asyncio.wait_for(idle.wait(), 1)
                idle.clear()
                await asyncio.sleep(.02)
                assert len(attempts) == 1
                tvwake.notify()
                await asyncio.wait_for(idle.wait(), 1)
                await asyncio.sleep(.02)
                assert len(attempts) == 4 and not task.done()
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(check())
