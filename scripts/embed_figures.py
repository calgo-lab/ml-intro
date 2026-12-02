"""Embed local images into the markdown cells of notebooks as data URIs.

Run in CI before `jupyter-book build --html`, so the notebook offered for
download on the site (and the nbconvert slides) contains its figures and works
outside the repository. Never run it on the committed sources: it rewrites the
notebooks in place.

PDF figures are rendered to PNG first (needs `pymupdf`), because browsers and
Jupyter cannot show a PDF inside an <img>.

Usage: python scripts/embed_figures.py [notebook.ipynb ...]
       (no arguments: every notebook below the current directory, except _build)
"""
import base64
import json
import mimetypes
import pathlib
import re
import sys

HTML_IMG = re.compile(r"""(<img\b[^>]*?\bsrc=)(["'])([^"']+)\2""", re.IGNORECASE)
MD_IMG = re.compile(r"""(!\[[^\]]*\]\()([^)\s]+)((?:\s+"[^"]*")?\))""")
SKIP = ("http://", "https://", "data:", "attachment:", "#", "/")

_cache = {}
warnings = []


def data_uri(path):
    if path not in _cache:
        if path.suffix.lower() == ".pdf":
            import pymupdf  # only needed for PDF figures

            with pymupdf.open(path) as doc:
                payload = doc[0].get_pixmap(dpi=150).tobytes("png")
            mime = "image/png"
        else:
            payload = path.read_bytes()
            mime = mimetypes.guess_type(path.name)[0]
        _cache[path] = "data:%s;base64,%s" % (mime, base64.b64encode(payload).decode())
    return _cache[path]


def resolve(ref, nb_dir, nb_path):
    if ref.startswith(SKIP):
        return None
    path = (nb_dir / ref).resolve()
    if not path.is_file():
        warnings.append("%s: image not found: %s" % (nb_path, ref))
        return None
    mime = mimetypes.guess_type(path.name)[0] or ""
    if not (mime.startswith("image/") or path.suffix.lower() == ".pdf"):
        return None
    return data_uri(path)


def embed(nb_path):
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    nb_dir, count = nb_path.parent, 0

    def html(m):
        nonlocal count
        uri = resolve(m.group(3), nb_dir, nb_path)
        if uri is None:
            return m.group(0)
        count += 1
        return '%s"%s"' % (m.group(1), uri)

    def md(m):
        nonlocal count
        uri = resolve(m.group(2), nb_dir, nb_path)
        if uri is None:
            return m.group(0)
        count += 1
        return m.group(1) + uri + m.group(3)

    for cell in nb["cells"]:
        if cell["cell_type"] != "markdown":
            continue
        src = "".join(cell["source"])
        new = MD_IMG.sub(md, HTML_IMG.sub(html, src))
        if new != src:
            cell["source"] = new.splitlines(keepends=True)
    if count:
        nb_path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("%-40s %3d images embedded" % (nb_path, count))


if __name__ == "__main__":
    paths = [pathlib.Path(p) for p in sys.argv[1:]] or sorted(
        p for p in pathlib.Path(".").rglob("*.ipynb")
        if "_build" not in p.parts and ".ipynb_checkpoints" not in p.parts
    )
    for p in paths:
        embed(p)
    for w in warnings:
        print("WARNING:", w, file=sys.stderr)
