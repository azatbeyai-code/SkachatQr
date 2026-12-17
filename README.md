# SkachatQr

Telegram kanal jazbalarınıń siltemesi arqalı media alıwǵa arnalǵan bot.

## Múmkinshilikleri
- Public kanal hám akkaunt qosılǵan jeke kanal post siltemelerin oqıw.
- Video, foto, audio hám basqa media túrlerin jeke arxiv kanalǵa saqlaw.
- Arxiv kanalǵa júklengen media fayldı bot arqalı buyırtpashıǵa qayta jiberiw.
- Júkleniw progressin kórsetiw.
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
| `ARCHIVE_CHANNEL_ID` | Jeke arxiv kanalınıń ID-si (mısalı, `-1001234567890`) |

## Media arxiv kanalı haqqında

Pyrogram user session media fayldı `ARCHIVE_CHANNEL_ID` arqalı kórsetilgen jeke kanalǵa júkleydi. Bot sol kanalǵa qosılıp, kanal postın `copy_message` arqalı buyırtpashıǵa bot atınan jiberedi. User akkauntı paydalanıwshılarǵa jeke xabar jiberiw ushın qollanılmaydı. Arxiv kanalǵa tek admin hám bot kirip, bot kanal postların kóre alıwı kerek.

## Telegram akkauntı haqqında

Pyrogram user session тек derek kanaldan media alıw ushın qollanıladı. Ol paydalanıwshılarǵa fayl jiberiw ushın qollanılmaydı. Session string qupıya: onı GitHub-qa yamasa basqa adamǵa jibermeń; tek FadeHost environment variables ishine kirgiziń.

## Qáwipsizlik
- `.env` hám session faylları GitHub-qa júklenbeydi.
- Bot paydalanıwshıǵa ishki server qáteliklerin kórsetpeydi.
