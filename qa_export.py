from pathlib import Path
import tempfile, os, zipfile

with tempfile.TemporaryDirectory() as temp:
    r = Path(temp)
    import sys

    if "config" in sys.modules or __name__ != "__main__":
        raise RuntimeError("Run qa_export.py in a dedicated Python process")
    os.environ["LOCALAPPDATA"] = temp
    import config

    if not config.DATA.is_relative_to(r):
        raise RuntimeError("Refusing non-test configuration")

    dest = r / "dest"
    dest.mkdir()
    config.configure(dest, "0" * 64, False)
    import iphone

    a = r / "export.zip"
    with zipfile.ZipFile(a, "w") as z:
        for n, b in [
            ("x/i.jpg", b"abc"),
            ("y/i.jpg", b"def"),
            ("x/j.jpg", b"abc"),
            ("v.mov", b"video"),
            ("docs/abc.txt", b"data"),
        ]:
            z.writestr(n, b)

    def go():
        iphone.run(("export", [a]))
        result = list(iphone.events.queue)[-1]
        print(result[-1])
        return result[-1]

    assert go() == [3, 1, 1, 0]
    assert go() == [0, 0, 5, 0]
    assert len(list((dest / "Resimler").iterdir())) == 2
    assert (dest / "Apple Verileri/export/docs/abc.txt").read_bytes() == b"data"
    with zipfile.ZipFile(a, "w") as z:
        z.writestr("../unsafe.jpg", b"bad")
        z.writestr("/unsafe.jpg", b"bad")
        z.writestr("C:/unsafe.jpg", b"bad")
    assert go() == [0, 0, 0, 3]
    assert not list(dest.rglob("*.part"))
    print("OK")

