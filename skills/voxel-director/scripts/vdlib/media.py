"""FFmpeg and FFprobe: reading videos back, writing deliveries, and looking at sound."""
import array
import json
import math
import re
import subprocess
import sys
import wave
from fractions import Fraction
from pathlib import Path

from . import UserError, timing, tools

BT709 = "out_color_matrix=bt709:out_range=tv"


def probe(path):
    """What the file says about itself, plus the number of frames that really decode."""
    path = Path(path)
    if not path.is_file():
        raise UserError(f"There is no file {path}", "Check the path; put it in quotes if it contains spaces.")
    r = tools.quiet([tools.find("ffprobe"), "-v", "error", "-count_frames", "-show_entries",
                     "format=duration,start_time,format_name,bit_rate:stream=index,codec_type,codec_name,width,height,sample_aspect_ratio,avg_frame_rate,r_frame_rate,nb_read_frames,duration,start_time,pix_fmt,"
                     "color_space,color_range,color_transfer,sample_rate,channels", "-of", "json", path], 900)
    try:
        d = json.loads(r.stdout.decode("utf-8", "replace"))
    except ValueError:
        d = {}
    if r.returncode or not d.get("streams"):
        raise UserError(f"{path.name} cannot be read as a video: {r.stderr.decode('utf-8', 'replace').strip().splitlines()[-1:] or 'no streams'}", "")
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    num = lambda s, k: float(s[k]) if s and s.get(k) not in (None, "N/A") else None
    out = {"file": str(path), "container": d["format"].get("format_name"), "duration": num(d["format"], "duration"), "start": num(d["format"], "start_time"), "video": None, "audio": None}
    if v:
        fps = Fraction(v["avg_frame_rate"]) if v.get("avg_frame_rate", "0/0") not in ("0/0", "0/1") else Fraction(v["r_frame_rate"])
        out["video"] = {"codec": v["codec_name"], "width": v["width"], "height": v["height"], "pixel_aspect": v.get("sample_aspect_ratio", "unknown"), "fps": timing.fps_text(fps), "frames": int(v.get("nb_read_frames") or 0),
                        "duration": num(v, "duration"), "start": num(v, "start_time"), "pixel_format": v.get("pix_fmt"), "colour": v.get("color_space", "untagged"), "range": v.get("color_range", "untagged"),
                        "constant_rate": v.get("avg_frame_rate") == v.get("r_frame_rate")}
    if a:
        out["audio"] = {"codec": a["codec_name"], "rate": int(a.get("sample_rate") or 0), "channels": a.get("channels"), "duration": num(a, "duration"), "start": num(a, "start_time")}
    return out


def raw_frames(source, w, h, fps=None, first=1, crop=None):
    """RGB pictures (bytes, w * h * 3) one after another, from a video file or a folder of f_00001.png ... frames. Colours are converted with BT.709."""
    source = Path(source)
    cut = f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else ""
    if source.is_dir():
        cmd = ["-framerate", str(fps or 24), "-start_number", str(first), "-i", str(source / "f_%05d.png"), "-vf", f"{cut}scale={w}:{h}:flags=area,format=rgb24"]
    else:
        cmd = ["-i", str(source), "-map", "0:v:0", "-vf", f"{cut}scale={w}:{h}:flags=area:in_color_matrix=bt709:in_range=tv,format=rgb24", "-fps_mode", "passthrough"]
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    p = subprocess.Popen([tools.find("ffmpeg"), "-v", "error", "-nostdin", *cmd, "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **flags)
    n = w * h * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield b
    finally:
        p.stdout.close()
        p.terminate()
        p.wait()


def ffmpeg(args, what):
    r = tools.quiet([tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", *args], 3600)
    if r.returncode:
        raise UserError(f"FFmpeg could not {what}: {r.stderr.decode('utf-8', 'replace').strip()[-600:]}", "")


def encode(frames, out, project, first, last, crf=18, audio=True, canvas=None, start_number=None):
    """H.264 in MP4 from native PNG frames: 4:2:0, BT.709 tags, square pixels, and exactly last - first + 1 frames.

    The sound starts at the film's own time for `first`, so a short excerpt stays in sync. Silence inside the song file is never trimmed."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    n = last - first + 1
    length = Fraction(n) / project.fps
    vf = ""
    if canvas:
        w, h = project.profile("final")["size"]
        c = canvas["canvas"]
        vf = f"pad={c[0]}:{c[1]}:{(c[0] - w) // 2}:{(c[1] - h) // 2}:color=0x{canvas['background'].lstrip('#')},"
    vf += f"scale={BT709}:flags=accurate_rnd+full_chroma_int,setsar=1"
    cmd = ["-framerate", timing.fps_text(project.fps), "-start_number", str(start_number or first), "-i", str(Path(frames) / "f_%05d.png")]
    a = project["audio"] if audio else None
    if a:
        t0 = Fraction(first - 1) / project.fps - Fraction(str(a["delay"]))  # film time in the song, before "in" is added
        into, wait = Fraction(str(a["in"])) + max(t0, 0), max(-t0, 0)
        cmd += ["-i", str(project.assets["audio.file"])]
        chain = f"atrim=start={float(into):.6f},asetpts=PTS-STARTPTS,"
        if wait:
            chain += f"adelay={round(float(wait) * 1000)}:all=1,"
        if a["gain_db"]:
            chain += f"volume={a['gain_db']}dB,"
        cmd += ["-filter_complex", f"[0:v]{vf}[v];[1:a]{chain}apad,atrim=duration={float(length):.6f}[a]", "-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
    else:
        cmd += ["-vf", vf, "-an"]
    part = out.with_name(out.stem + ".part" + out.suffix)
    ffmpeg([*cmd, "-frames:v", str(n), "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
            "-movflags", "+faststart", str(part)], f"write {out.name}")
    part.replace(out)
    return out


def verify(path, size, fps, frames, sound):
    """[(ok, what)] for a delivery: decoded frames, rate, size, pixel shape, format and sound length."""
    i = probe(path)
    v, a = i["video"], i["audio"]
    out = [(v["frames"] == frames, f"{v['frames']} decoded frames, expected {frames}"), (timing.rate(v["fps"]) == fps, f"{v['fps']} fps, expected {timing.fps_text(fps)}"),
           ([v["width"], v["height"]] == list(size), f"{v['width']} x {v['height']}, expected {size[0]} x {size[1]}"), (v["pixel_aspect"] in ("1:1", "unknown"), f"pixel aspect {v['pixel_aspect']}"),
           (v["pixel_format"] == "yuv420p", f"pixel format {v['pixel_format']}"), (v["colour"] == "bt709", f"colour tag {v['colour']}"), (bool(a) == bool(sound), "has sound" if a else "is silent")]
    if a and sound:
        want = float(Fraction(frames) / fps)
        out.append((abs((a["duration"] or 0) - want) < .06, f"sound lasts {a['duration']:.3f} s, film {want:.3f} s"))
        out.append((abs((a["start"] or 0) - (v["start"] or 0)) < .002, f"sound starts {((a['start'] or 0) - (v['start'] or 0)) * 1000:+.1f} ms after the picture"))
    return out, i


# ---------------------------------------------------------------- sound
def samples(path, rate=8000, start=0.0, length=None):
    """Mono samples as floats, exactly as they play: container offsets and leading silence are kept."""
    cmd = [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-af", f"aresample={rate}:first_pts=0,atrim=start={start:.6f}" + (f":duration={length:.6f}" if length else "") + ",asetpts=PTS-STARTPTS",
           "-ac", "1", "-f", "s16le", "-"]
    r = tools.quiet(cmd, 900)
    a = array.array("h")
    a.frombytes(r.stdout[:len(r.stdout) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return a


def onsets(pcm, rate=8000, gap=.12, rise=6.0, floor=.01):
    """Times at which the sound level jumps. These are attacks in the mix (drums, clicks, consonants alike): they say nothing about words."""
    hop = rate // 200
    level = [math.sqrt(sum(v * v for v in pcm[i:i + hop]) / hop) / 32768 for i in range(0, len(pcm) - hop, hop)]
    out, quiet = [], 1e-4
    for i, v in enumerate(level):
        before = max(level[max(0, i - 4):i], default=0.0)
        if v > floor and v > rise * max(before, quiet) and (not out or i / 200 - out[-1] > gap):
            j = i * hop                                                    # refine to the first loud sample
            peak = max(abs(x) for x in pcm[j:j + hop]) or 1
            out.append(next((j + k for k, x in enumerate(pcm[j:j + hop]) if abs(x) > .25 * peak), j) / rate)
    return out


def offset(a, b, rate=8000, limit=.25, window=1.0):
    """How many seconds b lags behind a, from the loudest second they share; None when there is not enough sound."""
    n, w = min(len(a), len(b)), int(window * rate)
    lag = int(limit * rate)
    if n < w + 2 * lag:
        w = max(rate // 4, n - 2 * lag)
        if n < w + 2 * lag:
            return None
    step = rate // 4
    energy = lambda i: sum(v * v for v in a[i:i + w:7])
    i = max(range(lag, n - w - lag + 1, step), key=energy)
    ref = [float(v) for v in a[i:i + w]]
    if max(map(abs, ref)) < 60:
        return None

    def score(k, q):
        seg = b[i + k:i + k + w:q]
        top = sum(x * y for x, y in zip(ref[::q], seg))
        return top / math.sqrt(sum(y * y for y in seg) + 1)
    coarse = max(range(-lag, lag + 1, 2), key=lambda k: score(k, 5))
    best = max(range(max(-lag, coarse - 6), min(lag, coarse + 6) + 1), key=lambda k: score(k, 1))
    return best / rate


def click_track(path, times, length, rate=48000):
    """A deterministic, non-musical test sound: a short 1 kHz tick at every given second, silence elsewhere."""
    pcm = array.array("h", bytes(2 * int(length * rate)))
    for t in times:
        i = round(float(t) * rate)
        for k in range(int(.03 * rate)):
            if 0 <= i + k < len(pcm):
                pcm[i + k] = round(24000 * math.sin(2 * math.pi * 1000 * (k + .5) / rate + math.pi / 5) * math.exp(-k / (.007 * rate)))
    if sys.byteorder == "big":
        pcm.byteswap()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm.tobytes())
    return path


def bars(rgb, w, h, limit=10):
    """Active picture (x, y, w, h) inside black bars, from one small RGB picture."""
    row = [max(rgb[3 * w * y:3 * w * (y + 1)]) > limit for y in range(h)]
    col = [max(max(rgb[3 * (y * w + x):3 * (y * w + x) + 3]) for y in range(h)) > limit for x in range(w)]
    if not any(row):
        return 0, 0, w, h
    y0, y1 = row.index(True), h - row[::-1].index(True)
    x0, x1 = col.index(True), w - col[::-1].index(True)
    return x0, y0, x1 - x0, y1 - y0


def clean_name(text):
    return re.sub(r"[^\w\-]+", "_", text.strip().lower()).strip("_") or "film"
