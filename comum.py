"""Configuração e Google Drive. O Drive é o único 'banco de dados' do sistema."""
import datetime as dt
import io
import json
import os
import pathlib

RAIZ = pathlib.Path(__file__).parent
PASTAS = ("entrada", "revisar", "fila", "postados", "erro")
TIPO_PASTA = "application/vnd.google-apps.folder"
TIPO_DOC = "application/vnd.google-apps.document"


def config():
    return json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))


def agora():
    return dt.datetime.now(dt.timezone.utc)


class Drive:
    """Entra como o próprio Juan (OAuth). Conta de serviço não serve aqui:
    ela não tem espaço próprio no Drive, então não consegue criar arquivos."""

    def __init__(self):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        cred = Credentials(
            None,
            refresh_token=os.environ["GDRIVE_REFRESH_TOKEN"],
            client_id=os.environ["GDRIVE_CLIENT_ID"],
            client_secret=os.environ["GDRIVE_CLIENT_SECRET"],
            token_uri="https://oauth2.googleapis.com/token",
        )
        self.api = build("drive", "v3", credentials=cred, cache_discovery=False)
        self.base = os.environ["GDRIVE_PASTA_BASE"]
        self.pastas = {n: self._achar_ou_criar(n, TIPO_PASTA) for n in PASTAS}

    def _achar_ou_criar(self, nome, tipo):
        r = self.api.files().list(
            q=f"'{self.base}' in parents and name = '{nome}' and mimeType = '{tipo}' and trashed = false",
            fields="files(id)").execute()["files"]
        if r:
            return r[0]["id"]
        return self.api.files().create(
            body={"name": nome, "mimeType": tipo, "parents": [self.base]}, fields="id").execute()["id"]

    def listar(self, pasta):
        saida, token = [], None
        while True:
            r = self.api.files().list(
                q=f"'{self.pastas[pasta]}' in parents and trashed = false",
                fields="nextPageToken, files(id,name,mimeType,description,appProperties,createdTime)",
                orderBy="createdTime", pageSize=1000, pageToken=token).execute()
            saida += r["files"]
            token = r.get("nextPageToken")
            if not token:
                return [f for f in saida if f["mimeType"].startswith("video/")]

    def baixar(self, id_, destino):
        from googleapiclient.http import MediaIoBaseDownload
        with open(destino, "wb") as f:
            d, fim = MediaIoBaseDownload(f, self.api.files().get_media(fileId=id_)), False
            while not fim:
                _, fim = d.next_chunk()

    def enviar(self, caminho, pasta, nome, descricao, props):
        from googleapiclient.http import MediaFileUpload
        return self.api.files().create(
            body={"name": nome, "parents": [self.pastas[pasta]], "description": descricao,
                  "appProperties": props},
            media_body=MediaFileUpload(str(caminho), mimetype="video/mp4", resumable=True),
            fields="id").execute()["id"]

    def mover(self, id_, de, para):
        self.api.files().update(fileId=id_, addParents=self.pastas[para],
                                removeParents=self.pastas[de], fields="id").execute()

    def marcar(self, id_, **props):
        self.api.files().update(fileId=id_, body={"appProperties": props}, fields="id").execute()

    def abrir_link(self, id_):
        self.api.permissions().create(fileId=id_, body={"role": "reader", "type": "anyone"}).execute()
        return f"https://drive.google.com/uc?export=download&id={id_}"

    def fechar_link(self, id_):
        self.api.permissions().delete(fileId=id_, permissionId="anyoneWithLink").execute()

    # Lista de links: um Google Doc chamado LINKS, fácil de editar no celular.
    def ler_links(self):
        doc = self._achar_ou_criar("LINKS", TIPO_DOC)
        texto = self.api.files().export(fileId=doc, mimeType="text/plain").execute()
        return texto.decode("utf-8-sig", "ignore")

    # Histórico: o que já entrou, para nunca repetir mesmo se esvaziar 'postados'.
    def ler_historico(self):
        self._hist = self._achar_ou_criar("historico.json", "application/json")
        bruto = self.api.files().get_media(fileId=self._hist).execute()
        return json.loads(bruto) if bruto else {}

    def salvar_historico(self, hist):
        from googleapiclient.http import MediaIoBaseUpload
        corpo = io.BytesIO(json.dumps(hist, ensure_ascii=False, indent=1).encode())
        self.api.files().update(fileId=self._hist, media_body=MediaIoBaseUpload(
            corpo, mimetype="application/json")).execute()

    def substituir(self, id_, caminho, **props):
        from googleapiclient.http import MediaFileUpload
        self.api.files().update(fileId=id_, body={"appProperties": props},
                                media_body=MediaFileUpload(str(caminho), mimetype="video/mp4", resumable=True),
                                fields="id").execute()
