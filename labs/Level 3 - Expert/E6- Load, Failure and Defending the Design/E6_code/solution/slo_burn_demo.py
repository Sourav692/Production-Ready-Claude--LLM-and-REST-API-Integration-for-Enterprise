def burn(bad,total,target):
    if not 0 < target < 1 or not 0 <= bad <= total or total <= 0:
        raise ValueError("invalid SLI")
    return (bad/total)/(1-target)

def alert(short,long,target=0.999,threshold=14.4,minimum=100):
    for bad,total in (short,long):
        if not 0 <= bad <= total:
            raise ValueError("invalid counts")
    if min(short[1],long[1]) < minimum:
        return "insufficient"
    return "page" if all(burn(b,t,target) >= threshold for b,t in (short,long)) else "normal"

if __name__ == "__main__":
    print(round(burn(20,1000,0.999),1))
    print(alert((20,1000),(100,5000)))
    print(alert((0,1000),(100,5000)))
    print(alert((1,10),(100,5000)))
