# Sip & Chaos — Localhost Party Drinking Game

A live-synced house-party drinking game built for rooms with **music playing**, featuring a full-screen **TV/Party Display** (`/`), a password-protected **Admin Dashboard** (`/admin`), and a **Live Mobile Voting Page** (`/vote`) with a zero-install public 4G/5G tunnel so guests don't even need to be on your Wi-Fi!

## Quick Start

- **Local Wi-Fi only:** Double-click `start.bat` (or run `python server.py --port 8080`).
- **With Public 4G/5G Voting Link (zero-install):** Double-click `start_public.bat` (or run `python server.py --port 8080 --public`), or click **🌐 Enable Public 4G/5G Link** inside the Admin Dashboard!

1. Open **TV Display**: `http://localhost:8080` (click **Enable Sound** + **Fullscreen**).
2. Open **Admin Panel**: `http://localhost:8080/admin` and log in with **`admin` / `admin`** *(change the password in History & Security before sharing a public link!)*.
3. Add players, pick your interval, and hit **Start Game**.
4. Guests scan the **QR code on the TV** to join `/vote` — works on any phone over 4G/5G!

## Features
- **Zero dependencies** — runs on standard Python 3.12 with real-time Server-Sent Events (SSE) sync and built-in SVG QR code generation.
- **Zero-Install Public 4G/5G Voting Tunnel** — uses Windows' built-in OpenSSH (`localhost.run`) to give an instant public HTTPS voting link & auto-updating QR code on the TV.
- **Live Crowd Voting Events** — *Democracy Drink*, *Most Likely To...*, *AUX Court: Banger or Skip?*, and *Crowd-Judged 1v1 Dance-Off* with live animated vote bars on the TV.
- **Music-Powered Party Events** — *Name This Track*, *Main Character Solo*, *Freeze on the Beat*, *Drink on the Drop*, *Air Band*, *AUX Crown*, *Sing It Loud*, *Mirror Dance*, plus **Contagion Tag (5s)** with a 3-second *Get Ready* countdown + 5-second ticking action timer.
- **Automatic Waiting Screen & Loud-Room Visual Flash** — full-screen neon attention flash when a new round lands, followed by a calm *"Enjoy the music"* Waiting Screen until the next callout.
- **Auto-Save** — players, settings, custom events, and credentials save locally in `data/` (git-ignored).
