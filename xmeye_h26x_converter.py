#!/usr/bin/env python3

# ---------------------------------------------------------------------------
import argparse
from datetime import datetime
from glob import glob
from mmap import mmap, ACCESS_READ
import os
from pathlib import Path
from struct import unpack
from subprocess import run
from sys import argv, executable, exit
import shutil

# ---------------------------------------------------------------------------
if shutil.which("ffmpeg") is None:
    raise RuntimeError("FFmpeg not found. Install ffmpeg and add it to PATH.")

try:
    import ffmpeg
except ImportError:
    run([executable, "-m", "pip", "install", "ffmpeg-python"], check=True)
    import ffmpeg

# ---------------------------------------------------------------------------
VERSION = "1.0.3"
AUTHOR = "Denis Victorov <master@denisvictorov.com>"
URL = "www.denisvictorov.com"

# ---------------------------------------------------------------------------
DEFAULT_CONTAINER_PARAMS = {
    "mp4": {"avcc_annex": False,},
    "m4v": {"avcc_annex": False,},
    "mov": {"avcc_annex": False,},
    "avi": {"avcc_annex": True,}, # avi only container support audio codec as a 'copy'
    "mkv": {"avcc_annex": True,},
    "ts" : {"avcc_annex": True},
}

use_annexb = {
        "annexb": True,
        "avcc": False,
        None: None
    }

FFMPEG_LOG_LEVELS = {
    "quiet",
    "panic", 
    "fatal", 
    "error", 
    "warning", 
    "info", 
    "verbose", 
    "debug", 
    "trace"
}

DEFAULT_CONTAINER = next(iter(DEFAULT_CONTAINER_PARAMS))
DEFAULT_V_CODEC = "copy"
DEFAULT_A_CODEC = "aac"
DEFAULT_FFMPEG_LOG_LEVEL = "error"

tmp_video_ext = "._h26x"
tmp_audio_ext = "._alaw"
tmp_extensions = [tmp_video_ext, tmp_audio_ext]

AUDIO_SPS = 8000

# ---------------------------------------------------------------------------
def u32(b): return unpack("<I", b)[0]

# ---------------------------------------------------------------------------
def u16(b): return unpack("<H", b)[0]

# ---------------------------------------------------------------------------
def norm_offset(ofs, default, total):
    if ofs is None:
        return default
    if ofs < 0:
        return total + ofs
    return ofs

# ---------------------------------------------------------------------------
def parse_xmeye_stream(file_xmeye, use_annexb=True, start_ofs=None, end_ofs=None):
    if not os.path.exists(file_xmeye):
        return None, "File not found"

    file_path = ".".join(str(file_xmeye).split('.')[:-1])
    file_size = os.path.getsize(file_xmeye)

    with open(file_xmeye, 'rb') as f:
        data = mmap(f.fileno(), 0, access=ACCESS_READ)

    marker = b'\x00\x00\x01'

    # =========================
    # PASS 1 — INDEXING
    # =========================
    frames = []

    pos = 0
    have_keyframe = False
    current_ts = None

    frame_count_since_ts = 0
    ts_start = None
    fps_samples = []

    i_count = 0
    p_count = 0
    a_count = 0

    t_count_skip = 0
    p_count_skip = 0
    a_count_skip = 0

    while pos < len(data) - 4:
        idx = data.find(marker, pos)
        if idx < 0 or idx + 3 >= len(data):
            break

        pos = idx + 3
        frame_type = data[idx + 3]

        try:
            # ---------- TIMESTAMP ----------
            if frame_type == 0xF9:
                if idx + 24 > len(data):
                    break

                if have_keyframe:

                    ts = u32(data[idx + 8:idx + 12])
                    current_ts = ts

                    if ts_start is not None:
                        delta_ts = ts - ts_start
                        if delta_ts > 0 and frame_count_since_ts > 0:
                            fps_samples.append(frame_count_since_ts / delta_ts)

                    ts_start = ts
                    frame_count_since_ts = 0
                else:
                    t_count_skip += 1

                pos = idx + 24

            # ---------- I FRAME ----------
            elif frame_type == 0xFC:
                if idx + 16 > len(data):
                    break

                have_keyframe = True

                ts = u32(data[idx + 8:idx + 12])
                current_ts = ts

                if ts_start is not None:
                    delta_ts = ts - ts_start
                    if delta_ts > 0 and frame_count_since_ts > 0:
                        fps_samples.append(frame_count_since_ts / delta_ts)

                    ts_start = ts
                    frame_count_since_ts = 0

                payload_len = u32(data[idx + 12:idx + 16])
                if idx + 16 + payload_len > len(data):
                    break

                frames.append({
                    "type": "I",
                    "pos": idx,
                    "len": payload_len,
                    "ts": current_ts,
                })
                i_count += 1

                frame_count_since_ts += 1
                pos = idx + 16 + payload_len

            # ---------- P FRAME ----------
            elif frame_type == 0xFD:
                if idx + 8 > len(data):
                    break

                payload_len = u32(data[idx + 4:idx + 8])
                if idx + 8 + payload_len > len(data):
                    break

                if have_keyframe:
                    frames.append({
                        "type": "P",
                        "pos": idx,
                        "len": payload_len,
                        "ts": current_ts,
                    })
                    p_count += 1
                    frame_count_since_ts += 1
                else:
                    p_count_skip += 1

                pos = idx + 8 + payload_len

            # ---------- AUDIO ----------
            elif frame_type == 0xFA:
                if idx + 8 > len(data):
                    break

                payload_len = u16(data[idx + 6:idx + 8])
                if idx + 8 + payload_len > len(data):
                    break

                if have_keyframe:
                    frames.append({
                        "type": "A",
                        "pos": idx,
                        "len": payload_len,
                        "ts": current_ts,
                    })
                    a_count += 1
                else:
                    a_count_skip += payload_len

                pos = idx + 8 + payload_len

            else:
                pos += 1

        except Exception:
            pos += 1

    # =========================
    # VALIDATION AND FPS
    # =========================
    if not fps_samples:
        return None, "Time samples not found"

    fps_samples.sort()
    mid = len(fps_samples) // 2
    fps = fps_samples[mid] if len(fps_samples) % 2 else \
          (fps_samples[mid - 1] + fps_samples[mid]) / 2

    if fps <= 0:
        return None, "FPS calculation error"

    total_duration = frames[-1]["ts"] - frames[0]["ts"]

    # =========================
    # RANGE (Python slicing)
    # =========================

    start_ts = frames[0]["ts"] + norm_offset(start_ofs, 0, total_duration)
    end_ts = frames[0]["ts"] + norm_offset(end_ofs, total_duration, total_duration)

    if start_ts > end_ts:
        start_ts, end_ts = end_ts, start_ts

    # =========================
    # FIND FIRST KEYFRAME IN RANGE
    # =========================
    start_idx = 0
    
    for i, f in enumerate(frames):
        if f["type"] == "I" and f["ts"] <= start_ts:
            start_idx = i
        elif f["type"] == "I" and f["ts"] > start_ts:
            break

    # =========================
    # PASS 2 — WRITE
    # =========================
    tmp_video = open(file_path + tmp_video_ext, "wb")
    tmp_audio = open(file_path + tmp_audio_ext, "wb")

    p_count_wr = 0
    i_count_wr = 0
    a_count_wr = 0

    ts_start_by_key = frames[start_idx]["ts"]

    for f in frames[start_idx:]:
        if f["ts"] > end_ts:
            break

        ts_end_by_key = f["ts"]
        idx = f["pos"]

        if f["type"] in ("I", "P"):
            if f["type"] == "I":
                start = idx + 16 if use_annexb else idx + 12
                end = idx + 16 + f["len"]
                i_count_wr += 1
            else:
                start = idx + 8 if use_annexb else idx + 4
                end = idx + 8 + f["len"]
                p_count_wr += 1

            tmp_video.write(data[start:end])

        elif f["type"] == "A":
            start = idx + 8
            end   = start + f["len"]
            tmp_audio.write(data[start:end])
            a_count_wr += 1

    tmp_video.close()
    tmp_audio.close()

    # =========================
    # INFO
    # =========================
    start_pos = ts_start_by_key - frames[0]["ts"]
    end_pos = ts_end_by_key - frames[0]["ts"]
    if start_ofs is not None or end_ofs is not None:
        ofs_text =  f"[{start_ofs}:{end_ofs}]->[{start_pos}:{end_pos}]({end_pos - start_pos}) of "
    else:
        ofs_text = f""

    fmt_div  = lambda wr, total: f"/{total}" if total != wr else ""
    fmt_skip = lambda skip, fmt="": (f"-{format(skip, fmt)}" if skip not in (0, None) else "")

    stats = (f"FPS:{fps:.1f}, "
        f"AF:{a_count_wr}{fmt_div(a_count_wr, a_count)}, "
        f"IF:{i_count_wr}{fmt_div(i_count_wr, i_count)}, "
        f"PF:{p_count_wr}{fmt_div(p_count_wr, p_count)}{fmt_skip(p_count_skip)}, "
        f"TF:{len(fps_samples)}{fmt_skip(t_count_skip)}, "
        f"T(s):{ofs_text}{total_duration:.1f}{fmt_skip(a_count_skip / AUDIO_SPS, '.1f')}"
        # f", t_skip:{t_count_skip}, p_skip:{p_count_skip}, a_skip:{a_count_skip}"
    )
    return fps, stats

# ---------------------------------------------------------------------------
def parse_and_convert_file(
        file, 
        container=None, 
        v_codec=None, 
        a_codec=None, 
        start_ofs=None, 
        end_ofs=None, 
        start_ofs_f=None,
        end_ofs_f=None,
        use_annexb=None,
        loglevel=None
):
    base_path_file = ".".join(str(file).split('.')[:-1])

    container = DEFAULT_CONTAINER if container is None else container
    v_codec = DEFAULT_V_CODEC if v_codec is None else v_codec
    a_codec = DEFAULT_A_CODEC if a_codec is None else a_codec
    loglevel = DEFAULT_FFMPEG_LOG_LEVEL if loglevel is None else loglevel

    if container in DEFAULT_CONTAINER_PARAMS:
        if use_annexb is None:
            use_annexb = DEFAULT_CONTAINER_PARAMS[container]["avcc_annex"]

    fps, res = parse_xmeye_stream(
        file,
        use_annexb=use_annexb,
        start_ofs=start_ofs,
        end_ofs=end_ofs,
    )

    convert_result = False

    if fps:
        out_kwargs = {}

        if start_ofs_f is not None and end_ofs_f is not None:
            if (end_ofs_f - start_ofs_f) <= 0:
                raise ValueError("Invalid range: end must be greater than start")

        if start_ofs_f is not None:
            out_kwargs["ss"] = float(start_ofs_f)

        if end_ofs_f is not None:
            out_kwargs["to"] = float(end_ofs_f)

        video = ffmpeg.input(f"{base_path_file}{tmp_video_ext}", r=fps)
        audio = ffmpeg.input(f"{base_path_file}{tmp_audio_ext}", f="alaw", ar=AUDIO_SPS, ac=1)

        out_file = f"{base_path_file}.{container}"

        out = (
            ffmpeg
            .output(video, audio, out_file, vcodec=v_codec, acodec=a_codec, **out_kwargs)
            .global_args("-hide_banner", "-loglevel", loglevel)
        )

        try:
            ffmpeg.run(out, overwrite_output=True)

            in_mb = os.path.getsize(file) / 1024 / 1024
            out_mb = os.path.getsize(out_file) / 1024 / 1024
            res = (
                f"File: {file} ({in_mb:.2f} MB) -> {container}(v:{v_codec},a:{a_codec}) ({out_mb:.2f} MB)\n"
                f" {res}"
            )

            convert_result = True

        except ffmpeg.Error as e:
            # res = e.stderr.decode(errors="ignore") if e.stderr else str(e)
            res = e.stderr.decode() if e.stderr else str(e)
            res = res.splitlines()[-1] if res else "FFmpeg error"

    for ext in tmp_extensions:
        path = base_path_file + ext
        if os.path.exists(path):
            os.remove(path)
            None

    return convert_result, res

# ---------------------------------------------------------------------------
def parse_range(rng):
    if rng is None:
        return None, None

    if ':' not in rng:
        raise argparse.ArgumentTypeError(f"Invalid range format: {rng}")

    start, end = rng.split(':', 1)

    start = start.strip()
    end = end.strip()

    def to_float_or_none(v, name):
        if v == "":
            return None
        try:
            return float(v)
        except ValueError:
            raise argparse.ArgumentTypeError(f"Invalid {name} value in range: {v}")

    return to_float_or_none(start, "start"), to_float_or_none(end, "end")

# ---------------------------------------------------------------------------
def expand_inputs(inputs):
    files = []

    for inp in inputs:
        if any(c in inp for c in "*?[]"):
            files.extend([f for f in glob(inp) if Path(f).is_file()])
        else:
            p = Path(inp)
            if p.is_file():
                files.append(str(p))

    return files

# ---------------------------------------------------------------------------
def build_parser():
    parser = argparse.ArgumentParser(
        add_help=False,
        formatter_class=argparse.RawTextHelpFormatter,
        usage=(
            f"{Path(argv[0]).name} [options] <file|mask|list>\n\n"
            f"Default action: convert all .h264 and .h265 files in current directory into .{DEFAULT_CONTAINER}\n"
        ),
        epilog=(
            f"Xmeye h26x video converter v{VERSION}\n"
            f"Author: {AUTHOR}\n"
            f"{URL}\n"
        ),
    )

    parser.add_argument(
        "-h", "--help", "-?",
        action="store_true",
        help="Show help message and exit",
    )

    parser.add_argument(
        "-c",
        dest="container",
        default=DEFAULT_CONTAINER,
        metavar="CONTAINER",
        help=(
            f"Output container format. Default: {DEFAULT_CONTAINER}. "
            "Recommended: avi, m4v, mkv, mov, mp4, ts"
        ),
    )

    parser.add_argument(
        "-v",
        dest="v_codec",
        default=DEFAULT_V_CODEC,
        metavar="V_CODEC",
        help=(
            f"Video codec. Default: {DEFAULT_V_CODEC}. "
            "Recommended: av1, copy, libx264, libx265, mjpeg, mpeg4, prores, vp9"
        ),
    )

    default_annexb = next(
        (
            k for k, v in use_annexb.items()
            if v == DEFAULT_CONTAINER_PARAMS[DEFAULT_CONTAINER]["avcc_annex"]
        ),
        None
    )

    parser.add_argument(
        "-va",
        choices=["annexb", "avcc"],
        default=None,
        help=(
            "Video format: annexb or avcc. "
            f"Default depends on container ({default_annexb} for {DEFAULT_CONTAINER})"
        ),
    )

    parser.add_argument(
        "-a",
        dest="a_codec",
        default=DEFAULT_A_CODEC,
        metavar="A_CODEC",
        help=(
            f"Audio codec. Default: {DEFAULT_A_CODEC}. "
            "Recommended: aac, ac3, alac, copy, flac, mp2, mp3, opus, pcm_alaw, pcm_s16le"
        ),
    )

    parser.add_argument(
        "-r",
        dest="range",
        default=None,
        metavar="START:END",
        help=(
            "Time range in seconds (Python-style slicing). "
            "Examples: 10:100, :50, -30:\n"
            "WARNING: Slicing is aligned to keyframes"
        ),
    )

    parser.add_argument(
        "-fr",
        dest="range_fine",
        default=None,
        metavar="START:END",
        help=(
            "Fine time range in seconds. "
            "Examples: 12.5:33.3, 10:, :10\n"
            "WARNING: Requires a recode video. Slicing correctly works only when you select correct video codec"
        ),
    )

    parser.add_argument(
        "-l",
        choices=FFMPEG_LOG_LEVELS,
        dest="loglevel",
        default=DEFAULT_FFMPEG_LOG_LEVEL,
        metavar="LOGLEVEL",
        help=(
            f"FFmpeg log level. Default: {DEFAULT_FFMPEG_LOG_LEVEL}\n"
            f"Possible values: {{{",".join(FFMPEG_LOG_LEVELS)}}}"
        ),
    )

    parser.add_argument(
        "inputs",
        nargs="*",
        metavar="file|mask|list",
        help="Input files, list, or mask pattern (Example: *.h264, *.h265 or *.h26?)",
    )

    return parser

# ---------------------------------------------------------------------------
if __name__ == '__main__':
    parser = build_parser()
    args = parser.parse_args()

    if args.help:
        parser.print_help()
        exit(0)

    if args.range and ':' in args.range:
        start_ofs, end_ofs = parse_range(args.range)
    else:
        start_ofs = end_ofs = None

    if args.range_fine and ':' in args.range_fine:
        start_ofs_f, end_ofs_f = parse_range(args.range_fine)
    else:
        start_ofs_f = end_ofs_f = None

    inputs = args.inputs

    if not inputs:
        files = [f for p in ("*.h264", "*.h265") for f in Path(".").glob(p) if f.is_file()]
    else:
        inputs = ["*" if i == "*.*" else i for i in inputs]
        files = expand_inputs(inputs)

    if not files:
        print("No input files found")
        exit(1)

    print(f"Processing {len(files)} file(s)...")

    for f in files:
        ok, res = parse_and_convert_file(
            str(Path(f)),
            container=args.container,
            v_codec=args.v_codec,
            a_codec=args.a_codec,
            start_ofs=start_ofs,
            end_ofs=end_ofs,
            start_ofs_f=start_ofs_f,
            end_ofs_f=end_ofs_f,
            use_annexb=use_annexb[args.va],
            loglevel=args.loglevel
        )

        if not ok:
            print(f"File {f}: Invalid or unsupported Xmeye stream. Error: {res}")
        else:
            print(res)

# ---------------------------------------------------------------------------
