# Audio input with callback (principle from AsioRecord.py)
#
# The sound card calls the callback in the background for every block of
# block_size samples. The callback only hands the block to the audio queue,
# so it returns at once. If the queue is full (the analysis side thread is
# busy), the oldest block is dropped so the picture stays up to date.
import queue

import numpy as np
import sounddevice as sd


class AudioInput:

    def __init__(self, device, num_channels, sample_rate, block_size, queue_size):
        self.device = device
        self.num_channels = num_channels
        self.sample_rate = sample_rate
        self.block_size = block_size
        self.queue = queue.Queue(maxsize=queue_size)   # audio queue: blocks for the side thread
        self.blocks_received = 0
        self.blocks_dropped = 0
        self._stream = None

    def callback(self, indata, frames, time_info, status):
        """Called by the sound card for every block (as in AsioRecord.py)."""
        if status:
            print(f"Status: {status}")
        block = np.array(indata)          # copy: sounddevice reuses indata after we return
        try:
            self.queue.put_nowait(block)
        except queue.Full:
            # Side thread is busy: drop the oldest block, keep the newest
            try:
                self.queue.get_nowait()
                self.queue.put_nowait(block)
            except (queue.Empty, queue.Full):
                pass
            self.blocks_dropped += 1
        self.blocks_received += 1


    def start(self):
        """Open the sound card and start recording (as in AsioRecord.OpenDeviceAndRecordAudioWithCallback)."""
        self._stream = sd.InputStream(device=self.device, callback=self.callback,
                                      channels=self.num_channels,
                                      samplerate=self.sample_rate, blocksize=self.block_size)
        self._stream.start()

    def stop(self):
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
