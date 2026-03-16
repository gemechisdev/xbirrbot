<div align="center">

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=32&pause=1000&color=A855F7&center=true&vCenter=true&width=600&lines=🚀+StarterBot;Modular+%7C+Professional+%7C+Extensible;Your+Telegram+Bot+Template+🤖" alt="StarterBot" />

<br/>

<!-- Badges -->
<p>
  <a href="https://github.com/gemechisdev/StarterBot/stargazers">
    <img src="https://img.shields.io/github/stars/gemechisdev/StarterBot?style=for-the-badge&logo=starship&color=f9e2af&logoColor=white&labelColor=1e1e2e" alt="Stars"/>
  </a>
  <a href="https://github.com/gemechisdev/StarterBot/network/members">
    <img src="https://img.shields.io/github/forks/gemechisdev/StarterBot?style=for-the-badge&logo=git&color=89dceb&logoColor=white&labelColor=1e1e2e" alt="Forks"/>
  </a>
  <a href="https://github.com/gemechisdev/StarterBot/blob/master/LICENSE">
    <img src="https://img.shields.io/github/license/gemechisdev/StarterBot?style=for-the-badge&color=cba6f7&logoColor=white&labelColor=1e1e2e" alt="License"/>
  </a>
  <a href="https://www.python.org/">
    <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=1e1e2e" alt="Python"/>
  </a>
  <a href="https://github.com/gemechisdev/StarterBot/commits/master">
    <img src="https://img.shields.io/github/last-commit/gemechisdev/StarterBot?style=for-the-badge&logo=github&color=a6e3a1&logoColor=white&labelColor=1e1e2e" alt="Last Commit"/>
  </a>
</p>

> **🚀 A professional, modular Telegram bot template** built with pyrotgfork — use it as a starting point for any Telegram bot project.

</div>

---

## ✨ Features

<div align="center">

| 🤖 Bot Framework | 🛡️ Security | ⚙️ Infrastructure |
|:-:|:-:|:-:|
| Auto-loading Plugins | Rate Limiting | MongoDB Integration |
| Inline Keyboard System | Flood Protection | Multi-language Support |
| Admin Decorators | GBan System | Connection Health Monitor |
| Modular Help System | Maintenance Mode | Optional Userbot |

</div>

---

## 🚀 Quick Start

### 🖥️ Local / VPS Setup

**Prerequisites:** `Python 3.10+`, `pip`

```bash
# 1 — Clone the repository
git clone https://github.com/gemechisdev/StarterBot && cd StarterBot

# 2 — Install Python dependencies
pip3 install -U -r requirements.txt

# 3 — Configure environment variables
cp .env.example .env
nano .env          # fill in your values (see table below)

# 4 — Run the bot
python -m StarterBot
```

---

## ⚙️ Configuration

Create a `.env` file by copying `.env.example` and filling in the values below.

| Variable | Required | Description |
|----------|:--------:|-------------|
| `API_ID` | ✅ | Telegram API ID — get from [my.telegram.org](https://my.telegram.org) |
| `API_HASH` | ✅ | Telegram API Hash — same source as above |
| `BOT_TOKEN` | ✅ | Bot token from [@BotFather](https://t.me/BotFather) |
| `MONGO_DB_URI` | ✅ | MongoDB connection URI ([MongoDB Atlas](https://cloud.mongodb.com)) |
| `LOGGER_ID` | ✅ | Telegram group/channel ID for bot logs |
| `OWNER_ID` | ✅ | Your Telegram user ID |
| `USERBOT_ENABLED` | ❌ | Set to `True` to enable optional userbot (default: `False`) |
| `STRING_SESSION` | ❌ | pyrotgfork string session (only needed if userbot is enabled) |
| `SUPPORT_CHANNEL` | ❌ | Support channel URL |
| `SUPPORT_CHAT` | ❌ | Support chat URL |

---

## 🎮 Available Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome message with inline buttons |
| `/help` | Modular help menu with categories |
| `/ping` | Check bot latency |
| `/id` | Get user or chat ID |
| `/settings` | Group settings panel |

---

## 🐳 Docker

```bash
docker build -t starterbot .
docker run --env-file .env starterbot
```

---

## 📁 Adding New Plugins

Create a new `.py` file in `StarterBot/plugins/tools/` and it will be auto-discovered:

```python
from pyrogram import filters
from StarterBot import app

@app.on_message(filters.command("hello"))
async def hello(client, message):
    await message.reply_text("Hello! 👋")
```

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](../LICENSE) file for details.

---

<div align="center">

Made with ❤️ by [**venopyX**](https://github.com/venopyX) &nbsp;|&nbsp; Maintained by [**gemechisdev**](https://github.com/gemechisdev)

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&size=14&pause=1000&color=CBA6F7&center=true&vCenter=true&width=500&lines=Thanks+for+using+StarterBot+🚀;Star+⭐+the+repo+if+you+like+it!;Open+source+%26+free+forever+💜" alt="Footer" />

</div>
