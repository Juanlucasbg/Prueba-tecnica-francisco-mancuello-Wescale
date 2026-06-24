from .db import connect
from .llm_stub import generate as llm_generate

def run_generation(brief):
    out = llm_generate(brief["prompt"], model="big")
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO items (brief_id, content, score, status) "
            "VALUES (%s, %s, %s, 'new') RETURNING id",
            (brief["id"], out["content"], out["self_confidence"]),
        ).fetchone()
        conn.commit()
    return {"item_id": row["id"], **out}
