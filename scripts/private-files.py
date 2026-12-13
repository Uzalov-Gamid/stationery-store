"""Права на новые данные покупателя при запуске из Finder, как в store.command."""

import os

os.umask(0o077)
