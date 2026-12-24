"""Uso único: cola o clipe final nos vídeos da fila que foram montados sem ele."""
import pathlib
import tempfile

import video
from comum import Drive

d = Drive()
feitos = 0
for f in d.listar("fila"):
    p = f.get("appProperties") or {}
    if p.get("outro") == "1" or p.get("estado") == "publicando":
        continue
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        d.baixar(f["id"], t / "a.mp4")
        video.anexar_outro(t / "a.mp4", t / "b.mp4")
        d.substituir(f["id"], t / "b.mp4", outro="1")
    feitos += 1
    print(f"clipe colado: {f['name']}")
print(f"{feitos} vídeo(s) corrigido(s).")
