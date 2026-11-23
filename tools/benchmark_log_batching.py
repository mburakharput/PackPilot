"""Measure batching overhead only; NOT a MediaSist / Qt end-to-end benchmark."""
import argparse
import time
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worker_output_batch import LineBatcher


def measure(count=100000):
    single = []
    start = time.perf_counter()
    for i in range(count):
        single.append(f'tests/test_media.py::test_{i} PASSED')
    baseline = time.perf_counter() - start
    events = []
    start = time.perf_counter()
    batcher = LineBatcher(events.append, max_lines=64, max_delay=.075)
    for value in single:
        batcher.add(value)
    batcher.flush()
    elapsed = time.perf_counter() - start
    if [item for group in events for item in group] != single:
        raise AssertionError('Batching lost or reordered output')
    print(f'lines={count}; Qt events without batching={count}; with batching={len(events)}')
    print(f'input_generation_s={baseline:.4f}; batching_cpu_s={elapsed:.4f}')
    print('This is a transport microbenchmark, NOT an application speedup estimate.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--lines', type=int, default=100000)
    args = parser.parse_args()
    if not 1 <= args.lines <= 500000:
        parser.error('--lines must be 1..500000')
    measure(args.lines)
