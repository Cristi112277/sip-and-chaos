# Sip & Chaos — Localhost Party Drinking Game

A live-synced party drinking game designed for a TV/projector display (`http://localhost:8080`) controlled secretly from a password-protected Admin Dashboard (`http://localhost:8080/admin`) on your laptop or phone.

## Quick Start

1. Double-click `start.bat` — **or** run in terminal:
   ```powershell
   python server.py --port 8080
   ```
2. Open **TV Display**: `http://localhost:8080` (click **Enable Sound** + **Fullscreen** for the best experience).
3. Open **Admin Panel**: `http://localhost:8080/admin` (or use the Wi-Fi LAN IP printed in the console from your phone!).
4. Log in with the default credentials:
   - **Username:** `admin`
   - **Password:** `admin`
5. Add your players, pick your interval (fixed or random range), adjust the random event chance, and hit **Start Game**!

## Features
- **Zero dependencies** — runs on standard Python 3.12 with real-time Server-Sent Events (SSE) sync.
- **Timed Action Events** — includes **Contagion Tag** (*"Everyone you touch in the next 5 seconds drinks!"*) with a built-in 3-second *Get Ready* countdown + 5-second ticking action timer & buzzer.
- **16 Built-in Party Events + Custom Event Builder** — use `{player}`, `{player2}`, and `{color}` placeholders to create your own rules and timed challenges.
- **Host Superpowers** — pause/resume, bench players temporarily, force a specific player to drink, or secretly fire any event live.
- **Auto-Save** — players, settings, custom events, and credentials are saved automatically in `data/`.
