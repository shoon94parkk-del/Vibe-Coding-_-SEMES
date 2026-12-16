"""저장소 루트 호환 진입점. 실제 코드는 semes-fab/chiller_client.py."""

from pathlib import Path
import runpy
import sys


def main():
    project = Path(__file__).resolve().parent / "semes-fab"
    sys.path.insert(0, str(project))
    runpy.run_path(str(project / "chiller_client.py"), run_name="__main__")


if __name__ == "__main__":
    main()
