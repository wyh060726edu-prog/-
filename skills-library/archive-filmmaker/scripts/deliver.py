#!/usr/bin/env python3
"""Put picture and sound together into files ready to post.

  python3 deliver.py --picture picture_wide.mp4 --sound mix.wav --out "Glass that grows.mp4" --platform x
  python3 deliver.py --picture picture_square.mp4 --sound mix.wav --out gtg_square.mp4 --poster 41.5

The picture from cut.py is already final H.264, so normally it is copied, not re-encoded; only
the sound is encoded (AAC 320k). If a platform's size cap would be broken, the picture is
re-encoded once at the bitrate that fits. A film longer than the platform allows is refused,
not trimmed: cutting it down is an editing decision.
"""
import argparse
import json
import os
import subprocess
import sys

# Upload limits as of late 2026. They change: check the platform's help page before relying on them.
PLATFORMS = {
    "x": {"seconds": 140, "mb": 512, "note": "free accounts; Premium allows longer"},
    "instagram": {"seconds": 180, "mb": 1000, "note": "Reels; 9:16 fills the screen, 4:5 or 1:1 for the feed"},
    "tiktok": {"seconds": 600, "mb": 1000, "note": "9:16"},
    "linkedin": {"seconds": 600, "mb": 5000, "note": ""},
    "youtube": {"seconds": None, "mb": None, "note": ""},
    "none": {"seconds": None, "mb": None, "note": ""},
}


def stream(path, kind):
    data = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path],
                          capture_output=True, text=True)
    if data.returncode:
        sys.exit(f"Cannot probe {path}: {data.stderr.strip()}")
    for s in json.loads(data.stdout)["streams"]:
        if s.get("codec_type") == kind and not s.get("disposition", {}).get("attached_pic"):
            try:
                if float(s["duration"]) > 0:
                    return s
            except (KeyError, ValueError, TypeError):
                pass
    sys.exit(f"Missing {kind} stream or unknown duration in {path}.")


def encode(picture, sound, out, codec):
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", picture]
    if sound:
        cmd += ["-i", sound]
    cmd += ["-map", "0:V:0"] + codec
    if sound:
        cmd += ["-map", "1:a:0", "-c:a", "aac", "-b:a", "320k", "-ar", "48000"]
    cmd += ["-movflags", "+faststart", out]
    if subprocess.run(cmd).returncode:
        sys.exit("Could not encode the film.")


def main():
    import tempfile
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--picture", required=True)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--sound")
    group.add_argument("--silent", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument("--platform", default="none", choices=sorted(PLATFORMS))
    ap.add_argument("--max-mb", type=float)
    ap.add_argument("--max-seconds", type=float)
    ap.add_argument("--poster", type=float)
    a = ap.parse_args()
    if os.path.realpath(a.out) in [os.path.realpath(x) for x in (a.picture, a.sound) if x]:
        sys.exit("Choose an output distinct from the inputs.")
    platform = PLATFORMS[a.platform]
    max_s = a.max_seconds or platform["seconds"]
    max_mb = a.max_mb or platform["mb"]
    video = stream(a.picture, "video")
    length = float(video["duration"])
    if max_s and length > max_s + 0.001:
        sys.exit(f"Picture lasts {length:.3f}s, exceeding {max_s}s. Prepare a shorter cut.")
    if a.sound:
        audio_length = float(stream(a.sound, "audio")["duration"])
        if abs(audio_length - length) > 0.05:
            sys.exit(f"Picture lasts {length:.3f}s but sound lasts {audio_length:.3f}s. Remix to the picture length. No export written.")
    if a.poster is not None and not 0 <= a.poster < length:
        sys.exit("Poster time is outside the film.")
    copy = video.get("codec_name") == "h264" and video.get("pix_fmt") == "yuv420p"
    h264 = ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-profile:v", "high"]
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(a.out))) as td:
        tmp = os.path.join(td, "film.mp4")
        encode(a.picture, a.sound, tmp, ["-c:v", "copy"] if copy else h264 + ["-crf","17"])
        if max_mb and os.path.getsize(tmp) > max_mb * 2**20:
            kbps = int(max_mb * 0.93 * 8388.608 / length - (330 if a.sound else 0))
            if kbps < 64:
                sys.exit("Size limit too small for this duration.")
            encode(a.picture, a.sound, tmp, h264 + ["-b:v", f"{kbps}k", "-maxrate", f"{int(kbps*1.5)}k",
                                                    "-bufsize", f"{kbps*3}k"])
        result = stream(tmp, "video")
        actual = float(result["duration"])
        size = os.path.getsize(tmp) / 2**20
        if abs(length - actual) > 0.025 or (video.get("nb_frames") and video["nb_frames"] != result.get("nb_frames")):
            sys.exit("Output lost or gained frames. Previous export preserved.")
        if a.sound and abs(float(stream(tmp, "audio")["duration"]) - actual) > 0.075:
            sys.exit("Output sound is out of length tolerance.")
        if (max_mb and size > max_mb) or (max_s and actual > max_s + 0.001):
            sys.exit("Export still exceeds the chosen limit. Previous export preserved.")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", tmp, "-f", "null", "-"], check=True)
        if a.poster is not None:
            poster = os.path.join(td, "poster.jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a.poster), "-i", tmp, "-frames:v", "1", "-q:v", "2", poster], check=True)
            os.replace(poster, os.path.splitext(a.out)[0] + "_poster.jpg")
        os.replace(tmp, a.out)
    print(f"{a.out}: {actual:.3f}s, {size:.2f} MB, {result['width']}x{result['height']}")


if __name__ == "__main__":
    main()
