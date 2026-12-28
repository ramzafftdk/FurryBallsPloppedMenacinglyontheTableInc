# SMS Relay

Read and reply to your Android phone's text messages from your computer (Windows or Linux), over your local Wi-Fi. No cloud and no accounts.

```
Android phone  ── HTTP over Wi-Fi ──▶  Desktop app  ◀──  your browser (localhost)
(reads/sends SMS)                     (stores messages, serves the UI)
```

> **Status: work in progress.** Early test build — the phone and computer don't always connect yet.

## Getting it

There are no pre-built downloads yet. Build the desktop app and the APK yourself (see **Building** below).

## Setup

1. **Run the desktop app.** A console window shows the address(es) and a token, and your browser opens the inbox at `http://localhost:8765`.
   - Windows: when the firewall asks, allow it on **private networks**.
2. **Install the APK** on your phone and open **SMS Relay**.
   - On Android 13+, if granting SMS permission is blocked as a *restricted setting*: go to **Settings → Apps → SMS Relay → ⋮ → Allow restricted settings**, then try again. (Installing with `adb install` avoids this.)
3. Enter the **address** (e.g. `192.168.1.20:8765`) and **token** from the desktop app, then tap **Save & start**.
4. Tap **Keep running in background** so Android doesn't cut the connection while the screen is off.

The phone sends your most recent 2,000 texts, then keeps the computer up to date. Replies you type on the computer are sent by the phone as normal SMS.

## How it works

- **Phone** (`android/`, Kotlin, no third-party libraries): a foreground service watches the SMS database (`content://sms`) and pushes new or changed rows to the desktop. It also long-polls the desktop for replies, then sends them with `SmsManager` and reports whether each one went through.
- **Desktop** (`desktop/`, Go, standard library only): a single binary with the web UI embedded. It stores messages in `messages.json` in your config folder:
  - Windows: `%AppData%\sms-relay`
  - Linux: `~/.config/sms-relay`
- **Security:** phone requests need the token. The UI only answers requests from the computer itself, never from the network. Traffic is plain HTTP on your LAN, so use it on a network you trust.

### API

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /phone/sync` | phone | upsert messages `{messages:[{id,threadId,address,name,body,date,type}]}` |
| `GET /phone/outbox` | phone | long poll (25 s) for replies to send |
| `POST /phone/ack` | phone | `{id, ok, error}` after sending |
| `GET /api/state`, `/api/thread?id=`, `/api/events` (SSE), `POST /api/send` | browser | UI |

## Limitations (v0.1)

- SMS only: no MMS (pictures, group chats) or RCS / "chat" messages. Android doesn't let other apps read RCS.
- Phone and computer must be on the same network.
- Desktop options: `--port 9000`, `--no-browser`.

## Building

```bash
# desktop (from desktop/)
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -o sms-relay.exe .
GOOS=linux   GOARCH=amd64 CGO_ENABLED=0 go build -o sms-relay .

# android (from android/, needs the Android SDK: set sdk.dir in local.properties or ANDROID_HOME)
./gradlew assembleDebug    # -> app/build/outputs/apk/debug/app-debug.apk
```
