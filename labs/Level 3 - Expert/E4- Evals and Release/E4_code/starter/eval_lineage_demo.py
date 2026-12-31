from collections import defaultdict

def split(rows, cutoff):
    # TODO: Reject duplicate ids, group by lineage, partition by whole group and time.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    rows = [{"id":"a","group":"g1","day":1},
            {"id":"b","group":"g2","day":5},
            {"id":"c","group":"g3","day":2},
            {"id":"d","group":"g3","day":6}]
    print(split(rows,5))
