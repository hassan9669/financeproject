from datetime import date

from backend.data_sources import holdings13f


def sub(acc, cik, filed, period="30-JUN-2026", kind="13F-HR"):
    return {"ACCESSION_NUMBER": acc, "CIK": cik, "FILING_DATE": filed, "PERIODOFREPORT": period, "SUBMISSIONTYPE": kind}


def cover(name, amend="", report="13F HOLDINGS REPORT"):
    return {"FILINGMANAGER_NAME": name, "ISAMENDMENT": amend, "REPORTTYPE": report}


def test_pick_filings_keeps_one_original_report_per_filer():
    subs = [
        sub("a1", "1", "01-AUG-2026"),
        sub("a2", "1", "10-AUG-2026"),  # same filer, later: wins
        sub("b1", "2", "05-AUG-2026"),
        sub("c1", "3", "05-AUG-2026"),  # amendment
        sub("d1", "4", "05-AUG-2026"),  # notice only
        sub("e1", "5", "05-AUG-2026", period="31-MAR-2026"),  # late filing for an older quarter
    ]
    covers = {
        "a1": cover("Fund A"),
        "a2": cover("Fund A"),
        "b1": cover("Fund B"),
        "c1": cover("Fund C", amend="Y"),
        "d1": cover("Fund D", report="13F NOTICE"),
        "e1": cover("Fund E"),
    }
    period, filings = holdings13f.pick_filings(subs, covers)
    assert period == date(2026, 6, 30)
    assert filings == {"a2": (1, "Fund A"), "b1": (2, "Fund B")}


def test_holding_rows_keep_mapped_share_positions_only():
    def row(acc, cusip, kind="SH", putcall="", shares="10", value="1000"):
        return {
            "ACCESSION_NUMBER": acc,
            "CUSIP": cusip,
            "SSHPRNAMTTYPE": kind,
            "PUTCALL": putcall,
            "SSHPRNAMT": shares,
            "VALUE": value,
        }

    rows = [
        row("a2", "037833100"),
        row("a2", "037833100", putcall="Put"),
        row("a2", "037833100", kind="PRN"),
        row("a2", "999999999"),  # not mapped
        row("zz", "037833100"),  # filing not picked
    ]
    out = list(holdings13f.holding_rows(rows, {"a2": (1, "Fund A")}, {"037833100"}))
    assert out == [(1, "Fund A", "037833100", 10, 1000)]
