"""Run USB shell calls outside the GUI so a non-responsive Windows driver can be stopped."""

import multiprocessing as mp
import queue, time


def run_scan(mode, root, stop, progress):
    import iphone

    iphone.stop = stop
    iphone.events = progress
    try:
        iphone.run(mode, root)
    finally:
        progress.put(None)


def supervise(app, mode, root):
    ctx = mp.get_context("spawn")
    progress = ctx.Queue()
    stop = ctx.Event()
    child = ctx.Process(target=run_scan, args=(mode, root, stop, progress))
    child.start()
    cancelled = None
    last = time.monotonic()
    warned = False
    counters = [0] * 4
    try:
        while True:
            if app.stop.is_set():
                stop.set()
                if cancelled is None:
                    cancelled = time.monotonic()
                if time.monotonic() - cancelled > 15:
                    child.terminate()
                    app.events.put(
                        (
                            "USB işlemi durduruldu",
                            "Yanıt alınamadı. Kabloyu yeniden takın. Doğrulanmış dosyalar korunur.",
                            counters,
                        )
                    )
                    break
            try:
                msg = progress.get(timeout=0.25)
            except queue.Empty:
                if not child.is_alive():
                    app.events.put(
                        (
                            "USB işlemi kesildi",
                            "Bağlantıyı kontrol edip tekrar deneyin.",
                            counters,
                        )
                    )
                    break
                if not warned and time.monotonic() - last > 150:
                    warned = True
                    app.events.put(
                        (
                            "USB yanıtı bekleniyor",
                            "Büyük dosyalar sürebilir. Gerekirse durdurup yeniden bağlayın.",
                            counters,
                        )
                    )
                continue
            if msg is None:
                break
            last = time.monotonic()
            warned = False
            counters = msg[2]
            app.events.put(msg)
    finally:
        child.join(5)
        if child.is_alive():
            child.terminate()
            child.join(5)
        progress.close()
