"""Roda UMA vez, num computador. Precisa do client_secret.json (tipo Desktop) nesta pasta.
   py -m pip install google-auth-oauthlib   e depois   py obter_token_drive.py"""
from google_auth_oauthlib.flow import InstalledAppFlow

c = InstalledAppFlow.from_client_secrets_file(
    "client_secret.json", ["https://www.googleapis.com/auth/drive"]
).run_local_server(port=0, access_type="offline", prompt="consent")
print("\nCole cada valor direto nos Secrets do GitHub (não mande em chat):")
print("GDRIVE_CLIENT_ID     =", c.client_id)
print("GDRIVE_CLIENT_SECRET =", c.client_secret)
print("GDRIVE_REFRESH_TOKEN =", c.refresh_token)
