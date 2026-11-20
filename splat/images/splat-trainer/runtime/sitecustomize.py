import concurrent.futures
import os


class BoundedPool(concurrent.futures.ThreadPoolExecutor):
    def __init__(self, max_workers=None, *a, **kw):
        super().__init__(
            min(max_workers or 8, int(os.environ.get("OMP_NUM_THREADS", "8"))), *a, **kw
        )


setattr(concurrent.futures, "ThreadPoolExecutor", BoundedPool)


def configure_opencv_threads():
    import cv2

    cv2.setNumThreads(1)


configure_opencv_threads()
