# Odysseus KIT

**English** · [Português](README.pt.md)

[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
[![Release](https://img.shields.io/github/v/release/Canoruss/odysseus-kit?include_prereleases)](../../releases)
![Android](https://img.shields.io/badge/Android-1.59-3ddc84)
![Desktop](https://img.shields.io/badge/Desktop-0.3.5-blue)
![Extension](https://img.shields.io/badge/Extension-0.13.7-orange)
![Languages](https://img.shields.io/badge/UI-English%20%C2%B7%20Portugu%C3%AAs-lightgrey)

<p align="center"><img src="docs/img/tools.png" alt="Odysseus with the KIT tool sidebar" width="85%"></p>

**Your AI assistant, on your own server.** Server tools, apps for Windows, Linux and Android, and a browser extension in one kit: chat, tasks, translation, finances and more.

> **Status:** pre-release. The downloads below are the latest published versions and match the source in this repository.

## Download

| | App | Version | Download |
|---|---|---|---|
| 🪟 | **Windows** | 0.3.5 | [Installer (.exe)](https://github.com/Canoruss/odysseus-kit/releases/download/v1.8.0/Odysseus_0.3.5_x64-setup.exe) |
| 🐧 | **Linux** | 0.3.5 | [AppImage](https://github.com/Canoruss/odysseus-kit/releases/download/v1.8.0/Odysseus_0.3.5_amd64.AppImage) · [.deb](https://github.com/Canoruss/odysseus-kit/releases/download/v1.8.0/Odysseus_0.3.5_amd64.deb) |
| 🤖 | **Android** | 1.59 | [Odysseus-1.59.apk](https://github.com/Canoruss/odysseus-kit/releases/download/v1.8.0/Odysseus-1.59.apk) · [SHA-256](https://github.com/Canoruss/odysseus-kit/releases/download/v1.8.0/SHA256SUMS) |
| 🧩 | **Chrome / Edge extension** | 0.13.7 | [ZIP](https://github.com/Canoruss/odysseus-kit/releases/download/extension-v0.13.7/odysseus-extension-0.13.7.zip) · [guide](docs/EXTENSION.md) |
| 🖥️ | **Server tools (KIT)** | 1.8.0 | [Latest release](../../releases/latest) · [install](docs/INSTALL.md) |

The apps connect to **your** Odysseus server; they do not replace it. No server yet? Follow the [free cloud guide](docs/ORACLE.md) or [install on an existing server](docs/INSTALL.md).

## Get started in 4 steps

1. **Set up a server:** [cloud guide](docs/ORACLE.md) or [existing server](docs/INSTALL.md).
2. **Install an app** from the table above.
3. **Connect:** enter your server address and sign in (the server must be reachable from your device).
4. **Add optional services** with the setup assistant. Provider costs and free-tier limits vary.

## A look inside

| Chat and tools | Setup assistant |
|---|---|
| ![Odysseus chat and tool sidebar](docs/img/tools.png) | ![KIT setup assistant](docs/img/wizard.png) |
| Chat and pick the tools you need. | Configure optional services step by step. |

| Status window (new) | Desktop app |
|---|---|
| <img src="docs/img/status-mobile.png" alt="Status window with model usage" width="260"> | ![Odysseus Desktop sign-in](docs/img/desktop-login.png) |
| Model usage at a glance; the server owner also sees disk, RAM, CPU and health. | Windows and Linux client with tray icon and auto-update. |

| Prompts tool | Android app |
|---|---|
| ![Prompts tool](docs/img/prompts.png) | <img src="docs/img/android-setup.png" alt="Android 1.59 setup screen" width="220"> |
| Turn an idea into a prompt. | Widgets, reminders, translator, voice, fingerprint lock and a phone agent that asks before sensitive actions. |

### Browser extension

<p align="center"><img src="docs/img/extension-panel.png" alt="Extension side panel with Page guide" width="260"></p>

Side panel with Chat, Page guide and Agent mode.

## What's new

- **KIT 1.8.0** (2026-12-10): new Diary and Tidy email tabs, redesigned Finance page, Bills calendar, Glucose analysis and CSV export (owner-only data), Cycle report for the doctor, Focus/Games/Compose/Routine improvements. Full list in [CHANGELOG.md](CHANGELOG.md).
- **Status tab** (KIT 1.7.1): floating window with model usage for everyone; disk, RAM, swap, CPU, containers and backups for the owner.
- **Android 1.59**: app logic (voice, alerts, agent, safety policy and session guard) in Rust, faster and more stable; agent that confirms sensitive actions. Source in [`android/`](android/) and [`voice-core/`](voice-core/).
- **Desktop 0.3.5**: Windows-tested build with tray menu and auto-update. Source in [`desktop/`](desktop/).
- **Extension 0.13.7**: Page guide, agent mode and history. Source in [`extension/`](extension/).

[Features](#whats-included) · [Install](#quick-start) · [Extension](docs/EXTENSION.md) · [User guide](docs/GUIDE.md) · [Security](#security-and-privacy)

## What's included

<details open>
<summary><b>Assistant tools</b></summary>

| Tool | What it does | Requires |
|---|---|---|
| **Translation** | pt/en/es/fr/de/…, voice, photo translation, conversation mode, reply suggestions for guests | DeepL and/or Groq |
| **Compose** | email/WhatsApp draft with a button to pick the sending app | Groq |
| **Prompts** | describe what you want in your language and get a ready-to-paste English prompt (chat, image, code, video, music, agent), with a warning when important details are missing | Groq (Claude Haiku as fallback) |
| **News** | magazine-style feed (lead story + card grid with images), sources and topics per person, topic boosts, muted words, only-critical filter, neutral daily summary | Groq |
| **Study** | assignments with steps, sources with APA citation, link/PDF summary (with OCR for scans), Word export of references, deadline reminders, 14-day planner | Groq |
| **Emails** | connect IMAP/SMTP accounts (Gmail, Outlook, Yahoo, iCloud, custom) with servers pre-filled and a connection test. **Invoices detected in email** (`/finance/bills`): a daily or on-demand search reads recent mail (Gmail "All mail", so filtered tabs are included) plus the first pages of PDF attachments, Groq extracts issuer, amount, due date and payment reference, and you **confirm or ignore** each one. Confirming creates a debt in Finance. Failed-payment notices (bank returns, suspension warnings) appear as alerts. Senders you confirm are learned; senders you ignore twice are skipped. Only the message ID and extracted fields are stored, never the email body | app passwords from your provider; Groq |
| **Flights** | saved flights grouped by Today / Upcoming / Past, countdown to departure, status badge (delayed, landed, cancelled), Flightradar24 / FlightAware links, delay and gate alerts, one-tap message to copy for the guest | AirLabs key (optional) |
| **Canva** | create designs and export PNG | Canva developer account |
| **Idea Box** | users submit ideas/bugs (text and screenshots), AI organizes them into tasks | Groq vision, Gemini fallback |

</details>

<details open>
<summary><b>Personal tracking</b></summary>

| Tool | What it does | Requires |
|---|---|---|
| **Finance** | transactions, debts with alerts, goals, photo receipts, monthly expenses. **Recurring invoices**: mark a confirmed invoice as monthly and get a reminder the day before and on the due day, an "overdue, did you pay?" check the next day, and a warning 3 days before the usual date if the invoice hasn't arrived yet. "Paid" removes the matching debt | Groq (receipts, invoices) |
| **Gym + Training+** | plan, sets with effort (RPE), rest timer, body weight and goal, progress photos, AI technique analysis, medical reports. **Training+**: automatic personal records, progression suggestions (+2.5% rule), weekly sets per muscle group (target 10–20), plate calculator, estimated 1RM, per-exercise notes A **health card** shows heart rate, steps and sleep from a Health Connect smartwatch (Android sync). | Groq/Gemini |
| **Glucose** | LibreLinkUp chart and history, manual and editable log. **Analysis** for 7/14/30 days: time in range (5 zones with international targets), mean, GMI, variability (CV), daily profile (AGP) with median and percentile bands, hour-of-day patterns, print/PDF and copy-summary for your doctor. The insulin calculator ships **disabled** | LibreLinkUp |
| **Cycle** | period, flow, symptoms, mood, basal temperature, ovulation tests; predictions with fertile window, ovulation and PMS; phase card with cycle ring and illustrations, **Pingo** the animated penguin guide (17 states, layered animation), "Ask Pingo" chat, profile questionnaire, tips by phase, statistics charts, pill reminder, reminders, CSV/JSON export, optional PIN, light/dark theme and colour palettes, separate data per account; a **cycle card in the Gym** adapts training and diet tips to the phase | Groq/Gemini (optional, for Ask Pingo) |
| **Focus** | tasks and routines for ADHD/autism: small steps, timers, one thing at a time; uses the Idea Box | none |
| **Free games** | list of currently free games with end dates and prices, and optional alerts when a new one appears, **per store** (Epic, Steam, GOG, itch.io, Prime) | none |
| **Dreams** | dream journal per account (text or voice), AI interpretation with a psychology-style guide, recurring themes and mood tags | Groq |

</details>

<details open>
<summary><b>Interface and platform</b></summary>

| Feature | What it does |
|---|---|
| **Usage bar** | slim bar above your name with Claude session/weekly limits and Groq, DeepL and AirLabs usage |
| **Choice buttons** | when the assistant needs a decision it ends its reply with `[[opcoes: Yes \| No]]` and the chat shows tap-able buttons (the `opcoes` keyword is fixed) |
| **Global search** | a 🔎 box on every tool page searches only your own data (Focus, Dreams, Study, Bills, Finance; Idea Box for the admin) | none |
| **Quiet hours** | per-account quiet period (Focus and Cycle tabs): non-urgent automatic reminders wait until it ends; flight alerts and the pill reminder always pass | none |
| **Private Browser** | optional Chromium the assistant can drive with screenshots, product/price extraction, separate login profiles, purchase confirmation guard and a **live view with remote control** for the admin (`tools/pbrowse`) | Node.js + Playwright |
| **Browser extension** | Chrome/Edge side panel: chat with page and tab context, Page guide, Agent mode, saved history (`extension/`) | an Odysseus API token |
| **Tool tabs** | reorder and hide tabs in *Settings → Appearance*; saved on the server, shared by browser and app |
| **Language** | English / Português switch for the tools and the app |
| **Ryoku theme** | extra theme for Odysseus and all tool pages (GPL-3.0 art from the ryoku.dev project) |
| **Setup assistant** | step-by-step wizard for keys and services, with *Test* and *Skip* on every step (admins only) |
| **Reminders and jobs** | scheduled scripts (cron) that create Odysseus reminders: instalments and expenses, debts, study deadlines, flight delays, period/ovulation, workouts, daily ClickUp list, gallery sync, free-game alerts, pill reminder, **invoice search and reminders**, **calendar-gap alerts** (events mentioned in your email that are missing from the calendar), **nightly scan** (checks services, containers and tool pages; optional free Groq model summarises failures; Telegram alert only on failure) |
| **Core patches** | optional: an **Auto** model in the picker (fast vs thinking), sampling defaults, base persona, memory audit in batches, quieter email logs; applied by the installer, all-or-nothing, see `patches/README.md` |
| **Android app** | widgets, reminders with actions, native translator, calendar, quick voice task, fingerprint lock |

<p align="center"><img src="docs/img/prompts.png" alt="The Prompts tool" width="80%"></p>

</details>

## How it fits together

```
 Phone / browser ──HTTPS──▶ your proxy (Tailscale Serve, Caddy, nginx)
                                 │
                 ┌───────────────┼────────────────┐
                 ▼               ▼                ▼
            Odysseus       KIT tools (127.0.0.1)   Scheduled jobs
        + ody-extras.js    Hub :8792 · Translate   reminders, flights,
        (tabs, theme, bar)   :8791 · Canva :8793   study deadlines
```

The Android app is a shell around **your** Odysseus: it shows whatever your server serves. The KIT tabs appear once `ody-extras.js` and the tools are installed on that server.

## Choose how to use Odysseus (4 options)

| # | Option | What you get | Where |
|---|---|---|---|
| 1 | **Windows app (.exe)** | Desktop client with a setup wizard ("I have a server" / "I don't"), tray icon, auto-update | [Release 0.3.5](https://github.com/Canoruss/odysseus-kit/releases/tag/v1.8.0) |
| 2 | **Linux app (.AppImage / .deb)** | Same desktop client for Linux | [Release 0.3.5](https://github.com/Canoruss/odysseus-kit/releases/tag/v1.8.0) |
| 3 | **Android app (.apk)** | Mobile client, in-app updates | [Android 1.59](../../releases/tag/v1.8.0) / [docs/APK.md](docs/APK.md) |
| 4 | **Script install on a cloud server** | Full Odysseus + KIT in one command (Oracle Always Free, any Ubuntu/Debian VPS) | [Quick start](#quick-start) |

The apps need an Odysseus server (option 4, or your own). Source for the desktop client is in [`desktop/`](desktop/); to run the installer on your own PC use `install/install.sh --local`. Desktop actions (update, reload, change server) are in **Settings → System → Odysseus Desktop** and in the tray menu.

## Quick start

### Option A: free server in one command (Oracle Cloud Always Free)

Create an Ubuntu VM on Oracle's free tier, open ports 80 and 443, then run:

```bash
git clone https://github.com/Canoruss/odysseus-kit.git ~/odysseus-kit && bash ~/odysseus-kit/install/install.sh
```

It installs Docker, Odysseus 1.0.2, the KIT tools, the optional core patches and HTTPS (Caddy + sslip.io), then prints your address and admin password. `uninstall.sh` removes it. Step-by-step with screenshots of what to click: [docs/ORACLE.md](docs/ORACLE.md). The script never contacts the author's server and sends no telemetry.

### Option B: you already run Odysseus

**You need:** Linux, Python 3.11+, Odysseus running in Docker, and a way to reach it over HTTPS (for example [Tailscale](https://tailscale.com)). Details in [docs/INSTALL.md](docs/INSTALL.md).

```bash
git clone https://github.com/Canoruss/odysseus-kit.git ~/odysseus-kit && cd ~/odysseus-kit
python3 -I setup/wizard.py        # opens http://127.0.0.1:8790 and guides you step by step
bash scripts/start.sh             # starts the tools
```

For each service the wizard explains what it is, where to get the key, offers a **Test** button, and lets you **skip** it. Afterwards, load `ody-extras.js` into Odysseus as described in the install guide. Inside Odysseus the same wizard lives under **Tools → Setup**.

<p align="center"><img src="docs/img/wizard.png" alt="The setup wizard" width="70%"></p>

| Guide | Topic |
|---|---|
| [docs/INSTALL.md](docs/INSTALL.md) | full installation, ports, proxy, `ody-extras.js` |
| [docs/ORACLE.md](docs/ORACLE.md) | free Oracle Cloud server with one command (`install/install.sh`) |
| [docs/APK.md](docs/APK.md) | install or build the Android app |
| [docs/I18N.md](docs/I18N.md) | languages and adding translations |
| [docs/GLUCOSE.md](docs/GLUCOSE.md) | glucose tool and insulin calculator setup |

## Browser extension

A Chrome/Edge side panel that talks to your own server: chat with the current page or up to three tabs, a step-by-step **Page guide** (every action needs your approval), an **Agent mode** and a searchable history. Install steps, privacy and troubleshooting: **[docs/EXTENSION.md](docs/EXTENSION.md)**. Day-to-day instructions for every tool: **[docs/GUIDE.md](docs/GUIDE.md)**.

## Download the Android app

No compiling needed: download **[Odysseus-1.59.apk](https://github.com/Canoruss/odysseus-kit/releases/download/v1.8.0/Odysseus-1.59.apk)** ([SHA-256](https://github.com/Canoruss/odysseus-kit/releases/download/v1.8.0/SHA256SUMS)). Source and build guide: [`android/`](android/) and [docs/APK.md](docs/APK.md).

1. Download it on your phone and install it (allow "install unknown apps" when Android asks).
2. Open it, choose a language, enter your Odysseus address and tap **Test connection**.
3. Log in and follow **Tools → Setup**.

The app requires your own Odysseus server. Android updates depend on the configured server; they do not necessarily come from GitHub.

## Security and privacy

- Keys live only in `~/.config/odysseus-kit/*.env` (mode 600), never in the repository.
- Tools listen on `127.0.0.1` only. Publish them behind your proxy **with the same authentication as Odysseus**.
- Photo features (Idea Box screenshots, Gym progress/technique photos) try Groq vision first and fall back to Gemini; video stays on Gemini.
- AI features send text, audio or photos to the provider you choose (Groq, Gemini, DeepL…). Read their policies.
- Run `python3 scripts/scan.py` before publishing changes: it looks for secrets and personal data.

## Known limitations

- Pre-release, from a single installation: expect rough edges, especially on a fresh install.
- Some texts and defaults are Portuguese-first (certain news sources, `pt-PT` replies; reading SNS 24 SMS only works in Portugal).
- The Android app has only been tried on one phone and an emulator. Fastest dictation uses Google's speech recognizer; without it the app records and your server transcribes.
- Keys are entered in the wizard on the server; the app itself never asks for them.
- Free AI tiers have limits and can be slow or return errors at busy times.

## Health disclaimer

Glucose, Gym and medical reports are **support tools, not medical advice**. The insulin calculator ships without values and only works if you enter your doctor's values, at your own risk. See [docs/GLUCOSE.md](docs/GLUCOSE.md).

## Troubleshooting

| Symptom | Check |
|---|---|
| Tool tabs don't show in Odysseus | `ody-extras.js` is loaded in `index.html`; hard-refresh (Ctrl+F5 twice); in the app, close and reopen it |
| Tab opens blank or shows 502 | the tool isn't running: `bash scripts/start.sh`, then check the port table in the install guide |
| A tool says a key is missing | open **Tools → Setup**, enter the key and press **Test** |
| App can't connect | the address must be HTTPS and reachable from the phone (is Tailscale on?) |
| Page text is in the wrong language | *Settings → Appearance → Tools language* |

## Contributing

Issues and pull requests are welcome. Please run `python3 scripts/scan.py` before opening a PR, keep personal data out of commits, and add both English and Portuguese strings (see [docs/I18N.md](docs/I18N.md)).

## License

[AGPL-3.0](LICENSE), the same as Odysseus, of which this project is a derivative work. If you modify it and offer it as a service over a network, you must share your code. Attributions in [NOTICE.md](NOTICE.md).
