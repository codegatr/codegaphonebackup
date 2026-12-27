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
    disconnected = None

    def failed(title, reason):
        from config import DATA, ensure_target
        from vault import log

        status = (title, reason, counters.copy())
        app.events.put(status)
        try:
            (DATA / "durum.txt").write_text(
                time.strftime("%H:%M:%S ") + title + " " + str(counters),
                encoding="utf8",
            )
            ensure_target(root)
            log(root, mode, status)
        except OSError:
            pass

    try:
        while True:
            if app.stop.is_set():
                stop.set()
                if cancelled is None:
                    cancelled = time.monotonic()
                if time.monotonic() - cancelled > 15:
                    child.terminate()
                    failed(
                        "USB işlemi durduruldu",
                        "Yanıt alınamadı. Doğrulanmış dosyalar korunur.",
                    )
                    break
            try:
                msg = progress.get(timeout=0.25)
            except queue.Empty:
                if not child.is_alive():
                    failed(
                        "USB işlemi kesildi", "Bağlantıyı kontrol edip tekrar deneyin."
                    )
                    break
                if not cancelled and time.monotonic() - last > 20:
                    try:
                        from device import active

                        disconnected = (
                            None
                            if active.paired()
                            else (disconnected or time.monotonic())
                        )
                    except OSError:
                        disconnected = None
                    if disconnected and time.monotonic() - disconnected > 10:
                        stop.set()
                        child.join(8)
                        if child.is_alive():
                            child.terminate()
                        failed(
                            "Bağlantı kesildi",
                            "Telefon yeniden bağlandığında doğrulanan dosyalar atlanır.",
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
            disconnected = None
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
