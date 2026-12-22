"""Archive Filmmaker. Run from a film project, with an absolute path to this file.

doctor                     check availability without installing anything
setup [--audio] [--speech] create a private runtime, adding optional tools on request
search, scout              search without installing the renderer
selects, make              inspect candidate shots or build a checked film
fonts [word]               list the typefaces on this machine
cleanup [--apply]          inspect or remove verified shots in this project
fetch, look, cut, sound, deliver, check, listen, hear   individual tools (--help)
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
HOME = Path(os.getenv("AFM_HOME", Path.home() / ".local/share/archive-filmmaker")).expanduser().resolve()
VENV = HOME / "venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
CORE = ["numpy>=1.24,<3", "opencv-python-headless>=4.8,<6", "Pillow>=10,<14"]
AUDIO = ["onnxruntime>=1.17,<2", "tokenizers>=0.19,<1", "matplotlib>=3.8,<4"]
TOOLS = "fetch look cut sound deliver check listen hear selects make fonts".split()
QUICK = ["search", "scout", "cleanup"]      # these need no installed libraries
VERSION = "1.1-beta.7"


def run(args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def media_ready():
    if not all(shutil.which(x) for x in ("ffmpeg", "ffprobe")):
        return False
    try:
        run(["ffprobe", "-version"], capture_output=True, timeout=15)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "check.mp4"
            run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=0.5",
                 "-f", "lavfi", "-i", "sine=duration=0.5", "-c:v", "libx264", "-c:a", "aac",
                 "-af", "loudnorm", out], capture_output=True, timeout=30)
            run(["ffprobe", "-v", "error", out], capture_output=True, timeout=15)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def private_media():
    # Only use an already installed offline bundle, never an implicit remote installer.
    if PY.is_file() and (HOME / "use-bundled").is_file():
        proc = subprocess.run([str(PY), "-I", "-c",
            "import portable_ffmpeg_full; from portable_ffmpeg import get_ffmpeg; print(get_ffmpeg()[0])"],
            capture_output=True, text=True)
        if proc.returncode == 0:
            folder = Path(proc.stdout.strip().splitlines()[-1]).parent
            os.environ["PATH"] = str(folder) + os.pathsep + os.getenv("PATH", "")


def runtime():
    return PY if PY.is_file() else Path(sys.executable)


def version_of(python):
    try:
        out = run([python, "-I", "-c", "import sys; print(*sys.version_info[:2])"], capture_output=True, text=True).stdout
        return tuple(int(x) for x in out.split())
    except (OSError, ValueError, subprocess.SubprocessError):
        return (0, 0)


def best_python():
    """The python3 that comes with a Mac is 3.9. Build on a newer one when the machine already has it."""
    here = Path(sys.executable).resolve()
    if sys.version_info >= (3, 11):
        return here
    for name in ("python3.12", "python3.13", "python3.11", "python3.14", "python3"):
        for place in (None, "/opt/homebrew/bin", "/usr/local/bin"):
            found = shutil.which(name, path=place)
            if found and (3, 11) <= version_of(found) <= (3, 14):
                return Path(found).resolve()
    return here


def imports(modules):
    return subprocess.run([str(runtime()), "-I", "-c", "import " + modules],
                                            capture_output=True).returncode == 0


def setup(args):
    parser = argparse.ArgumentParser(description="Install into a private environment only")
    parser.add_argument("--audio", action="store_true", help="optional sound analysis")
    parser.add_argument("--speech", action="store_true", help="optional speech recognition")
    opts = parser.parse_args(args)
    HOME.mkdir(parents=True, exist_ok=True)
    uv = shutil.which("uv")
    if not PY.is_file():
        if VENV.exists():
            sys.exit(f"Incomplete environment at {VENV}. Use a new writable AFM_HOME.")
        if uv:
            version = sys.executable if (3, 11) <= sys.version_info[:2] <= (3, 14) else "3.12"
            run([uv, "venv", "--python", version, VENV])
        else:
            run([best_python(), "-I", "-m", "venv", VENV])
    if not (VENV / "pyvenv.cfg").is_file():
        sys.exit("Expected a private virtual environment. Choose another AFM_HOME.")
    def install(specs):
        installer = [uv, "pip", "install", "--python", PY] if uv else [PY, "-I", "-m", "pip", "install"]
        run(installer + ["--only-binary=:all:"] + specs)
    if not imports("numpy,cv2,PIL.ImageFont"):
        install(CORE)
    if not media_ready():
        if run([PY, "-c", "import sys; print(int(sys.version_info >= (3,11)))"],
               capture_output=True, text=True).stdout.strip() != "1":
            sys.exit("Need Python 3.11+ for private FFmpeg. Use a newer Python with a fresh AFM_HOME or provide ffmpeg and ffprobe.")
        install(["portable-ffmpeg-full==0.5.0"])
        (HOME / "use-bundled").touch()
        private_media()
    if opts.audio and not imports("onnxruntime,tokenizers,matplotlib"):
        install(AUDIO)
    if opts.speech and not imports("faster_whisper"):
        install(["faster-whisper>=1.1,<2"])
    doctor()


def doctor():
    import afm_sources as sources
    core = imports("numpy,cv2,PIL.ImageFont")
    media = media_ready()
    missing = [s for s in sources.SOURCES if sources.missing_key(s)]
    print("Archive Filmmaker", VERSION)
    print("Interpreter:", runtime(), "(Python {}.{})".format(*version_of(runtime())))
    print("Editing:", "ready" if core else "run setup")
    print("FFmpeg, FFprobe, H.264, AAC and loudness:", "passed" if media else "run setup")
    print("Optional audio analysis:", "installed" if imports("onnxruntime,tokenizers,matplotlib") else "off")
    print("Optional transcription:", "installed" if imports("faster_whisper") else "off")
    print("You can start searching without API keys.")
    if missing:
        print("Optional direct connections not configured:", ", ".join(missing))
    if not core or not media:
        sys.exit(1)


def main():
    sys.dont_write_bytecode = True
    os.environ.update(PYTHONUTF8="1", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
    os.environ.pop("PYTHONPATH", None)
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    if sys.argv[1] == "--version":
        print(VERSION)
        return
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd in QUICK:
        # Prefer the private Python once there is one: an old system Python can't reach every library.
        run([runtime(), HERE / (cmd + ".py"), *args])
        return
    private_media()
    if cmd == "doctor":
        doctor()
    elif cmd == "setup":
        setup(args)
    elif cmd in TOOLS:
        if not PY.is_file() and not imports("numpy,cv2,PIL.ImageFont"):
            sys.exit("Run afm.py setup first. Search and scout work without it.")
        if cmd == "hear" and "words" not in args and not imports("onnxruntime,tokenizers,matplotlib"):
            sys.exit("Optional analysis is off. Use setup --audio if wanted.")
        if (cmd, args[:1]) in (("hear", ["words"]), ("listen", ["transcribe"])) and not imports("faster_whisper"):
            sys.exit("Optional transcription is off. Use setup --speech if wanted.")
        run([runtime(), HERE / (cmd + ".py"), *args])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        if sys.argv[1:2] == ["setup"]:
            print("Setup failed. Check network access, available binary wheels, and a writable AFM_HOME. "
                  "Search still works. Try Python 3.12 or uv with a fresh AFM_HOME.", file=sys.stderr)
        sys.exit(e.returncode)
    except OSError as e:
        sys.exit(str(e))
