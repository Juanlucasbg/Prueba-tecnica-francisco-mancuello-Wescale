import argparse
from forge.testkit import enqueue_all, load_briefs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", action="store_true")
    args = ap.parse_args()
    if args.seed:
        load_briefs()
    enqueue_all()
    print("enqueued a job for every brief")

if __name__ == "__main__":
    main()
