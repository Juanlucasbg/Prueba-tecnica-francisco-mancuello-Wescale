"""Human review CLI — the approval gate.

Generation runs autonomously up to 'ready'. Going live (and spending money) is
deliberately a human action, performed here:

    python scripts/review.py list
    python scripts/review.py approve <item_id>
    python scripts/review.py reject  <item_id>
    python scripts/review.py publish <item_id>
"""
import argparse
import sys

from forge import items
from forge.publish import NotApprovedError, publish


def _list():
    rows = items.list_ready()
    if not rows:
        print("no items awaiting review")
        return
    print(f"{'id':>4}  {'niche/brief':>11}  {'model':>5}  {'cost':>6}  content")
    for r in rows:
        print(
            f"{r['id']:>4}  {r['brief_id']:>11}  {r['model'] or '-':>5}  "
            f"{(r['cost_usd'] or 0):>6.3f}  {r['content']}"
        )


def main():
    ap = argparse.ArgumentParser(description="Human review for generated items")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="show items awaiting review")
    for cmd, help_text in (
        ("approve", "mark a 'ready' item approved"),
        ("reject", "mark a 'ready' item rejected"),
        ("publish", "publish an approved item (spends money)"),
    ):
        p = sub.add_parser(cmd, help=help_text)
        p.add_argument("item_id", type=int)

    args = ap.parse_args()
    try:
        if args.cmd == "list":
            _list()
        elif args.cmd == "approve":
            items.approve(args.item_id)
            print(f"approved item {args.item_id}")
        elif args.cmd == "reject":
            items.reject(args.item_id)
            print(f"rejected item {args.item_id}")
        elif args.cmd == "publish":
            publish(args.item_id)
            print(f"published item {args.item_id}")
    except (NotApprovedError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
