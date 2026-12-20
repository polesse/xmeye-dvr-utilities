# Xmeye DVR Utilities

Low-level utilities for working with Xmeye DVR video streams.

This project provides tools for parsing proprietary Xmeye `H.264`/`H.265` streams, including `PCM A-law audio`, and converting them into standard multimedia formats.

---

## 📦 Tools

### `xmeye_h26x_converter.py`

Convert raw Xmeye `H.264`/`H.265` streams (with audio) into standard containers using FFmpeg.

---

## ✨ Features

- Parse proprietary Xmeye stream format
- Extract:
  - H.264 video (AVC)
  - H.265 video (HEVC)
  - G.711 A-law audio (8 kHz mono)
- Video stream is passed to FFmpeg without re-encoding by default (`-v copy`)
- Convert into common containers:
  - mp4, mkv, avi, mov, ts, m4v
- Select video/audio codecs
- AnnexB / AVCC handling (chosen automatically per container, can be forced)
- Python-style time slicing, aligned to keyframes (`-r`)
- Fine (frame-accurate) time slicing with re-encoding (`-fr`)
- Automatic FPS estimation (median-based)
- Two-pass processing (index + extraction)
- Per-file conversion statistics
- Configurable FFmpeg log level

---

## ⚙️ Requirements

- Python 3.12+
- FFmpeg (must be available in `PATH`)
- [`ffmpeg-python`](https://pypi.org/project/ffmpeg-python/) (installed automatically via `pip` on first run if missing)

Check FFmpeg:

```bash
ffmpeg -version
```

If FFmpeg is not found, the script stops with an error:
`FFmpeg not found. Install ffmpeg and add it to PATH.`

> Note: the PyPI package `ffmpeg` is a different library. If it is installed,
> uninstall it and use `ffmpeg-python`.

---

## 🚀 Usage

`xmeye_h26x_converter.py [options] <file|mask|list>`

### Default behavior

`xmeye_h26x_converter.py`

→ converts all `.h264` and `.h265` files in the current directory  
→ output format: default container (`mp4`)  
→ output file is created next to the source with the same name and the new extension

---

## 🔧 Options

```
-h, --help, -?         Show help message

-c CONTAINER           Output container format
                       Default: mp4
                       Recommended: avi, m4v, mkv, mov, mp4, ts

-v V_CODEC             Video codec
                       Default: copy
                       Recommended: av1, copy, libx264, libx265, mjpeg, mpeg4, prores, vp9

-a A_CODEC             Audio codec
                       Default: aac
                       Recommended: aac, ac3, alac, copy, flac, mp2, mp3, opus, pcm_alaw, pcm_s16le

-va {annexb,avcc}      Force video format handling
                       Default: depends on container (avcc for mp4, m4v, mov;
                       annexb for avi, mkv, ts)

-r START:END           Time range in seconds (Python-style slicing)
                       Examples: 10:100, :50, -30:
                       WARNING: slicing is aligned to keyframes

-fr START:END          Fine time range in seconds
                       Examples: 12.5:33.3, 10:, :10
                       WARNING: requires video re-encoding. Slicing works
                       correctly only with a suitable video codec (not copy)

-l LOGLEVEL            FFmpeg log level
                       Default: error
                       Values: quiet, panic, fatal, error, warning, info,
                       verbose, debug, trace
```

---

## 📂 Input

Supports:

Single file:  
`xmeye_h26x_converter.py video.h264`

Multiple files:  
`xmeye_h26x_converter.py file1.h264 file2.h265`

Mask (quote it to prevent shell expansion):  
`xmeye_h26x_converter.py "*.h264"`  
`xmeye_h26x_converter.py "*.h26?"`

All `.h264` and `.h265` files in the current directory (default behavior):  
`xmeye_h26x_converter.py`

`*.*` is treated as `*`.

---

## ⏱ Time Slicing

### Keyframe-aligned (`-r`)

Python-like slicing semantics:

`xmeye_h26x_converter.py -r 10:100`   → from 10s to 100s  
`xmeye_h26x_converter.py -r :50`      → from start to 50s  

Details:

- Supports float values
- Negative values are relative to the end
- Start is moved back to the nearest preceding keyframe
- Works with `-v copy` (no re-encoding)

### Negative ranges

A value starting with `-` can be mistaken by `argparse` for a separate option.
Use either of these forms to pass it as the value of `-r` (the same applies to `-fr`):

| Form | Example | Meaning |
|------|---------|---------|
| With `=` | `xmeye_h26x_converter.py -r=-30:` | last 30 seconds |
| With quotes | `xmeye_h26x_converter.py -r "-30:"` | last 30 seconds |
| With `=` | `xmeye_h26x_converter.py -r=-60:-10` | from 60s before the end to 10s before the end |
| With quotes | `xmeye_h26x_converter.py -r "-60:-10"` | same as above |

### Fine (`-fr`)

`xmeye_h26x_converter.py -v libx264 -fr 12.5:33.3`

- Passed to FFmpeg as `-ss` / `-to`
- Requires re-encoding for frame-accurate result
- `end` must be greater than `start`
- Can be combined with `-r` to limit the data first

---

## 📊 Output

```
Processing 2 file(s)...
File: cam_1.h264 (1.96 MB) -> mp4(v:copy,a:aac) (1.32 MB)
 FPS:25.0, AF:1700, IF:10, PF:2039, TF:81, T(s):85.0
File: cam_2.h265 (0.80 MB) -> mp4(v:copy,a:aac) (0.67 MB)
 FPS:25.0, AF:440, IF:2, PF:449, TF:17, T(s):22.0
```

First line: source file and size → container(video codec, audio codec) and output size.

Second line (statistics):

| Field | Meaning |
|-------|---------|
| `FPS` | Estimated frame rate (median) |
| `AF` | Audio frames written |
| `IF` | Key (I) frames written |
| `PF` | Predicted (P) frames written |
| `TF` | Number of timing samples used for FPS estimation |
| `T(s)` | Stream duration in seconds |

Notation:

- `N/M` — written `N` out of `M` total (some frames were cut by `-r`)
- `-N` after `PF` / `TF` — `N` items skipped because they appear before the first keyframe
- `-N` after `T(s)` — seconds of audio skipped before the first keyframe
- With `-r`, `T(s)` is shown as `[start:end]->[real_start:real_end](length) of total`, where the real values are aligned to keyframes

On failure, an error is printed:
`File <name>: Invalid or unsupported Xmeye stream. Error: <reason>`

---

## 🧠 Implementation Details

- Two-pass streaming parser:
  - Pass 1: indexing + FPS estimation
  - Pass 2: selective extraction into temporary files (`._h26x`, `._alaw`)
- Ignores data before the first keyframe
- Uses timestamp frames for timing reconstruction
- Median FPS estimation for stability
- Handles AnnexB and AVCC
- Mux streams via **FFmpeg** into the final container
- Temporary files are removed after each file is processed

---

## ⚠️ Limitations

- Requires valid Xmeye stream structure
- `-r` cutting is approximate (keyframe-based)
- `-fr` needs a video codec other than `copy`
- Audio is assumed G.711 A-law (8 kHz, mono)
- Some container/codec combinations may not be supported by FFmpeg
- An existing output file with the same name is overwritten

---

### Memory usage

- Uses memory-mapped file (`mmap`)
- Does NOT load the source file into RAM
- Suitable for large DVR files

---

## 📁 Project structure

```
xmeye-dvr-utilities/
│
├── xmeye_h26x_converter.py
├── README.md
└── LICENSE
```

---

## 🔮 Roadmap

Planned utilities:

- Network tools for Xmeye devices
- Home assistant integration

---

## 👤 Author

Denis Victorov  
www.denisvictorov.com  
master@denisvictorov.com  

---

## 📄 License

[MIT License](https://github.com/polesse/xmeye-dvr-utilities/blob/main/LICENSE)
