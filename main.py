# Live Acoustic Camera: main.py rebuilt with
#   - the callback audio input from AsioRecord.py           -> AudioInput.py
#
#   sound card ──audio──► [audio queue] ──► class AudioAnalysis (side thread):
#   (callback)                                 AGC + detector     -> AudioAnalysis.py
#                                                          │
#   visualisation ◄────── [result queue] ◄── result ───────┘
#   (main thread: camera + heat map)                                -> Visualisation.py
#
# The modules used by main.py (AutomaticGainControl, ParticleFiltering, SRP, Constants)
# are used unchanged.
import queue

import cv2
import sounddevice as sd

import Constants
from AudioInput import AudioInput
from AudioAnalysis import AudioAnalysis
import Visualisation

# -----------------------------------------------------------------------------
# HARDWARE CONFIGURATION
# -----------------------------------------------------------------------------
UMA16_DEVICE_INDEX = None  # Line (MCHStreamer Multi-channels), Windows WASAPI
NUM_CHANNELS = 16
CAMERA_INDEX = 0

# -----------------------------------------------------------------------------
# ACOUSTIC GRID & PROCESSING SETTINGS
# -----------------------------------------------------------------------------
BLOCK_SIZE = 1024       # Samples per audio block
BLOCKS_PER_FRAME = 2    # Newest detector results summed per picture (main.py: BLOCK_SIZE * 2)
AUDIO_QUEUE_SIZE = 2    # Max blocks waiting for the side thread; the oldest is dropped when full
BLEND_ALPHA = 0.75      # Video transparency

# -----------------------------------------------------------------------------
# HELPER FUNCTIONS (from main.py)
# -----------------------------------------------------------------------------
def find_uma16_device():
    """Find and verify the UMA-16 audio device."""
    global UMA16_DEVICE_INDEX

    devices = sd.query_devices()

    if UMA16_DEVICE_INDEX is None:
        # Search for a device with NUM_CHANNELS input channels
        print(f"\nSearching for a device with {NUM_CHANNELS} input channels...")
        for idx, dev in enumerate(devices):
            if dev['max_input_channels'] >= NUM_CHANNELS:
                print(f"Found suitable device at index {idx}:")
                print(f"  Name: {dev['name']}")
                print(f"  Channels: {dev['max_input_channels']} in")
                print(f"  Host API: {sd.query_hostapis(dev['hostapi'])['name']}")
                print(f"  Default sample rate: {dev['default_samplerate']} Hz")
                UMA16_DEVICE_INDEX = idx
                return True
        print(f"⚠️  No device with {NUM_CHANNELS} input channels found!")
        return False
    else:
        print(f"\nUsing audio device {UMA16_DEVICE_INDEX}:")
        if UMA16_DEVICE_INDEX < len(devices):
            dev = devices[UMA16_DEVICE_INDEX]
            print(f"  Name: {dev['name']}")
            print(f"  Channels: {dev['max_input_channels']} in")
            print(f"  Host API: {sd.query_hostapis(dev['hostapi'])['name']}")

            if dev['max_input_channels'] < NUM_CHANNELS:
                print(f"\n⚠️  WARNING: Device only has {dev['max_input_channels']} input channels!")
                return False
            return True
        else:
            print(f"⚠️  Device {UMA16_DEVICE_INDEX} not found!")
            return False

def find_camera():
    """Find and verify the camera."""
    print(f"\nUsing camera {CAMERA_INDEX}")
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if cap.isOpened():
        ret, frame = cap.read()
        if ret:
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"  Resolution: {width}x{height}")
        cap.release()
        return True
    else:
        print(f"⚠️  Camera {CAMERA_INDEX} not found!")
        return False

def take_new_results(result_queue, recent_results):
    """Move every finished result from the result queue into recent_results (never waits).
    Keeps only the newest BLOCKS_PER_FRAME results. Returns True if new results arrived."""
    new_results = False
    while True:
        try:
            recent_results.append(result_queue.get_nowait())
            new_results = True
        except queue.Empty:
            break
    del recent_results[:-BLOCKS_PER_FRAME]
    return new_results

# -----------------------------------------------------------------------------
# LIVE CAPTURE & PROCESSING LOOP (main thread: camera + visualisation)
# -----------------------------------------------------------------------------
def main():
    # Verify audio device and camera
    if not find_uma16_device():
        return
    if not find_camera():
        return

    # Open camera
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print(f"Error: Could not open camera {CAMERA_INDEX}.")
        return

    print("\nStarting live acoustic camera (callback audio + side thread analysis)...")
    print(f"Microphone array: {NUM_CHANNELS} channels at {Constants.SAMPLE_RATE} Hz")
    print(f"Block size: {BLOCK_SIZE} samples")
    print("Press 'q' to quit\n")

    # Audio queue (filled by the callback) and result queue (filled by the side thread)
    audio_input = AudioInput(UMA16_DEVICE_INDEX, NUM_CHANNELS, Constants.SAMPLE_RATE,
                             BLOCK_SIZE, AUDIO_QUEUE_SIZE)
    result_queue = queue.Queue()
    analysis = AudioAnalysis(audio_input.queue, result_queue)
    analysis.start()
    audio_input.start()

    recent_results = []     # newest BLOCKS_PER_FRAME detector results
    heatmap_color = None
    max_db = 0.0
    frame_count = 0
    fps_counter = Visualisation.FpsCounter()
    try:
        while True:
            if analysis.error is not None or not analysis.is_running():
                break

            # Get camera frame
            ret, frame = cap.read()
            if not ret:
                print("Camera read failed")
                break

            # Heat map from the newest results, recomputed only when new results arrived
            if take_new_results(result_queue, recent_results):
                heatmap_color, max_db = Visualisation.create_heatmap(
                    recent_results, frame.shape[1], frame.shape[0])

            # Blend with camera frame and add overlay text
            blended_frame = Visualisation.blend(frame, heatmap_color, BLEND_ALPHA)
            fps = fps_counter.update()
            Visualisation.draw_text(blended_frame, [
                ("Simple Acoustic Camera", 40, 0.8),
                (f"Max: {max_db:.1f} dB SPL", 75, 0.7),
                (f"Block size: {BLOCK_SIZE}", 105, 0.6),
                (f"FPS: {fps:.1f}", 135, 0.6),
            ])

            # Display result
            cv2.imshow('Simple Live Acoustic Camera (UMA-16)', blended_frame)
            frame_count += 1

            # Check for quit key
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    except KeyboardInterrupt:
        print("\nInterrupted by user")
    finally:
        audio_input.stop()
        analysis.stop()
        cap.release()
        cv2.destroyAllWindows()
        if analysis.error is not None:
            print(f"\nAudio analysis stopped with an error: {analysis.error!r}")
        print(f"\nAcoustic camera stopped after {frame_count} frames")
        print(f"Audio blocks received: {audio_input.blocks_received}, dropped: {audio_input.blocks_dropped}")

if __name__ == '__main__':
    main()
