**English** | [Русский](README.ru.md)

# Larp Bot

A single-file Telegram game bot for group chats featuring an economy (`Lp`), mini-games, PvP, and passive income. Built with Python (`aiogram 3` + `SQLite`).

## Commands

### General
* `/larp` (or `ларп`) — claim Lp once an hour (with a chance for a random event or an extra roll without cooldown)
* `/profile` — view balance, stats, and cooldowns (yours, via reply, or `@username`)
* `/topLarp` — top 10 players in the chat
* `/menu` (`/commands`) — interactive inline menu to launch games and commands
* `/give` — transfer Lp to another player (`/give @username 50` or via reply)
* `/suggest <text>` — send a new event idea to the admin

### Upgrades
* `/boost` — permanent `/larp` booster (lvl 1: chance for x2, lvl 2: chance for x3)
* `/farm` — passive income farm (4 levels, accumulates Lp for up to 24 hours; uncollected Lp cannot be stolen)

### Casino
* `/mines <bet>` — 4×4 minesweeper with selectable mine count
* `/bj <bet>` (`/ochko`) — blackjack (21) against the dealer
* `/case` — basic and premium cases
* `/wheel <bet> <color>` (`/color`) — color roulette (`red`, `black`, `green`)
* `/dice <numbers 1–6> <bet>` — dice roll (pick 1–3 numbers, multipliers x4 / x2.5 / x1.8)
* `/tower <bet>` — tower or pyramid climb
* `/rope <bet>` — endless rope climb with a snap risk on each step

Most games accept `all` instead of a specific bet amount.

### PvP
* `/duel <bet>` — 1v1 duel (bet amount or `all`)
* `/rr <bet>` (`/roulette`) — Russian roulette for 2–4 players
* `/rob` — rob a player (via reply, `@username`, or `/rob random`); the victim gets a chance to catch the thief in a chase

### Admin
* `/allow [chat_id]` / `/unallow [chat_id]` / `/allowed` — manage the group whitelist
* `/add "Text" <bonus>` / `/events` / `/dele <id>` — manage random events
* `/lp <amount>` — add or remove Lp (for yourself, via reply, or `@username`)
* `/resett` — reset your own cooldowns
* `/ping` — API/DB latency, uptime, and active games
* `/stats` — group statistics (works in DMs)
* `/cleanstats` — remove inactive chats from the stats list
