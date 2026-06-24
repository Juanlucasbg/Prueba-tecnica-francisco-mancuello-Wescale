QA_THRESHOLD = 0.5

def check(item):
    return (item.get("score") or item.get("self_confidence") or 0) >= QA_THRESHOLD
