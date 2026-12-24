"""Rodada de abastecimento: acha vídeos, prepara e põe na fila. Não publica nada."""
import itertools
import pathlib
import sys
import tempfile

import fontes
import legenda
import video
from comum import Drive, agora, config


FALHAS = []


def seguro(nome, gerador):
    """Uma fonte fora do ar não derruba as outras."""
    try:
        yield from gerador
    except Exception as e:
        FALHAS.append((nome, e))
        print(f"AVISO: fonte {nome} falhou: {e}")


def intercalar(*gs):
    vazio = object()
    for grupo in itertools.zip_longest(*gs, fillvalue=vazio):
        yield from (x for x in grupo if x is not vazio)


def main(drive=None, cfg=None, gerar=legenda.gerar):
    cfg, drive = cfg or config(), drive or Drive()
    FALHAS.clear()
    hist = drive.ler_historico()
    destino = "revisar" if cfg["revisar_antes_de_postar"] else "fila"
    if destino == "fila":
        # Aprovação direta: o que ficou esperando revisão também vai pra fila.
        for f in drive.listar("revisar"):
            drive.mover(f["id"], "revisar", "fila")
    vaga = cfg["estoque_maximo_na_fila"] - len(drive.listar("fila")) - len(drive.listar("revisar"))
    limite = min(cfg["videos_por_rodada"], vaga)
    if limite <= 0:
        print("Estoque cheio. Nada a fazer.")
        return 0
    auto = cfg["buscas_automaticas"]
    # O que o Juan escolheu vem sempre antes do automático.
    candidatos = itertools.chain(
        seguro("entrada", fontes.entrada(drive)), seguro("links", fontes.links(drive)),
        intercalar(*(seguro(f"@{p}", fontes.perfil(p, cfg["reels_por_perfil"])) for p in cfg["perfis_fonte"])),
        intercalar(seguro("nasa", fontes.nasa(auto["nasa"])), seguro("pexels", fontes.pexels(auto["pexels"]))))
    prontos = tentativas = 0
    for item in candidatos:
        if prontos >= limite or tentativas >= limite * 3:
            break
        if item["chave"] in hist:
            continue
        tentativas += 1
        print(f"- {item['nome'][:80]}")
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            try:
                item["baixar"](t / "original.mp4")
                titulo, texto = gerar(item, video.quadros(t / "original.mp4", t), cfg)
                video.preparar(t / "original.mp4", t / "pronto.mp4", titulo if cfg["titulo_na_tela"] else "",
                               cfg["arroba"], cfg["duracao_maxima_seg"], t)
                drive.enviar(t / "pronto.mp4", destino, f"{agora():%Y%m%d-%H%M%S}_{prontos + 1}.mp4", texto,
                             {"estado": "pronto", "outro": "1" if video.OUTRO.exists() else "0"})
                situacao, prontos = "pronto", prontos + 1
            except Exception as e:
                situacao = f"{'barrado' if isinstance(e, legenda.Barrado) else 'erro'}: {str(e)[:250]}"
        print(f"  {situacao}")
        hist[item["chave"]] = {"quando": agora().isoformat(), "situacao": situacao}
        drive.salvar_historico(hist)
        if "id_entrada" in item:
            drive.mover(item["id_entrada"], "entrada", "postados" if situacao == "pronto" else "erro")
    print(f"{prontos} vídeo(s) na pasta '{destino}'.")
    # Falha o job (o GitHub manda e-mail) quando há problema de verdade:
    # tudo deu erro, ou a conta reserva perdeu o login.
    vencidos = [n for n, e in FALHAS if isinstance(e, fontes.CookiesVencidos)]
    if vencidos:
        print("ATENÇÃO: renove os cookies da conta reserva (secret IG_COOKIES). Veja o LEIA-ME.")
    return 1 if (tentativas and not prontos) or vencidos else 0


if __name__ == "__main__":
    sys.exit(main())
