# Sip & Chaos — Localhost House-Party Drinking Game

A live-synced party drinking game designed for rooms with **music playing**, featuring a full-screen **TV/Party Display** (`/`), a password-protected **Admin Dashboard** (`/admin`), a **Live Crowd Voting Page** (`/vote`), a zero-login phone controller for **The Bus** (`/bus`), and **4 built-in mini-games**.

## One-Click Start (Auto-Installs Dependencies)

Double-click **`start.bat`**!
- Automatically checks for **Python 3** and **Cloudflare Quick Tunnel (`cloudflared`)** and installs them via `winget` if missing (zero `pip` packages needed — pure Python standard library!).
- Open **TV Display**: `http://localhost:8080` (click **Enable Sound** + **Fullscreen**).
- Open **Admin Panel**: `http://localhost:8080/admin` — default login **`admin` / `admin`** *(change this in **History & Security** before sharing public 4G/5G links!)*.
- Add players, pick your interval, and hit **Start Game**.

> Want the public 4G/5G link always open instead of auto-opening only during Voting & The Bus events? Double-click **`start_public.bat`**.

## What's Inside
- **54 Non-Cringe Party & Music Events**: Timed reflex chaos (*Contagion Tag 5s*, *Floor Is Lava 5s*, *Touch a Wall 5s*, *The Bodyguard 6s*, *Musical Spots 6s*, *Rock Paper Shots*, *Thumb War*), music-aware challenges (*Name This Track*, *Year Guess*, *Name Another Track*, *Drink on the Drop*, *AUX Crown*, *AUX Roulette*, *Tempo Check*), sneaky ongoing curses (*Mirror Curse*, *Wrong Hand Curse*, *T-Rex Arms*, *Clink Tax*, *No First Names*, *No Pointing*, *Forbidden Words*), and **14 Live Crowd Voting Events** (*Democracy Drink — 1 shot per vote!*, *Who Drinks the Most?*, *Most Likely To...*, *AUX Court*, *Mercy or Chaos*, *Fight Night*, *2 AM Bail Call*, and more).
- **🚌 The Bus (Random Event & Mini-Game)**: One player enters The Bus, scans the TV QR code (no login/email), and guesses **▲ HIGHER / = EQUAL / ▼ LOWER** on their phone to hit **5 in a row**:
  - Each wrong guess adds `+1 sip` (`1, 2, 3...`) and resets the streak to `0/5`.
  - Equal card resets the streak on Higher/Lower — but calling **`= EQUAL`** correctly triggers an **instant escape** and **everybody else drinks!**
  - Auto-stops at **5 in a row**, **30 sips max**, or **3 minutes**.
- **4 Playable Mini-Games** (**Admin → 🎮 More Games**): **🚌 The Bus**, **👑 King's Cup**, **🙊 Never Have I Ever**, and **🎡 Chaos Roulette**.
- **Zero-Email 4G/5G Mobile Voting & Anti-Duplicate Lock**: Free Cloudflare Quick Tunnels auto-open on Voting & The Bus events and auto-close right after; votes are locked to 1 per phone per round using cookie + IP/device fingerprint.
- **Smooth TV UX**: Full-screen loud-room neon alert flash, 1m 30s vote window + 30s verdict display, slow auto-scrolling vote leaderboard for large groups, and a calm *"Enjoy the music"* Waiting Screen between rounds.
- **Persistent Sessions & Auto-Save**: Admin login tokens (`data/sessions.json`), players, settings, and custom events (`data/state.json`) persist across restarts and are git-ignored.
