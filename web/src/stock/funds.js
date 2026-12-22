// What the big index funds track, in plain words: the index, how it began, how it is built and kept current.
// Written by hand from the index providers' public methodology; dates are the index's own launch, not the fund's.
// A fund not listed here still gets a fund page, with its name.

const INDEX = {
  sp500: {
    name: "S&P 500",
    what: "The 500 or so largest US companies chosen by a committee, weighted by the value of their shares that trade freely. It covers about 80% of the value of the US stock market, which is why it is the usual stand-in for \"the market\".",
    history: [
      ["1923", "Standard Statistics starts a weekly index of 233 US companies."],
      ["1957", "On March 4 it becomes the S&P 500, computed daily with 500 companies."],
      ["1993", "SPY, the first US-listed exchange-traded fund, launches to track it."],
      ["2012", "S&P Dow Jones Indices forms and takes over its upkeep."],
    ],
    how: [
      "A committee at S&P Dow Jones Indices picks members; there is no automatic top-500 cut.",
      "To join, a company must be US-based, large enough by market value, liquid, mostly free-floating, and profitable over its last four quarters combined and in the latest quarter.",
      "Each company counts in proportion to its float-adjusted market value, so the largest firms move it most.",
      "Weights are rebalanced quarterly, on the third Friday of March, June, September and December; members can change at any time.",
    ],
  },
  ndx: {
    name: "Nasdaq-100",
    what: "The 100 largest companies listed on the Nasdaq stock market, excluding banks and other financial companies. It leans heavily toward technology, communications and consumer companies.",
    history: [
      ["1985", "Nasdaq launches the Nasdaq-100 on January 31, alongside a separate financial index."],
      ["1999", "QQQ launches in March to track it and becomes one of the most traded funds in the world."],
      ["2023", "A special rebalance in July trims the weight of the largest members."],
    ],
    how: [
      "Membership is rule-based: the largest eligible non-financial companies listed on Nasdaq, by market value.",
      "It is weighted by market value with caps, so no single company or group of the largest companies can dominate past set limits.",
      "Members are reviewed once a year in December; weights are rebalanced quarterly, with special rebalances when the caps are breached.",
    ],
  },
  dow: {
    name: "Dow Jones Industrial Average",
    what: "Thirty large, well-known US companies, averaged by their share price rather than their size. The oldest US stock index still in use.",
    history: [
      ["1896", "Charles Dow publishes the first average on May 26, with 12 industrial companies."],
      ["1928", "It grows to 30 companies, the number it still has."],
      ["1998", "DIA launches to track it."],
    ],
    how: [
      "A committee at S&P Dow Jones Indices picks the members, aiming for leading companies across the economy except transport and utilities.",
      "It is price-weighted: a $400 stock moves it far more than a $40 stock, whatever the companies' size.",
      "A divisor is adjusted after splits and member changes so the level does not jump for reasons unrelated to prices.",
    ],
  },
  r2000: {
    name: "Russell 2000",
    what: "About 2,000 smaller US companies: the bottom two-thirds of the Russell 3000 by size. The standard gauge of US small caps.",
    history: [
      ["1984", "The Frank Russell Company launches its US indices, the Russell 2000 among them."],
      ["2000", "IWM launches to track it."],
    ],
    how: [
      "Membership is rule-based: companies are ranked by total market value once a year and those ranked roughly 1,001 to 3,000 form the index.",
      "It is weighted by float-adjusted market value.",
      "The annual reconstitution takes effect at the end of June, one of the heaviest trading days of the year.",
    ],
  },
  total: {
    name: "the total US stock market",
    what: "Nearly every listed US company, large and small, weighted by market value. Large companies still dominate, but small and mid-sized ones are included.",
    history: [],
    how: [
      "The fund tracks a broad index (CRSP or S&P) that includes almost all US-listed common stocks.",
      "Each company counts in proportion to its market value, so the result moves much like the S&P 500 with a small-cap tilt.",
    ],
  },
};

const FUNDS = {
  SPY: "sp500", VOO: "sp500", IVV: "sp500", SPLG: "sp500", RSP: null,
  QQQ: "ndx", QQQM: "ndx",
  DIA: "dow",
  IWM: "r2000", VTWO: "r2000",
  VTI: "total", ITOT: "total", SCHB: "total",
};

export const fundIndex = (ticker) => INDEX[FUNDS[ticker?.toUpperCase()]] ?? null;

// Market-wide news about how stocks trade or how indices are built: trading hours, index membership and rebalancing
export const STRUCTURE_NEWS = /\b(23\/5|24\/5|24-hour trading|overnight trading|extended[- ]hours|trading hours|round-the-clock|rebalanc\w*|reconstitut\w*|added to the (s&p|nasdaq|dow)|join(s|ing)? the (s&p|nasdaq-100|dow)|index inclusion|removed from the (s&p|nasdaq|dow)|circuit breaker|tick size|settlement cycle|t\+1|market structure)\b/i;
