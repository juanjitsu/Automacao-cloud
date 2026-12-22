"""Deixa o vídeo pronto: 1080x1920, título na tela e a marca da página."""
import json
import pathlib
import subprocess

from PIL import Image, ImageDraw, ImageFont

L, A = 1080, 1920
FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
LOGO = pathlib.Path(__file__).parent / "marca" / "logo.png"


def rodar(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return r.stdout


def sondar(arq):
    d = json.loads(rodar(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(arq)]))
    if not any(s["codec_type"] == "video" for s in d["streams"]):
        raise RuntimeError("arquivo sem vídeo")
    return float(d["format"]["duration"]), any(s["codec_type"] == "audio" for s in d["streams"])


def quadros(arq, pasta, n=6):
    dur, _ = sondar(arq)
    saida = []
    for i in range(n):
        q = pathlib.Path(pasta) / f"q{i}.jpg"
        rodar(["ffmpeg", "-y", "-v", "error", "-ss", f"{dur * (i + .5) / n:.2f}", "-i", str(arq),
               "-frames:v", "1", "-vf", "scale=512:-2", str(q)])
        if q.exists():
            saida.append(q)
    return saida


def quebrar(texto, fonte, largura):
    linhas, atual = [], ""
    for p in texto.split():
        teste = f"{atual} {p}".strip()
        if atual and fonte.getlength(teste) > largura:
            linhas.append(atual)
            atual = p
        else:
            atual = teste
    return linhas + [atual] if atual else linhas


def camada(titulo, arroba, destino):
    im = Image.new("RGBA", (L, A))
    d = ImageDraw.Draw(im)
    if titulo:
        for tam in range(64, 35, -4):
            f = ImageFont.truetype(FONTE, tam)
            linhas = quebrar(titulo, f, L - 200)
            if len(linhas) <= 3 and all(f.getlength(x) <= L - 200 for x in linhas):
                break
        alt = int(tam * 1.3)
        topo = 250  # abaixo da área que o Instagram cobre
        d.rounded_rectangle((60, topo, L - 60, topo + alt * len(linhas) + 50), 28, fill=(0, 0, 0, 190))
        for i, x in enumerate(linhas):
            d.text((L / 2, topo + 25 + alt * i + alt / 2), x, font=f, fill="white", anchor="mm")
    if LOGO.exists():
        logo = Image.open(LOGO).convert("RGBA")
        logo = logo.resize((170, max(1, round(170 * logo.height / logo.width))))
        logo.putalpha(logo.getchannel("A").point(lambda a: a * 6 // 10))
        im.alpha_composite(logo, (50, 1400 - logo.height))
    else:
        d.text((50, 1400), arroba, font=ImageFont.truetype(FONTE, 36), fill=(255, 255, 255, 165),
               stroke_width=2, stroke_fill=(0, 0, 0, 120), anchor="ls")
    im.save(destino)


def preparar(origem, destino, titulo, arroba, maximo, pasta):
    dur, tem_audio = sondar(origem)
    if dur < 3:
        raise RuntimeError(f"vídeo curto demais ({dur:.1f}s)")
    final = min(dur, maximo)
    png = pathlib.Path(pasta) / "camada.png"
    camada(titulo, arroba, png)
    filtro = (
        "[0:v]setpts=PTS-STARTPTS,split[a][b];"
        f"[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=12:2,scale={L}:{A},setsar=1[f];"
        f"[b]scale={L}:{A}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[v];"
        "[f][v]overlay=(W-w)/2:(H-h)/2[c];[c][1:v]overlay=0:0,fps=30,format=yuv420p[o]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(origem), "-i", str(png)]
    if not tem_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += ["-filter_complex", filtro, "-map", "[o]", "-map", "0:a:0" if tem_audio else "2:a",
            "-t", f"{final:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "24",
            "-maxrate", "5M", "-bufsize", "10M", "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
            "-movflags", "+faststart", str(destino)]
    rodar(cmd)
    return final
