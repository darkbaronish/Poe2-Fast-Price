# Poe2-Fast-Price

Lightning fast local Path of Exile 2 price checker. Hover an item, press **Ctrl+C**, and its poe.ninja price appears next to your cursor.

- **Fast.** Prices come from a local file, so there is no web request when you press Ctrl+C.
- **Small.** One file, no overlay, no browser engine. Uses almost no memory or CPU.
- **Shows every version of a unique.** The price of your item's base is shown in bold; Runeforged, Runemastered and plain versions are listed below it.
- **Covers every poe.ninja PoE 2 category:** uniques, currency, omens, runes, essences, soul cores, fragments, idols, uncut and lineage gems, delirium, breach, expedition, verisium, forgemarks and precursor tablets (priced by rarity).

```
The Sentry
Gothic Quarterstaff: 0.00 div (~1 ex), 7062 listed
other versions:
Runemastered Gothic Quarterstaff: 0.66 div (~194 ex), 18 listed
Runeforged Gothic Quarterstaff: 0.12 div (~36 ex), 48 listed
```

Rare, magic and normal gear has no poe.ninja price, so nothing is shown for it.

## Windows

1. Download `poe2-price-windows.zip` from [Releases](../../releases/latest) and unzip it.
2. Run `install.bat`. It copies `poe2-price.exe` to `%LOCALAPPDATA%\poe2-price`, starts it, and adds it to Startup.
3. In game, hover an item and press Ctrl+C.

The game must run in **windowed fullscreen** (borderless), so the price box can appear on top of it.

- Stop: `"%LOCALAPPDATA%\poe2-price\poe2-price.exe" --quit`
- Remove: run `uninstall.bat`
- The exe is not code-signed, so SmartScreen may warn the first time: **More info → Run anyway**. You can also run `poe2_price_win.py` with Python 3.10+ instead; it only needs the standard library.

## Linux (KDE Plasma)

Needs KDE Plasma (Klipper), Python 3, `python-dbus` and `python-gobject` (PyGObject).

```sh
mkdir -p ~/.local/share/poe2-price ~/.config/systemd/user
cp poe2_price_core.py poe2_price_kde.py ~/.local/share/poe2-price/
cp packaging/linux/poe2-price.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now poe2-price.service
```

If you install from a fork, set `DEFAULT_REPO` in `poe2_price_core.py` to your fork, or set the `POE2_PRICE_REPO` environment variable (for example `Environment=POE2_PRICE_REPO=owner/repo` in the service).

Prices appear as KDE notifications. Plasma enables Do Not Disturb while a full-screen game has focus, so poe2-price sends critical notifications (Plasma shows those during Do Not Disturb by default) and closes them after 7 seconds.

`poe2_price_kde.py --test` looks up whatever is on the clipboard and prints the result.

## How prices are updated

poe.ninja asks desktop apps not to call its API from every user's machine. So clients never contact poe.ninja:

1. The [price data workflow](.github/workflows/data.yml) runs every 3 hours. It downloads every PoE 2 category from poe.ninja once and publishes `prices.json` to the [`data` release](../../releases/tag/data).
2. poe2-price downloads that file when its local copy is older than 24 hours.

To refresh now: `poe2-price.exe --update` or `poe2_price_kde.py --update`.

GitHub turns off scheduled workflows in public repositories after 60 days without activity. If prices stop updating, re-enable the workflow on the Actions tab.

## Building

Windows builds are made by the [release workflow](.github/workflows/release.yml) when a `v*` tag is pushed. To build locally:

```sh
pip install pyinstaller
pyinstaller --onefile --noconsole --name poe2-price poe2_price_win.py
```

## Running your own fork

The Windows build reads the repository name at build time, so a fork's releases download that fork's `prices.json`. Run the price data workflow once (Actions → price data → Run workflow) before the first release.

## Credits

Prices from [poe.ninja](https://poe.ninja). This project is not affiliated with or endorsed by Grinding Gear Games or poe.ninja.
