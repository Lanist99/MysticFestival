# MysticFestival

Mystic Festival — Ticket Watcher Bot

This bot watches the Mystic Festival 2027 page on eBilet and posts to a Telegram group whenever something changes. The main goal is to catch the moment 1-day tickets go on sale.

How it works
 - Every ~5 minutes, GitHub Actions runs the check.py script automatically.
 - The script opens the festival page and reads the ticket list (each ticket's name and price).
 - It compares that list with the one from the previous check, which is stored in state.json.
 - If something changed, the bot sends a message to the Festival Telegram group:
