"""Run both command lines with local stand-ins for SSH and the webOS tools."""
import json
import os
import runpy
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STEAM = ROOT / "server/steam.py"
RECOVERY = ROOT / "tv/youtube-recovery-install"


def executable(path, body):
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)


@pytest.fixture
def cli(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setenv("TVHOME_CONFIG", str(tmp_path / "config.toml"))
    monkeypatch.setenv("TVHOME_CACHE_DIR", str(tmp_path))
    for tool in ("ares-novacom", "ares-package", "ares-install", "ssh"):
        executable(Path(tool), 'echo "$0 $*" >> calls; exit 99')

    def run(*args):
        return subprocess.run(args, text=True, capture_output=True)
    return run


def test_played(cli, tmp_path):
    root = tmp_path / "Steam files"
    Path("config.toml").write_text(f'[steam]\nssh_host="games"\nsteam_root="{root}"\nsteam_user_id=1\n')
    executable(Path("ssh"), '[ "$5" = games ] || exit 1\nexec sh -c "$6"')
    (root / "config").mkdir(parents=True)
    base = 76561197960265728
    (root / "config/loginusers.vdf").write_text(
        f'"users" {{ "{base + 1}" {{ "PersonaName" "Player" }} "{base + 2}" {{ "AccountName" "Guest" }} }}')
    (root / "steamapps").mkdir()
    (root / "steamapps/libraryfolders.vdf").write_text('"libraryfolders" { "0" { "path" "Other library" } }')
    library = root / "Other library/steamapps"
    library.mkdir(parents=True)
    (library / "appmanifest_10.acf").write_text('"AppState" { "appid" "10" "name" "Installed" }')
    Path("steam-names.json").write_text('{"20": {"name": "Removed", "type": "game"}}')
    for account, apps in enumerate([
        '10 { LastPlayed 1700000000 } 20 { cloud { quota 1 } LastPlayed 1600000000 Playtime 90 } '
        '1493710 { LastPlayed 1700000001 } 30 { Playtime 0 }',
        '20 { Playtime 60 }',
    ], start=1):
        folder = root / f"userdata/{account}/config"
        folder.mkdir(parents=True)
        (folder / "localconfig.vdf").write_text(
            'UserLocalConfigStore { Software { Valve { Steam { apps { ' + apps + ' } } } } }')
    result = cli(STEAM, "played", "--json")
    assert result.returncode == 0, result.stderr
    rows = json.loads(result.stdout)
    assert [(r["account"], r["appid"], r["name"], r["playtimeH"], r["installed"]) for r in rows] == [
        ("Player", 10, "Installed", 0, True),
        ("Player", 20, "Removed", 1.5, False),
        ("Guest", 20, "Removed", 1, False),
    ]
    assert rows[0]["lastPlayed"] and rows[2]["lastPlayed"] is None
    assert "Removed (20)  [not installed]" in cli(STEAM, "played").stdout


def test_played_errors(cli):
    assert cli(STEAM, "unknown").returncode == 2
    assert "ssh_host" in cli(STEAM, "played").stderr
    assert not Path("calls").exists()
    Path("config.toml").write_text('[steam]\nssh_host="offline"')
    result = cli(STEAM, "played")
    assert result.returncode == 1
    assert "ssh offline exited 99" in result.stderr


@pytest.mark.parametrize("index,script,status,message", [
    ("PATCHED_INDEX", "PATCHED_SCRIPT", 0, "with the startup recovery"),
    ("ORIGINAL_INDEX", "ORIGINAL_SCRIPT", 1, "without the startup recovery"),
    ("unknown", "PATCHED_SCRIPT", 1, "untouched"),
    ("PATCHED_INDEX", "unknown", 1, "untouched"),
])
def test_check_reads_only_hashes(cli, index, script, status, message):
    build = runpy.run_path(str(RECOVERY))
    root = build["ROOT"]
    executable(Path("ares-novacom"), f'''echo "$*" >> calls
echo "{build.get(index, 'unknown')}  {root}/index.js"
echo "{build.get(script, 'unknown')}  {root}/webOSUserScripts/userScript.js"
''')
    args = ["--backup", "missing.tar"] if status else []
    result = cli(RECOVERY, "--device", "screen", "--check", *args)
    assert result.returncode == status
    assert message in result.stdout + result.stderr
    assert Path("calls").read_text().splitlines() == [
        f"--device screen --run sha256sum {root}/index.js {root}/webOSUserScripts/userScript.js"]


def test_recovery_rejects_missing_backup_and_unknown_options_before_tv_access(cli):
    assert cli(RECOVERY).returncode == 2
    assert cli(RECOVERY, "--backup", "archive.tar", "--chek").returncode == 2
    assert not Path("calls").exists()
