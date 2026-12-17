#!/usr/bin/env python3
"""
Esporta i dati health Zepp in CSV/JSON.

  python zepp_export.py login                 # chiede email/password, salva il token
  python zepp_export.py summary --days 30     # passi + sonno -> zepp_summary.csv
  python zepp_export.py events all_day_stress --days 7   # dump JSON grezzo
  python zepp_export.py workouts
"""
import argparse
import csv
import getpass
import json
from datetime import date, datetime, timedelta

from zepp_client import ZeppClient, ZeppError, flatten_summary


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login")
    s = sub.add_parser("summary"); s.add_argument("--days", type=int, default=30)
    e = sub.add_parser("events"); e.add_argument("type"); e.add_argument("--days", type=int, default=7)
    sub.add_parser("workouts")
    a = p.parse_args()

    try:
        if a.cmd == "login":
            email = input("Email Zepp: ").strip()
            pwd = getpass.getpass("Password: ")
            c = ZeppClient().login(email, pwd)
            c.save()
            print(f"OK. user_id={c.user_id} api={c.api_base} (token salvato)")
            return

        c = ZeppClient.load()
        if a.cmd == "summary":
            end = date.today(); start = end - timedelta(days=a.days)
            days = c.daily_summary(start, end)
            with open("zepp_summary_raw.json", "w") as f:
                json.dump(days, f, indent=1)
            rows = [flatten_summary(d) for d in days]
            with open("zepp_summary.csv", "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=rows[0].keys() if rows else ["date"])
                w.writeheader(); w.writerows(rows)
            for r in rows[-7:]:
                print(r)
            print(f"\n{len(rows)} giorni -> zepp_summary.csv (+ zepp_summary_raw.json)")
        elif a.cmd == "events":
            end = datetime.now(); start = end - timedelta(days=a.days)
            j = c.events(a.type, start, end)
            fn = f"zepp_events_{a.type}.json"
            with open(fn, "w") as f:
                json.dump(j, f, indent=1)
            print(f"{len(j.get('items', []))} item -> {fn}")
        elif a.cmd == "workouts":
            j = c.workouts()
            with open("zepp_workouts.json", "w") as f:
                json.dump(j, f, indent=1)
            print("-> zepp_workouts.json")
    except FileNotFoundError:
        print("Nessun token salvato: esegui prima 'python zepp_export.py login'")
    except ZeppError as err:
        print("Errore:", err)


if __name__ == "__main__":
    main()
