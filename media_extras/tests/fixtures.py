"""Dossier « Stream » de test pour le module media (généré, jamais la production).

    python3 fixtures.py <dossier>     crée <dossier>/Stream et affiche son chemin

PDF de test : chaque page est divisée en 4 quarts de couleurs connues ; le quart
haut-gauche a une couleur propre à la page. Les tests du navigateur identifient la
page, le zoom et le déplacement en lisant la couleur des pixels.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PAGE_TL = [(220, 30, 30), (30, 160, 220), (200, 30, 200)]   # haut-gauche : pages 1, 2, 3
TR, BL, BR = (30, 200, 60), (40, 40, 220), (240, 220, 30)
UNC = "\\\\10.1.1.94\\Stream\\{s}\\medias\\{f}"


def make_pdf(path: Path, pages, size=(600, 800)) -> None:
    """PDF minimal non compressé : pages w x h points, 4 quarts colorés."""
    w, h = size
    objs = []
    kids = []
    for i, tl in enumerate(pages):
        def rect(c, x, y, rw, rh):
            return f"{c[0]/255:.3f} {c[1]/255:.3f} {c[2]/255:.3f} rg {x} {y} {rw} {rh} re f\n"
        # origine PDF en bas à gauche
        content = (rect(tl, 0, h / 2, w / 2, h / 2) + rect(TR, w / 2, h / 2, w / 2, h / 2)
                   + rect(BL, 0, 0, w / 2, h / 2) + rect(BR, w / 2, 0, w / 2, h / 2)).encode()
        objs.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
        cid = len(objs) + 2
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /Contents {cid} 0 R >>".encode())
        kids.append(len(objs) + 2)
    allobjs = [b"<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(pages)} >>".encode()] + objs
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for n, o in enumerate(allobjs, 1):
        offs.append(len(out))
        out += f"{n} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(allobjs)+1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(allobjs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


def make_image(path: Path, size, fmt) -> None:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(im)
    w, h = size
    d.rectangle([0, 0, w // 2 - 1, h // 2 - 1], fill=(220, 30, 30))
    d.rectangle([w // 2, 0, w - 1, h // 2 - 1], fill=TR)
    d.rectangle([0, h // 2, w // 2 - 1, h - 1], fill=BL)
    d.rectangle([w // 2, h // 2, w - 1, h - 1], fill=BR)
    im.save(path, fmt)


def make_video(path: Path) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "color=c=0x1e9b3c:s=640x360:r=25:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                        "-c:v", "libvpx", "-b:v", "300k", "-c:a", "libvorbis", "-shortest", str(path)],
                       capture_output=True)
    return r.returncode == 0 and path.is_file()


def media_entry(stream, f, name, legend="", page=1, focus=(0, 0, 0, 0)):
    return {"name": name, "path": UNC.format(s=stream, f=f), "legend": legend, "page": page,
            "focus_top": list(focus)}


def view():
    boxes = [{"box": i, "on_air": i == 1, "source": "3", "size": 1, "x": 0, "y": 0, "crop_enable": False,
              "crop_top": 0, "crop_bottom": 0, "crop_left": 0, "crop_right": 0} for i in range(1, 5)]
    return {"transition_rate_ms": 500, "transition_easing": "Linear", "boxes": boxes}


def phase(media, scenes_media):
    return {"template": "run_1people_1media", "intv1": {"name": "momo", "bgccolor": "336699", "box": 1},
            "media": media,
            "scenes": [{"name": f"scène {i+1}", "view": "intv1_media", "media": m, "theme": "red", "prompteur": ""}
                       for i, m in enumerate(scenes_media)],
            "views": {"intv1_only": view(), "intv1_media": view()}, "themes": ["red"]}


SPECIAL = "Mon fichier (été) #1 & co+%.pdf"


def build(base: Path) -> Path:
    root = base / "Stream"
    if root.exists():
        shutil.rmtree(root)
    m1 = root / "stream1" / "medias"
    m2 = root / "stream2" / "medias"
    for d in (m1, m2, root / "stream1/phases/p01", root / "stream1/phases/p02", root / "stream2/phases/p01"):
        d.mkdir(parents=True)
    make_pdf(m1 / "doc.pdf", PAGE_TL)
    make_pdf(m1 / SPECIAL, [PAGE_TL[2]])
    make_pdf(m1 / "zz_manuel.pdf", [PAGE_TL[i % 3] for i in range(1500)])   # gros document (1500 pages)
    make_image(m1 / "photo.png", (1600, 900), "PNG")
    make_image(m1 / "portrait.jpg", (600, 1200), "JPEG")
    make_image(m1 / "image.webp", (800, 800), "WEBP")
    has_video = make_video(m1 / "clip.webm")
    (m1 / "notes.txt").write_text("texte\n", encoding="utf-8")
    (m1 / "ancien.avi").write_bytes(b"RIFF....AVI ")
    (m1 / "big.mp4").write_bytes(b"")          # remplacé par un gros fichier creux dans les tests
    make_image(m2 / "autre.png", (400, 300), "PNG")
    # hors des dossiers medias : ne doit jamais être servi
    (root / "secret.pdf").write_bytes(b"%PDF-1.4 secret")
    make_pdf(root / "stream1" / "phases" / "p01" / "cache.pdf", PAGE_TL)
    os.symlink("../../secret.pdf", m1 / "lien.pdf")

    p01 = phase([media_entry("stream1", "doc.pdf", "doc", "Document de test", page=2, focus=(0, 0, 300, 400)),
                 media_entry("stream1", "photo.png", "photo", "Une photo"),
                 media_entry("stream1", "clip.webm", "clip", "Une vidéo"),
                 media_entry("stream1", SPECIAL, "special", "Nom spécial")],
                ["doc", "photo", "clip"])
    p02 = phase([media_entry("stream1", "portrait.jpg", "portrait", "Portrait")], ["portrait"])
    s2 = phase([media_entry("stream2", "autre.png", "autre", "Autre stream")], ["autre"])
    for path, data in ((root / "stream1/phases/p01/phase_1.json", p01), (root / "stream1/phases/p02/phase_2.json", p02),
                       (root / "stream2/phases/p01/phase_1.json", s2)):
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "state.json").write_text('{"current_stream":"stream1"}')
    (root / "stream1/state.json").write_text('{"current_phase":"p01"}')
    (root / "stream1/state_media.json").write_text('{"current_media":"doc.pdf"}')
    (root / "stream2/state.json").write_text('{"current_phase":"p01"}')
    (root / "stream2/state_media.json").write_text('{"current_media":"autre.png"}')
    (root / ".has_video").write_text("1" if has_video else "0")
    return root


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve()))
