"""
Entry point of the backend bundled inside the desktop app.

The desktop shell (desktop/src-tauri) starts this program, waits for the
line ``AIRCROP_READY <port>`` on its output, then opens http://127.0.0.1:<port>/.
When the shell exits (its end of our stdin closes), this process exits too,
so no orphan server is left running.

Run it by hand for testing:  python -m desktop.launcher
"""

import os
import socket
import sys
import threading


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _exit_with_parent():
    try:
        while sys.stdin.read(1024):
            pass
    except (OSError, ValueError):
        pass
    os._exit(0)


def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings_desktop')
    # HTTPS (weather, Gemini, the cloud) with the bundled certificate list:
    # a frozen app can't rely on the computer having one Python can find.
    import certifi

    os.environ.setdefault('SSL_CERT_FILE', certifi.where())
    import django

    django.setup()
    from django.core.management import call_command

    call_command('migrate', interactive=False, verbosity=0)

    from waitress import create_server

    from config.wsgi import application
    from sync import agent

    port = int(os.environ.get('AIRCROP_PORT') or _free_port())
    server = create_server(application, host='127.0.0.1', port=port, threads=8)
    agent.start()
    if os.environ.get('AIRCROP_WATCH_STDIN', '1') == '1' and not sys.stdin.isatty():
        threading.Thread(target=_exit_with_parent, daemon=True).start()
    print(f'AIRCROP_READY {port}', flush=True)
    server.run()


if __name__ == '__main__':
    main()
