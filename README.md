# SkachatQr

Telegram kanal jazbalarınıń siltemesi arqalı media alıwǵa arnalǵan bot.

## Múmkinshilikleri
- Public kanal hám akkaunt qosılǵan jeke kanal post siltemelerin oqıw.
- Video, foto, audio hám basqa media túrlerin bot chatınıń ózine qaytarıw.
- Fayllardı Telegram Local Bot API arqalı 2,000 MB shekem bot atınan jiberiw.
- Júkleniw progressin kórsetiw.
- Qáteliklerdi paydalanıwshıǵa texnikalıq maǵlıwmatsız kórsetiw, adminǵa tolıq qátelik jiberiw.

## FadeHost paid app sazlawı

1. FadeHost app Settings ishinen Build mode = **Dockerfile** tańlań.
2. Start command-ti bos/default qaldırıń: Dockerfile ishindegi `CMD ["/app/start.sh"]` iske túsedi.
3. App storage `/data` jolında saqlanıwı kerek. Telegram Local Bot API session maǵlıwmatı hám bir mártelik kóshiw belgisi sol jerde saqlanadı.
4. GitHub `main` branch-ke push bolǵanda auto-deploy iske túsedi.
5. Environment variables:

| Variable | Mánisi |
|---|---|
| `BOT_TOKEN` | @BotFather bergen bot token |
| `API_ID` | my.telegram.org saytındaǵı API ID |
| `API_HASH` | my.telegram.org saytındaǵı API HASH |
| `SESSION_STRING` | Mediaǵa kiriw huqıqı bar Telegram akkaunt session string |
| `ADMIN_ID` | Adminniń sanlı Telegram ID-si |

## Local Bot API haqqında

Docker image resmi Telegram Bot API serverin quradı hám Python bot penen bir konteynerde iske túsiredi. Bot API server `--local` rejiminde isleydi; fayllar 2,000 MB shekem **bot chatına** jiberiledi. Paydalanıwshılarǵa jeke akkaunt arqalı DM jiberiw kodı alıp taslanǵan.

Birinshi iske qosılǵanda `start.sh` Telegram cloud Bot API-da `logOut` metodın bir márte shaqırıp, bot tokenin local serverge kóshir edi. Bul process tamam bolǵannan keyin bot тек local server arqalı polling jasaydı. `/data` saqlanıwı kerek; onı tazalaw migraciya belgisin joǵaltadı.

## Telegram akkauntı haqqında

Pyrogram user session тек derek kanaldan media alıw ushın qollanıladı. Ol paydalanıwshılarǵa fayl jiberiw ushın qollanılmaydı. Session string qupıya: onı GitHub-qa yamasa basqa adamǵa jibermeń; tek FadeHost environment variables ishine kirgiziń.

## Qáwipsizlik
- `.env` hám session faylları GitHub-qa júklenbeydi.
- Bot paydalanıwshıǵa ishki server qáteliklerin kórsetpeydi.
