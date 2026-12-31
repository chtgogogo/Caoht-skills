import json, sys, csv
from pathlib import Path
out = Path(sys.argv[2])
store = json.loads(out.read_text(encoding="utf8")) if out.is_file() else {}
with open(sys.argv[1], "r", encoding="utf8") as src:
    for i, row in enumerate(csv.DictReader(src), 2):
        try:
            amt = int(row["amount"])
            if amt <= 0: raise ValueError()
        except ValueError:
            print("跳过", i)
            continue
        store[row["voucher"]] = amt
out.write_text(json.dumps(store), encoding="utf8")
print("合计", sum(store.values()))
