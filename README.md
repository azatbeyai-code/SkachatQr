# SkachatQr

Telegram kanal jazbalarınıń siltemesi arqalı media alıwǵa arnalǵan bot.

## Múmkinshilikleri
- Public Telegram kanal/post siltemelerin oqıw.
- Jeke kanal siltemelerin oqıw (akkaunt sol kanalǵa qosılǵan bolsa).
- Video, foto, audio hám basqa media túrlerin qaytarıw.
- Qáteliklerdi paydalanıwshıǵa texnikalıq maǵlıwmatsız kórsetiw, adminǵa tolıq qátelik jiberiw.

## FadeHost-ta sazlaw

1. Python 3.11 yamasa jańaraq runtime tańlań.
2. Start command: `python main.py`.
3. `requirements.txt` boyınsha paketlerdi ornatıń.
4. Environment variables qosıń:

| Variable | Mánisi |
|---|---|
| `BOT_TOKEN` | @BotFather bergen bot token |
| `API_ID` | my.telegram.org saytındaǵı API ID |
| `API_HASH` | my.telegram.org saytındaǵı API HASH |
| `SESSION_STRING` | Mediaǵa kiriw huqıqı bar Telegram akkaunt session string |
| `ADMIN_ID` | Adminniń sanlı Telegram ID-si |

## Telegram akkauntı haqqında
Bot jeke kanal postların tek `SESSION_STRING` arqalı qosılǵan Telegram akkauntı sol kanalǵa kiriw huqıqına iye bolsa ǵana júkleydi. Session string — qupıya maǵlıwmat. Onı GitHub-qa yamasa basqa adamǵa jibermeń; tek FadeHost environment variables ishine kirgiziń.

## Iske túsiriw
```bash
pip install -r requirements.txt
python main.py
```

## Qáwipsizlik
- `.env` hám session faylları GitHub-qa júklenbeydi.
- Bot paydalanıwshıǵa ishki server qáteliklerin kórsetpeydi.
