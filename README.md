# douyin-favorites-collector

Collect the signed-in Douyin web "favorites" (收藏) list with Playwright + a persistent Edge profile.

## How it works

Open `https://www.douyin.com/user/self?showTab=favorite_collection`, listen for the page-signed
`/aweme/v1/web/aweme/listcollection/` responses while scrolling to the bottom, and export
`collection-full.json` + `collection-full.txt`.

Notes:
- Favorites page caps at ~40 items per account; new favorites push old ones out. Compare
  `aweme_id` sets between snapshots instead of comparing counts.
- The API returns `create_time` (publish time), not favorite time; list order is newest-first.
- Use the `favorite_collection` tab key (not `collection`), otherwise you land on the works tab.

## Scripts

- `collect_all.py` — main collector (scroll to bottom, dump JSON/TXT).
- `login_collect.py` — wait for QR login then collect (`$showTab=collection`).
- `click_collect.py` / `probe.py` / `probe2.py` — probes used while reverse-engineering.

Persistent browser profile: `$HOME/.cache/video-dl/dy-profile`. Requires `playwright` and Edge.

## License

MIT
