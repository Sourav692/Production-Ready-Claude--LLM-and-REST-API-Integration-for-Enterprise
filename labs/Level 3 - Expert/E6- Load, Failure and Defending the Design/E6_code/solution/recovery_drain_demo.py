from math import ceil

def drain_plan(backlog, capacity, live, margin, deadline_minutes):
    values = (backlog,capacity,live,margin,deadline_minutes)
    if any(type(n) is not int or n < 0 for n in values):
        raise ValueError("nonnegative integer inputs required")
    spare = max(0,capacity-live-margin)
    if backlog == 0:
        return {"rate":0,"minutes":0,"decision":"complete"}
    if spare == 0:
        return {"rate":0,"minutes":None,"decision":"hold"}
    minutes = ceil(backlog/spare)
    return {"rate":spare,"minutes":minutes,
            "decision":"drain" if minutes <= deadline_minutes else "escalate"}

if __name__ == "__main__":
    print(drain_plan(300,120,90,0,10))
    print(drain_plan(300,120,90,10,10))
    print(drain_plan(300,90,90,0,10))
