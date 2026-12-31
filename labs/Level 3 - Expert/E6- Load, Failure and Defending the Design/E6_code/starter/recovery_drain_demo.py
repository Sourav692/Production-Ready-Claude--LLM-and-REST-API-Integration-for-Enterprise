from math import ceil

def drain_plan(backlog, capacity, live, margin, deadline_minutes):
    # TODO: Validate rates, reserve live traffic and margin, calculate drain time or hold/escalate.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    print(drain_plan(300,120,90,0,10))
    print(drain_plan(300,120,90,10,10))
    print(drain_plan(300,90,90,0,10))
