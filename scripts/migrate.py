import glob, os
from pathlib import Path
import psycopg

ROOT = Path(__file__).resolve().parents[1]

def main():
    dsn = os.environ["DATABASE_URL"]
    with psycopg.connect(dsn, autocommit=True) as conn:
        for f in sorted(glob.glob(str(ROOT / "migrations" / "*.sql"))):
            conn.execute(Path(f).read_text())
            print("applied", os.path.basename(f))

if __name__ == "__main__":
    main()
