"""Close the owned lab before asking this Streamlit process to exit normally."""

import signal
import threading


_lock = threading.Lock()
_scheduled = False


def request_server_shutdown(controller, *, timer_factory=None, signal_fn=None):
    global _scheduled
    with _lock:
        if _scheduled:
            return "대시보드를 종료하고 있습니다. 잠시 후 이 탭을 닫아 주세요."
        controller.stop_all()
        signal_fn = signal_fn or signal.raise_signal
        timer_factory = timer_factory or threading.Timer
        timer = timer_factory(0.75, lambda: signal_fn(signal.SIGINT))
        timer.daemon = True
        timer.start()
        _scheduled = True
        return "실습을 종료했습니다. 대시보드도 종료됩니다. 이 탭을 닫아 주세요."
