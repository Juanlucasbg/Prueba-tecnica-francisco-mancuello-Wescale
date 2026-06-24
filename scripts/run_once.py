from forge.queue import claim_job
from forge.worker import process

def main():
    job_id = claim_job()
    if job_id is None:
        print("no pending jobs")
        return
    process(job_id)
    print("processed job", job_id)

if __name__ == "__main__":
    main()
