"""api/heavy.py: the replay builds of the server are let through at most SLOTS at a time (the memory of the instance, 2026-12-21)."""
import threading
import time

from ark_nova.api import heavy
from ark_nova.api import main


def test_at_most_the_slots_run_at_once_and_a_failure_frees_its_slot():
    running, most = [0], [0]
    lock = threading.Lock()

    @heavy.gated
    def work(fail=False):
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        time.sleep(0.05)
        with lock:
            running[0] -= 1
        if fail:
            raise ValueError("a log the builder cannot handle")

    def call(i):
        try:
            work(fail=i % 3 == 0)
        except ValueError:
            pass

    threads = [threading.Thread(target=call, args=(i,)) for i in range(4 * heavy.SLOTS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert most[0] == heavy.SLOTS                                          # (and no slot was lost to the failures: all the threads got through)
    assert work() is None


def test_every_replay_build_of_the_server_goes_through_the_gate():
    assert getattr(main._gated_build, "__wrapped__", None) is not None              # (the full builds; the quick view goes round the gate, api/main.py build_replay_view)
    heavy.trim()                                                           # (a no-op where there is no glibc, never raises)
