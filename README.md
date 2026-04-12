# Xmeye DVR Utilities

Low-level utilities for working with Xmeye DVR video streams.

This project focuses on parsing proprietary Xmeye `.h264` streams and converting them into standard multimedia formats.

---

## 📦 Tools

### `xmeye_h264_converter.py`

Convert raw Xmeye `.h264` streams into standard containers using FFmpeg.

---

## ✨ Features

- Parse proprietary Xmeye stream format
- Extract:
  - H.264 video (AVC)
  - H.265 video (HEVC)
  - G.711 A-law audio (8 kHz mono)
- The script correctly parses both formats and passes the video stream to FFmpeg without re-encoding (by default).
- Convert into common containers:
  - mp4, mkv, avi, mov, ts, m4v
- Select video/audio codecs
- AnnexB / AVCC handling
- Python-style time slicing
- Keyframe-aligned trimming
- Automatic FPS estimation (median-based)
- Two-pass processing (index + extraction)

---

## ⚙️ Requirements

- Python 3.8+
- FFmpeg (must be available in `PATH`)

Check FFmpeg:

```bash
ffmpeg -version
```

---

## 🚀 Usage

```bash
xmeye_h264_converter.py [options] <file|mask|list>
```

---

## 🔄 Default behavior

If no input is provided:

```bash
xmeye_h264_converter.py
```

→ All `.h264` files in current directory will be processed  
→ Output container: default (usually `mp4`)

---

## 🔧 Options

### Help

```bash
-h, --help, -?
```

Show help message and exit.

---

### Container

```bash
-c <CONTAINER>
```

Output container format.

Default:
```
mp4
```

Recommended:
```
avi, m4v, mkv, mov, mp4, ts
```

---

### Video codec

```bash
-v <V_CODEC>
```

Default:
```
copy
```

Recommended:
```
copy, libx264, libx265, mjpeg, mpeg4, prores, vp9, av1
```

---

### Audio codec

```bash
-a <A_CODEC>
```

Default:
```
aac
```

Recommended:
```
aac, ac3, copy, mp3, opus, flac, pcm_alaw, pcm_s16le, alac
```

---

### Video format mode

```bash
-va <annexb|avcc>
```

Force video bitstream format:

- `annexb` → start codes (`00 00 00 01`)
- `avcc`   → length-prefixed NAL units

Default:
- Determined by selected container

---

### Time slicing

```bash
-r <START:END>
```

Python-style slicing in seconds.

Examples:

```
10:100     → from 10s to 100s
:50        → from start to 50s
-30:       → last 30 seconds
10:        → from 10s to end
```

Notes:

- Supports float values
- Negative values are relative to end
- Cutting is aligned to **keyframes**

---

## 📁 Input formats

Supports:

- Single file
- Multiple files
- Wildcards (depends on shell)

Examples:

```bash
xmeye_h264_converter.py video.h264
xmeye_h264_converter.py *.h264
xmeye_h264_converter.py cam1.h264 cam2.h264
```

---

## ⚠️ Important notes

### Keyframes

- Data before the first keyframe is ignored
- Slicing always starts from nearest keyframe

---

### Accuracy

- Time slicing is approximate (keyframe-based)
- FPS is estimated using timestamp frames (median)

---

### Audio

- Assumed format: **G.711 A-law (8 kHz mono)**
- No auto-detection yet

---

### Memory usage

- Uses memory-mapped file (`mmap`)
- Does NOT load full file into RAM
- Suitable for large DVR files

---

## 🧠 Implementation overview

Processing pipeline:

1. **Pass 1**
   - Parse stream structure
   - Build frame index
   - Detect timestamps
   - Estimate FPS

2. **Pass 2**
   - Apply slicing
   - Align to keyframes
   - Extract selected frames
   - Write temp video/audio

3. **FFmpeg**
   - Mux streams into final container

---

## 📁 Project structure

```
xmeye-dvr-utilities/
│
├── xmeye_h264_converter.py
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
