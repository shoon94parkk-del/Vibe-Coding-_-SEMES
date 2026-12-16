"""View or change simulator modes using only the Python standard library."""

from pathlib import Path
import sys
import tempfile


DEVICES = ("chiller", "cleaner", "robot")
MODES = ("normal", "alarm", "delay", "error", "drop")
MODES_DIR = Path(__file__).resolve().parent / "sims" / "modes"


def read_mode(device):
    """Use normal when a mode file is missing or cannot be read as UTF-8."""
    try:
        return (MODES_DIR / f"{device}.txt").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return "normal"


def print_modes(highlight_abnormal=False):
    for device in DEVICES:
        mode = read_mode(device)
        marker = "  ← 장애모드" if highlight_abnormal and mode != "normal" else ""
        print(f"{device}: {mode}{marker}")


def write_mode(device, mode):
    """Replace a complete file so a simulator cannot read a partial write."""
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=MODES_DIR,
            prefix=f".{device}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(mode + "\n")
        # Close the temporary file before replacement, including on Windows.
        temporary_path.replace(MODES_DIR / f"{device}.txt")
        temporary_path = None
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass


def print_usage():
    print(
        "Usage: python set_mode.py "
        "[<chiller|cleaner|robot|all> <normal|alarm|delay|error|drop>]",
        file=sys.stderr,
    )


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv

    if not args:
        print_modes(highlight_abnormal=True)
        return 0

    # Validate every argument before creating directories or changing files.
    if (
        len(args) != 2
        or args[0] not in (*DEVICES, "all")
        or args[1] not in MODES
    ):
        print_usage()
        return 1

    device, mode = args
    targets = DEVICES if device == "all" else (device,)
    try:
        MODES_DIR.mkdir(parents=True, exist_ok=True)
        for target in targets:
            write_mode(target, mode)
    except OSError as exc:
        print(f"Error: could not update mode files: {exc}", file=sys.stderr)
        return 1

    print_modes()
    return 0


if __name__ == "__main__":
    sys.exit(main())
