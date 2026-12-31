def burn(bad,total,target):
    # TODO: Validate SLI counts and compute observed bad fraction divided by allowed fraction.
    raise NotImplementedError("Complete the production lab exercise")

def alert(short,long,target=0.999,threshold=14.4,minimum=100):
    # TODO: Check minimum event count, then require both windows to exceed the threshold.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    print(round(burn(20,1000,0.999),1))
    print(alert((20,1000),(100,5000)))
    print(alert((0,1000),(100,5000)))
    print(alert((1,10),(100,5000)))
