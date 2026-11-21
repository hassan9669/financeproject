from backend.data_sources import segments

INSTANCE = """<?xml version="1.0"?>
<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
      xmlns:us-gaap="http://fasb.org/us-gaap/2025">
  {contexts}
  {facts}
</xbrl>"""


def ctx(cid, start, end, **dims):
    members = "".join(f'<xbrldi:explicitMember dimension="{d}">{m}</xbrldi:explicitMember>' for d, m in dims.items())
    seg = f"<segment>{members}</segment>" if members else ""
    return (f'<context id="{cid}"><entity><identifier scheme="x">1</identifier>{seg}</entity>'
            f"<period><startDate>{start}</startDate><endDate>{end}</endDate></period></context>")  # fmt: skip


def fact(cid, value):
    return f'<us-gaap:Revenues contextRef="{cid}" unitRef="usd">{value}</us-gaap:Revenues>'


def build():
    p = "srt:ProductOrServiceAxis"
    contexts = [
        ctx("t", "2025-01-01", "2025-12-31"),
        ctx("t0", "2024-01-01", "2024-12-31"),
        ctx("prod", "2025-01-01", "2025-12-31", **{p: "co:ProductsMember"}),
        ctx("phone", "2025-01-01", "2025-12-31", **{p: "co:PhoneMember"}),
        ctx("phone0", "2024-01-01", "2024-12-31", **{p: "co:PhoneMember"}),
        ctx("mac", "2025-01-01", "2025-12-31", **{p: "co:MacMember"}),
        ctx("svc", "2025-01-01", "2025-12-31", **{p: "co:ServicesMember"}),
        ctx("q", "2025-10-01", "2025-12-31", **{p: "co:PhoneMember"}),  # a quarter: ignored
        ctx(
            "x", "2025-01-01", "2025-12-31", **{p: "co:PhoneMember", "srt:StatementGeographicalAxis": "srt:AsiaMember"}
        ),
    ]
    facts = [fact("t", 100), fact("t0", 80), fact("prod", 70), fact("phone", 50), fact("phone0", 40),
             fact("mac", 20), fact("svc", 30), fact("q", 15), fact("x", 9)]  # fmt: skip
    return INSTANCE.format(contexts="".join(contexts), facts="".join(facts)).encode()


def test_parent_dropped_and_growth():
    out = segments.parse(build(), {"co:PhoneMember": "Phone"})
    assert out["total"] == 100 and out["period_end"] == "2025-12-31"
    (view,) = out["views"]
    names = [s["name"] for s in view["slices"]]
    assert names == ["Phone", "Services", "Mac"]  # "Products" (= Phone + Mac) is the parent, dropped
    assert view["slices"][0]["share"] == 0.5 and abs(view["slices"][0]["growth"] - 0.25) < 1e-9
    assert not view["overlaps"] and not view["partial"]


def test_humanize_and_tidy():
    assert segments.humanize("srt:AsiaPacificMember") == "Asia Pacific"
    assert segments.tidy("UNITED STATES") == "United States" and segments.tidy("EMEA") == "EMEA"
