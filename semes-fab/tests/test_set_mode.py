"""4차시 제공 테스트: specs/TOOL_set_mode.md의 완료 기준

실행(프로젝트 루트에서):  python -m pytest tests/test_set_mode.py -q
이 파일의 기대값은 수정하지 마세요. 테스트가 끝나면 모드 파일은 원래 내용으로 돌아갑니다.
"""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "set_mode.py")
MODES_DIR = os.path.join(ROOT, "sims", "modes")
DEVICES = ("chiller", "cleaner", "robot")

pytestmark = pytest.mark.skipif(not os.path.exists(SCRIPT), reason="set_mode.py를 아직 만들지 않았습니다")


def path(dev):
    return os.path.join(MODES_DIR, f"{dev}.txt")


def read(dev):
    with open(path(dev), encoding="utf-8") as f:
        return f.read().strip()


@pytest.fixture(autouse=True)
def keep_mode_files():
    saved = {}
    for dev in DEVICES:
        try:
            with open(path(dev), "rb") as f:
                saved[dev] = f.read()
        except OSError:
            saved[dev] = None
    for dev in DEVICES:
        with open(path(dev), "w", encoding="utf-8") as f:
            f.write("normal\n")
    yield
    for dev, data in saved.items():
        if data is None:
            if os.path.exists(path(dev)):
                os.remove(path(dev))
        else:
            with open(path(dev), "wb") as f:
                f.write(data)


def run(*args, cwd=ROOT):
    return subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)


def test_인자_없이_실행하면_세_장비의_현재_모드를_보여준다():
    r = run()
    assert r.returncode == 0
    for dev in DEVICES:
        assert dev in r.stdout
    assert "normal" in r.stdout


def test_장비_하나의_모드를_바꾼다():
    r = run("robot", "drop")
    assert r.returncode == 0
    assert read("robot") == "drop"
    assert read("chiller") == "normal" and read("cleaner") == "normal"


def test_all은_세_장비를_모두_바꾼다():
    assert run("all", "alarm").returncode == 0
    assert [read(d) for d in DEVICES] == ["alarm"] * 3


def test_모드_5가지를_모두_받는다():
    for mode in ("normal", "alarm", "delay", "error", "drop"):
        assert run("cleaner", mode).returncode == 0
        assert read("cleaner") == mode


def test_틀린_장비_이름이면_종료코드_1이고_파일을_바꾸지_않는다():
    r = run("pump", "alarm")
    assert r.returncode == 1
    assert [read(d) for d in DEVICES] == ["normal"] * 3


def test_틀린_모드_이름이면_종료코드_1이고_파일을_바꾸지_않는다():
    r = run("chiller", "broken")
    assert r.returncode == 1
    assert read("chiller") == "normal"


def test_인자_개수가_틀리면_종료코드_1():
    assert run("chiller").returncode == 1


def test_다른_폴더에서_실행해도_프로젝트의_모드_파일을_바꾼다(tmp_path):
    r = run("chiller", "error", cwd=str(tmp_path))
    assert r.returncode == 0
    assert read("chiller") == "error"
    assert not (tmp_path / "sims").exists()
