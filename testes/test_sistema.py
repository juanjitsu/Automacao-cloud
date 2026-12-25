import datetime as dt, pathlib, shutil, subprocess, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import abastecer, comum, fontes, legenda, publicar, video

CFG = comum.config()
REV = dict(CFG, revisar_antes_de_postar=True)

class Falso:
    def __init__(s): s.p = {n: [] for n in comum.PASTAS}; s.h = {}; s.links = ""; s.abertos = set()
    def listar(s, p): return list(s.p[p])
    def ler_links(s): return s.links
    def ler_historico(s): return s.h
    def salvar_historico(s, h): s.h = h
    def baixar(s, i, d): shutil.copy(i, d)
    def enviar(s, c, pasta, nome, desc, props):
        s.p[pasta].append(dict(id=nome, name=nome, description=desc, appProperties=props)); s.ultimo = video.sondar(c)
    def mover(s, i, de, para):
        f = next(x for x in s.p[de] if x["id"] == i); s.p[de].remove(f); s.p[para].append(f)
    def marcar(s, i, **k): next(x for l in s.p.values() for x in l if x["id"] == i)["appProperties"].update(k)
    def abrir_link(s, i): s.abertos.add(i); return "https://x/" + i
    def fechar_link(s, i): s.abertos.discard(i)

@pytest.fixture(autouse=True)
def sem_rede(monkeypatch):
    monkeypatch.setattr(fontes, "nasa", lambda b: iter(())); monkeypatch.setattr(fontes, "pexels", lambda b: iter(()))
    monkeypatch.setattr(fontes, "perfil", lambda n, q: iter(()))
    monkeypatch.setenv("IG_USER_ID", "1")

def clipe(p, tam="640x360", s=4, audio=True):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={tam}:d={s}"]
    if audio: cmd += ["-f", "lavfi", "-i", f"sine=d={s}", "-shortest"]
    subprocess.run(cmd + ["-pix_fmt", "yuv444p" if "1" in tam[-1] else "yuv420p", str(p)], check=True)
    return str(p)

@pytest.mark.parametrize("tam,audio", [("640x360", True), ("360x640", False), ("540x675", True)])
def test_render(tmp_path, tam, audio):
    video.preparar(clipe(tmp_path / "a.mp4", tam, audio=audio), tmp_path / "b.mp4", "Título de teste bem comprido para quebrar em mais de uma linha", "@x", 3, tmp_path, outro=False)
    dur, som = video.sondar(tmp_path / "b.mp4")
    assert som and 2.8 < dur < 3.3
    assert video.rodar(["ffprobe","-v","error","-select_streams","v","-show_entries","stream=width,height","-of","csv=p=0",str(tmp_path/"b.mp4")]).strip() == "1080,1920"

def test_abastecer_e_nao_repete(tmp_path):
    d = Falso(); d.p["entrada"].append(dict(id=clipe(tmp_path / "e.mp4"), name="e.mp4"))
    g = lambda i, q, c: ("Olha isso", "Legenda")
    assert abastecer.main(d, REV, g) == 0
    assert len(d.p["revisar"]) == 1 and not d.p["entrada"] and len(d.p["postados"]) == 1
    abastecer.main(d, REV, g); assert len(d.p["revisar"]) == 1

def test_barrado_vai_para_erro(tmp_path):
    d = Falso(); d.p["entrada"].append(dict(id=clipe(tmp_path / "e.mp4"), name="e.mp4"))
    def g(*a): raise legenda.Barrado("x")
    assert abastecer.main(d, CFG, g) == 1 and len(d.p["erro"]) == 1 and not d.p["revisar"]

def test_links_e_legenda():
    assert list(fontes.interpretar_links("oi\nhttps://a.b/c | @z | um gato\nhttps://d.e")) == [("https://a.b/c","@z","um gato"),("https://d.e","","")]
    t, l = legenda.limpar({"titulo": "T", "legenda": "Oi #a", "hashtags": "#1a #2a #3a #4a #5a #6a"}, dict(CFG, legenda_bilingue=False), "Vídeo: NASA")
    assert l.count("#") == 5 and "Vídeo: NASA" in l

def test_ritmo():
    CFG = dict(comum.config(), posts_por_dia=3, intervalo_minimo_min=180, hora_inicio_utc=14, hora_fim_utc=2)
    t = dt.datetime(2026, 12, 21, 1, tzinfo=dt.timezone.utc); h = lambda x: t - dt.timedelta(hours=x)
    assert publicar.pode_postar(t, [], CFG)[0]
    assert not publicar.pode_postar(t, [h(1)], CFG)[0]
    assert not publicar.pode_postar(t, [h(4), h(7), h(10)], CFG)[0]
    assert publicar.pode_postar(t, [h(12), h(13), h(14)], CFG)[0]
    assert not publicar.pode_postar(t.replace(hour=5), [], CFG)[0]

def item(**p): return dict(id="v", name="v.mp4", description="oi", appProperties={"estado": "pronto", **p})

def test_publicar():
    d = Falso(); d.p["fila"].append(item())
    r = iter([{"id": "c"}, {"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"}, {"id": "m"}, {"id": "k"}])
    chamadas = []
    def api(m, c, **k): chamadas.append((c, k)); return next(r)
    publicar.main(d, dict(CFG, comentario_fixo=True), api, forcar=True, espera=0)
    assert d.p["postados"][0]["appProperties"]["media_id"] == "m" and not d.abertos
    assert chamadas[-1][0] == "m/comments" and "@waveclub2" in chamadas[-1][1]["message"]

def test_comentario_falho_nao_derruba_post():
    d = Falso(); d.p["fila"].append(item())
    def api(m, c, **k):
        if c.endswith("/comments"): raise RuntimeError("sem permissão")
        return {"id": "m", "status_code": "FINISHED"}
    publicar.main(d, dict(CFG, comentario_fixo=True), api, forcar=True, espera=0)
    assert len(d.p["postados"]) == 1

def test_texto_do_comentario():
    t = publicar.comentario_convite("@waveclub2")
    assert t.startswith("🇧🇷 ") and "\nㅤ\n🇺🇸 " in t and t.count("@waveclub2") in (0, 2)

def test_nao_duplica_se_cair_no_meio():
    d = Falso(); d.p["fila"].append(item())
    def api(m, c, **k):
        if "publish" in c: raise RuntimeError("caiu")
        return {"id": "c", "status_code": "FINISHED"}
    with pytest.raises(RuntimeError): publicar.main(d, CFG, api, forcar=True, espera=0)
    assert not d.abertos
    publicar.main(d, CFG, api, forcar=True, espera=0)
    assert len(d.p["erro"]) == 1 and not d.p["fila"]

def test_ler_dump_so_reels_unicos():
    d = [[2, {}], [3, "https://cdn/a.mp4", {"post_shortcode": "A", "extension": "mp4", "count": 1, "description": "uau", "username": "fonte"}],
         [3, "https://cdn/a2.mp4", {"post_shortcode": "A", "extension": "mp4", "count": 1}],
         [3, "https://cdn/b.jpg", {"post_shortcode": "B", "extension": "jpg", "count": 1}],
         [3, "https://cdn/c.mp4", {"post_shortcode": "C", "extension": "mp4", "count": 3}]]
    r = list(fontes.ler_dump(__import__("json").dumps(d)))
    assert [x["shortcode"] for x in r] == ["A"] and r[0]["usuario"] == "fonte"

def test_cookies_vencidos_falha_o_job(tmp_path, monkeypatch):
    def vencido(n, q): raise fontes.CookiesVencidos("x"); yield
    monkeypatch.setattr(fontes, "perfil", vencido)
    d = Falso(); d.p["entrada"].append(dict(id=clipe(tmp_path / "e.mp4"), name="e.mp4"))
    cfg = dict(REV, perfis_fonte=["fonte"])
    assert abastecer.main(d, cfg, lambda *a: ("T", "L")) == 1 and len(d.p["revisar"]) == 1

def test_clipe_final(tmp_path):
    out = clipe(tmp_path / "o.mp4", "720x1280", s=2, audio=False)
    video.preparar(clipe(tmp_path / "a.mp4", "640x360"), tmp_path / "b.mp4", "", "@x", 3, tmp_path, outro=out)
    dur, som = video.sondar(tmp_path / "b.mp4")
    assert som and 4.8 < dur < 5.3

def test_legenda_bilingue():
    cfg = dict(CFG, legenda_bilingue=True)
    _, l = legenda.limpar({"legenda": "Onda gigante", "legenda_en": "Giant wave", "hashtags": "#surf"}, cfg, "🎥 @x")
    assert l.startswith("🇧🇷 Onda gigante\n\n\n🇺🇸 Giant wave") and l.endswith("#surf")
    with pytest.raises(ValueError): legenda.limpar({"legenda": "a"}, cfg, "")

def test_aprovacao_direta_esvazia_revisar(tmp_path):
    d = Falso(); d.p["revisar"].append(item())
    abastecer.main(d, dict(CFG, revisar_antes_de_postar=False, buscas_automaticas={"nasa": [], "pexels": []}), lambda *a: ("T", "L"))
    assert not d.p["revisar"] and len(d.p["fila"]) == 1

def test_anexar_outro(tmp_path):
    video.anexar_outro(clipe(tmp_path / "a.mp4", "1080x1920", s=3), tmp_path / "b.mp4", clipe(tmp_path / "o.mp4", "720x1280", s=2, audio=False))
    dur, som = video.sondar(tmp_path / "b.mp4")
    assert som and 4.8 < dur < 5.3
