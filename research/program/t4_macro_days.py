"""T4: is the market's return higher on CPI, payrolls and FOMC days? Registered as T4a to T4d.

python -m research.program.t4_macro_days
"""

import pandas as pd

from research.common import FOMC_DATES
from research.program import data, ledger, panel, spy

COST = 1.0


def _dates(table: str) -> pd.DatetimeIndex:
    """'2017 0118 0215 ...' lines to dates."""
    out = [y + md for y, *mds in (ln.split() for ln in table.strip().splitlines()) for md in mds]
    return pd.DatetimeIndex(pd.to_datetime(out, format="%Y%m%d"))


CPI = _dates("""
2017 0118 0215 0315 0414 0512 0614 0714 0811 0914 1013 1115 1213
2018 0112 0214 0313 0411 0510 0612 0712 0810 0913 1011 1114 1212
2019 0111 0213 0312 0410 0510 0612 0711 0813 0912 1010 1113 1211
2020 0114 0213 0311 0410 0512 0610 0714 0812 0911 1013 1112 1210
2021 0113 0210 0310 0413 0512 0610 0713 0811 0914 1013 1110 1210
2022 0112 0210 0310 0412 0511 0610 0713 0810 0913 1013 1110 1213
2023 0112 0214 0314 0412 0510 0613 0712 0810 0913 1012 1114 1212
2024 0111 0213 0312 0410 0515 0612 0711 0814 0911 1010 1113 1211
2025 0115 0212 0312 0410 0513 0611""")
PAYROLLS = _dates("""
2017 0106 0203 0310 0407 0505 0602 0707 0804 0901 1006 1103 1208
2018 0105 0202 0309 0406 0504 0601 0706 0803 0907 1005 1102 1207
2019 0104 0201 0308 0405 0503 0607 0705 0802 0906 1004 1101 1206
2020 0110 0207 0306 0403 0508 0605 0702 0807 0904 1002 1106 1204
2021 0108 0205 0305 0402 0507 0604 0702 0806 0903 1008 1105 1203
2022 0107 0204 0304 0401 0506 0603 0708 0805 0902 1007 1104 1202
2023 0106 0203 0310 0407 0505 0602 0707 0804 0901 1006 1103 1208
2024 0105 0202 0308 0405 0503 0607 0705 0802 0906 1004 1101 1206
2025 0110 0207 0307 0404 0502 0606""")
FOMC = pd.DatetimeIndex(FOMC_DATES[FOMC_DATES < data.HOLDOUT_START])


def main():
    tests = {"T4a": CPI, "T4b": PAYROLLS, "T4c": FOMC, "T4d": CPI.union(PAYROLLS).union(FOMC)}
    ledger.require(tests)
    c = spy.closes()
    r, vol, res = spy.hold(c, 1), spy.trailing_vol(c, 1), {}
    banned = r.index.isin(tests["T4d"])
    print(f"other days: {r[~banned].mean():.2f} bps gross")
    for t, ev in tests.items():
        res[t] = panel.evaluate(r[r.index.isin(ev)], spy.matched_excess(r, vol, ev, banned), COST)
        print(f"{t}: {res[t][2]}")
    ledger.record(res)


if __name__ == "__main__":
    main()
