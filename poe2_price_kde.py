#!/usr/bin/env python3
"""poe2-price for Linux / KDE Plasma.

Press Ctrl+C on an item in Path of Exile 2 → Klipper emits clipboardHistoryUpdated over D-Bus →
the price shows as a KDE notification.

Plasma turns on Do Not Disturb while a full-screen app has focus, which hides normal notifications.
Critical notifications are still shown (Plasma's default "CriticalInDndMode"), but they do not expire,
so this script sends critical notifications and closes them itself after a few seconds.

Needs: python-dbus, python-gobject (PyGObject), Klipper (part of Plasma).

  poe2_price_kde.py            listen (run this from the systemd user service)
  poe2_price_kde.py --update   download prices now
  poe2_price_kde.py --test     look up the current clipboard once and print the result
"""
import os, sys, threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import poe2_price_core as core  # noqa: E402

CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'poe2-price')
PRICES = os.path.join(CACHE, 'prices.json')
SHOW_MS = 7000
DB = core.PriceDB(PRICES)


def listen():
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    notif = dbus.Interface(bus.get_object('org.freedesktop.Notifications', '/org/freedesktop/Notifications'),
                           'org.freedesktop.Notifications')
    state = {'last': None, 'nid': 0, 'gen': 0}

    def klipper():
        return dbus.Interface(bus.get_object('org.kde.klipper', '/klipper'), 'org.kde.klipper.klipper')

    def on_update(*_):
        try:
            text = str(klipper().getClipboardContents())
        except Exception as e:
            print('cannot read Klipper:', e, file=sys.stderr)
            return
        if text == state['last'] or not text.startswith('Item Class:'):
            state['last'] = text
            return
        state['last'] = text
        try:
            res = core.lookup(text, DB.get())
        except Exception as e:
            res = ('poe2-price', [(f'error: {e}', False, True)])
        if not res:
            return
        title, lines = res
        print(title, '|', core.to_plain(lines), flush=True)
        nid = int(notif.Notify('poe2-price', dbus.UInt32(state['nid']), 'poe2-price', title, core.to_html(lines),
                               [], {'urgency': dbus.Byte(2), 'transient': dbus.Boolean(True),
                                    'desktop-entry': 'poe2-price', 'x-kde-display-appname': 'poe2-price'},
                               SHOW_MS))
        state['nid'] = nid
        state['gen'] += 1
        gen = state['gen']

        def close():
            if state['gen'] == gen:      # don't close a newer notification
                try:
                    notif.CloseNotification(dbus.UInt32(nid))
                except Exception:
                    pass
                state['nid'] = 0
            return False
        GLib.timeout_add(SHOW_MS, close)

    bus.add_signal_receiver(on_update, signal_name='clipboardHistoryUpdated',
                            dbus_interface='org.kde.klipper.klipper')
    threading.Thread(target=DB.get, daemon=True).start()   # warm up prices in the background
    print('listening', flush=True)
    GLib.MainLoop().run()


if __name__ == '__main__':
    arg = sys.argv[1] if len(sys.argv) > 1 else ''
    if arg == '--update':
        d = core.download(PRICES)
        print(f"{d['league']}: {len(d['uniques'])} uniques, {len(d['exchange'])} exchange items")
    elif arg == '--test':
        import subprocess
        t = subprocess.run(['qdbus6', 'org.kde.klipper', '/klipper', 'getClipboardContents'],
                           capture_output=True, text=True).stdout
        res = core.lookup(t, DB.get())
        print(res and f'{res[0]} | {core.to_plain(res[1])}')
    else:
        listen()
