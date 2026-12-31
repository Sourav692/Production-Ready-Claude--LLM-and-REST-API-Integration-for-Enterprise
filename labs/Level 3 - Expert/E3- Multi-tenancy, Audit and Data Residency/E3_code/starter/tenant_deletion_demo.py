def deletion_status(required, receipts):
    # TODO: Distinguish open, retained, and verified outcomes across required sinks.
    raise NotImplementedError("Complete the production lab exercise")

def restore(rows, deleted_tenants):
    # TODO: Suppress tombstoned tenants from restored data.
    raise NotImplementedError("Complete the production lab exercise")

if __name__ == "__main__":
    sinks = ["rows","cache","backup"]
    print(deletion_status(sinks,{"rows":"removed","cache":"removed","backup":"retained"})[0])
    print(restore([{"tenant":"A","id":1},{"tenant":"B","id":2}],{"A"}))
