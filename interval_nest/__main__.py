# -*- coding: utf-8 -*-
"""CLI: python -m interval_nest [--once] [--no-mail]"""
from __future__ import annotations

import argparse

from interval_nest.engine import run_loop, run_once


def main() -> None:
    p = argparse.ArgumentParser(description="Interval-nest alerts (not orders).")
    p.add_argument("--once", action="store_true", help="run a single scan")
    p.add_argument("--no-mail", action="store_true", help="do not send email")
    p.add_argument("--interval", type=int, default=15, help="loop seconds")
    args = p.parse_args()
    mail = not args.no_mail
    if args.once:
        run_once(mail=mail)
    else:
        run_loop(interval_sec=args.interval, mail=mail)


if __name__ == "__main__":
    main()
