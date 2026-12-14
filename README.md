[README.md](https://github.com/user-attachments/files/36341009/README.md)
# Real-Time Acoustic Camera Pipeline (miniDSP UMA-16)

Bachelor's thesis work: *Implementation of a lightweight Python interface for a microphone array*
Technische Hochschule Würzburg-Schweinfurt (THWS), Mechatronics (B.Eng.), 2026/27

An acoustic camera shows where sound is coming from by laying a heat map over a live camera picture.
This repository contains my restructured real-time pipeline for a 16-channel **miniDSP UMA-16** microphone array and a USB camera.
The goal was to make the existing lab application fast enough for live use **without making the code harder to understand**.

**Result:** frame rate raised from about **2 FPS to about 30 FPS** on the lab PC.

---

## The problem

The original application did everything in a single loop: record audio, run the sound-source detector, draw the heat map and show the camera picture, one step after another.
The detector (SRP / particle filter) is the slowest step, so the camera picture could only update as fast as the audio analysis finished. The result was about 2 frames per second.

I profiled the code with `cProfile` to find where the time went, then split the work so that the slow steps no longer block the picture.

## My solution: three parallel stages connected by queues

```
 sound card ──audio──► [audio queue] ──► AudioAnalysis (side thread)
 (callback)                                AGC + detector
                                                │
 visualisation ◄──── [result queue] ◄── result ─┘
 (main thread: camera + heat map)
```

| Stage | File | What it does |
|---|---|---|
| Audio input | `AudioInput.py` | The sound card calls a callback for every audio block. The callback only puts the block into the audio queue and returns immediately. If the analysis is busy and the queue is full, the **oldest block is dropped**, so the picture always shows current sound instead of falling behind. |
| Audio analysis | `AudioAnalysis.py` | Runs in its own thread: takes blocks from the audio queue, applies automatic gain control and the detector (particle filter or SRP), checks the output (non-negative, sums to 1) and puts the result into the result queue. Errors are stored and reported by the main thread instead of silently killing the thread. |
| Visualisation | `Visualisation.py` | Turns detector results into a dB-scaled heat map, blends it with the camera frame, draws overlay text and computes a smoothed FPS value. |
| Main loop | `main.py` | Finds the audio device and camera, starts the stages, and shows the picture. The heat map is **only recomputed when new results arrive**; between results the camera keeps updating at full speed. |

### Design decisions

- **Callback instead of blocking reads:** recording never waits for the analysis, and the analysis never waits for the camera.
- **Small queues that drop old data:** for a live display, a fresh but incomplete result is better than a complete but outdated one. The number of received and dropped blocks is printed at the end, so the effect can be measured.
- **No change to the signal processing:** the detector and gain control modules are used unchanged. The speed-up comes from the program structure, not from changing the algorithm, so results stay comparable with the original version.
- **Readable code first:** each stage has one job and its own file, and the main loop reads top to bottom.

---

## Files in this repository (written by me)

- `main.py`: live acoustic camera, main thread (camera + display)
- `AudioInput.py`: callback-based audio input with audio queue
- `AudioAnalysis.py`: side thread for gain control and detection
- `Visualisation.py`: heat map, blending, overlay text and FPS counter

## Not included

This pipeline builds on signal processing modules that were provided by my thesis supervisor's lab and are **not my work**, so they are not published here:
`AutomaticGainControl.py`, `ParticleFiltering.py`, `SRP.py`, `Constants.py` (and their dependencies).
Without them the code shows the structure but will not run on its own.

## Requirements

- Python 3.12
- `numpy`, `opencv-python`, `sounddevice`
- miniDSP UMA-16 microphone array and a USB camera
- the lab modules listed above

## Usage

```bash
python main.py
```

Press `q` to quit. Settings such as `BLOCK_SIZE`, `BLOCKS_PER_FRAME`, `AUDIO_QUEUE_SIZE` and `BLEND_ALPHA` are at the top of `main.py`.
