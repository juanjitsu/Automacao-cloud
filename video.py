"""Deixa o vídeo pronto: 1080x1920, título na tela e a marca da página."""
import json
import pathlib
import subprocess

from PIL import Image, ImageDraw, ImageFont

L, A = 1080, 1920
FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
LOGO = pathlib.Path(__file__).parent / "marca" / "logo.png"
OUTRO = pathlib.Path(__file__).parent / "marca" / "outro.mp4"  # clipe final, opcional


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


def preparar(origem, destino, titulo, arroba, maximo, pasta, outro=None):
    outro = OUTRO if outro is None else outro
    dur, tem_audio = sondar(origem)
    if dur < 3:
        raise RuntimeError(f"vídeo curto demais ({dur:.1f}s)")
    final = min(dur, maximo)
    png = pathlib.Path(pasta) / "camada.png"
    camada(titulo, arroba, png)
    entradas = ["-i", str(origem), "-i", str(png)]
    som = "[0:a:0]"
    if not tem_audio:
        entradas += ["-f", "lavfi", "-t", f"{final:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
        som = "[2:a]"
    aud = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
    filtro = (
        f"[0:v]trim=duration={final:.3f},setpts=PTS-STARTPTS,split[a][b];"
        f"[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=12:2,scale={L}:{A},setsar=1[f];"
        f"[b]scale={L}:{A}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[v];"
        "[f][v]overlay=(W-w)/2:(H-h)/2[c];[c][1:v]overlay=0:0,fps=30,format=yuv420p[m];"
        f"{som}atrim=duration={final:.3f},asetpts=PTS-STARTPTS,{aud}[ma];")
    if outro and pathlib.Path(outro).exists():
        d_out, audio_out = sondar(outro)
        n = len([x for x in entradas if x == "-i"])
        entradas += ["-i", str(outro)]
        som_out = f"[{n}:a:0]"
        if not audio_out:
            entradas += ["-f", "lavfi", "-t", f"{d_out:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
            som_out = f"[{n + 1}:a]"
        filtro += (
            f"[{n}:v]scale={L}:{A}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={L}:{A}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[ov];"
            f"{som_out}asetpts=PTS-STARTPTS,{aud}[oa];"
            "[m][ma][ov][oa]concat=n=2:v=1:a=1[o][s]")
    else:
        filtro += "[m]null[o];[ma]anull[s]"
    rodar(["ffmpeg", "-y", "-v", "error", *entradas, "-filter_complex", filtro, "-map", "[o]", "-map", "[s]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-maxrate", "5M", "-bufsize", "10M",
           "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", str(destino)])
    return final


def anexar_outro(origem, destino, outro=None):
    """Cola o clipe final num vídeo que já está pronto (1080x1920), sem refazer a marca."""
    outro = outro or OUTRO
    _, tem_audio = sondar(origem)
    d_out, audio_out = sondar(outro)
    ent = ["-i", str(origem), "-i", str(outro)]
    a0, a1, n = "[0:a:0]", "[1:a:0]", 2
    if not tem_audio:
        ent += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]; a0 = f"[{n}:a]"; n += 1
    if not audio_out:
        ent += ["-f", "lavfi", "-t", f"{d_out:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]; a1 = f"[{n}:a]"
    aud = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
    v = f"scale={L}:{A}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={L}:{A}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p"
    filtro = (f"[0:v]{v}[v0];{a0}asetpts=PTS-STARTPTS,{aud}[a0];[1:v]{v}[v1];{a1}asetpts=PTS-STARTPTS,{aud}[a1];"
              "[v0][a0][v1][a1]concat=n=2:v=1:a=1[o][s]")
    rodar(["ffmpeg", "-y", "-v", "error", *ent, "-filter_complex", filtro, "-map", "[o]", "-map", "[s]", "-shortest",
           "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-maxrate", "5M", "-bufsize", "10M",
           "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", str(destino)])
