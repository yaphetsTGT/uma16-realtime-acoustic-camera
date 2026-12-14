# Class with the side thread: audio analysis (whiteboard concept, IMG_8414.HEIC)
#
#   [audio queue] ──► AGC ──► detector ──► [result queue]
#
# The detector is the particle filter or SRP (both use DetectorInterface).
# Each result is a map that sums to 1.
import queue
import threading

import numpy as np

import Constants
import AutomaticGainControl
import ParticleFiltering
import SRP


class AudioAnalysis:
    """Side thread: audio queue -> AGC -> detector -> result queue (same steps as main.py)."""

    def __init__(self, audio_queue, result_queue):
        self.audio_queue = audio_queue
        self.result_queue = result_queue
        self.AAGC = AutomaticGainControl.AutomaticGainControl(alpha=0.99)  # Initialize AGC
        self.ADetector = ParticleFiltering.CParticleFilterDetector(num_particles=100)  # Initialize the particle filter
        #self.ADetector = SRP.CSRP(SamplingRate=Constants.SAMPLE_RATE)  # Initialize the SRP detector
        self.error = None
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, name="AudioAnalysis", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        self._thread.join(timeout=5.0)

    def is_running(self):
        return self._thread.is_alive()

    def _run(self):
        try:
            while not self._stop_event.is_set():
                try:
                    block = self.audio_queue.get(timeout=0.1)
                except queue.Empty:
                    continue            # no audio yet: check the stop flag again

                block = self.AAGC.process(block)
                tmp = self.ADetector.ProcessNewBlock(block)
                assert np.amin(tmp) >= 0, "SRP output contains negative values"
                assert np.isclose(np.sum(tmp), 1.0, atol=1e-6), "SRP output is not normalized to sum to 1"
                self.result_queue.put(tmp)
        except Exception as e:
            self.error = e              # reported by the main thread
