import unittest
from main import scan_readable_frames, ClockReader
import cv2

class Capture:
    def __init__(self, reported, times, fps=30):
        self.reported, self.times, self.fps, self.position = reported, times, fps, 0
    def get(self, key):
        if key == cv2.CAP_PROP_FRAME_COUNT: return self.reported
        if key == cv2.CAP_PROP_FPS: return self.fps
        if key == cv2.CAP_PROP_POS_MSEC: return self.times[self.position-1] if self.position else 0
    def set(self, key, value): self.position = int(value); return True
    def read(self):
        if self.position == len(self.times): return False, None
        self.position += 1
        return True, object()

class ReadableDurationTests(unittest.TestCase):
    def test_missing_final_container_sample_uses_last_real_timestamp(self):
        cap = Capture(2078, [i*1000/30 for i in range(2077)])
        count, end = scan_readable_frames(cap)
        self.assertEqual(count, 2077)
        self.assertAlmostEqual(end, 69200)
        self.assertEqual(cap.position, 0)
    def test_four_missing_tail_samples_at_phone_frame_rate(self):
        cap = Capture(908, [i*1000/15 for i in range(904)], fps=15)
        count, end = scan_readable_frames(cap)
        self.assertEqual(count, 904)
        self.assertAlmostEqual(end, 60200)
        self.assertEqual(cap.position, 0)
    def test_variable_timestamps_are_preserved(self):
        self.assertEqual(scan_readable_frames(Capture(4, [0, 29, 76, 108])), (4, 108))
    def test_empty_and_substantially_truncated_sources_fail(self):
        for cap in [Capture(0, []), Capture(1000, [0, 33, 66])]:
            with self.assertRaises(RuntimeError): scan_readable_frames(cap)
    def test_bad_clock_and_fps_fail(self):
        with self.assertRaises(RuntimeError): scan_readable_frames(Capture(3, [0, 33, 20]))
        with self.assertRaises(ValueError): scan_readable_frames(Capture(1, [0], fps=0))
    def test_reader_reports_empty_source(self):
        with self.assertRaises(RuntimeError): ClockReader(Capture(0, []))

if __name__ == '__main__': unittest.main()
