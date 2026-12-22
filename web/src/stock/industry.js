// Broad sector from the SEC's four-digit industry code (SIC). SIC is old and organises by what a company makes, so a
// few codes are lifted into the sectors investors use today (software and chips into Technology, drugs and medical
// devices into Health care, REITs into Real estate). The SEC's own industry name rides beside it.

const RULES = [
  // [low, high, sector]: first match wins, so specific ranges come before their division
  [2833, 2836, "Health care"], [3841, 3851, "Health care"], [8000, 8099, "Health care"], [5047, 5047, "Health care"],
  [3570, 3579, "Technology"], [3600, 3699, "Technology"], [3661, 3679, "Technology"], [7370, 7379, "Technology"],
  [3825, 3829, "Technology"],
  [4800, 4899, "Communications"], [2700, 2799, "Communications"], [7810, 7841, "Communications"],
  [4900, 4999, "Utilities"],
  [1300, 1399, "Energy"], [2900, 2999, "Energy"], [4610, 4619, "Energy"],
  [6798, 6798, "Real estate"], [6500, 6599, "Real estate"],
  [6000, 6799, "Financials"],
  [1000, 1499, "Materials"], [2600, 2699, "Materials"], [2800, 2899, "Materials"], [3300, 3399, "Materials"],
  [3700, 3799, "Industrials"], [3400, 3599, "Industrials"], [1500, 1799, "Industrials"], [4000, 4799, "Industrials"],
  [8700, 8799, "Industrials"], [7300, 7399, "Industrials"],
  [2000, 2199, "Consumer staples"], [5400, 5499, "Consumer staples"], [5140, 5149, "Consumer staples"],
  [2840, 2844, "Consumer staples"], [100, 999, "Consumer staples"],
  [5000, 5199, "Industrials"],
  [5200, 5999, "Consumer"], [7000, 7999, "Consumer"], [2200, 2599, "Consumer"], [3000, 3199, "Consumer"],
  [3800, 3899, "Industrials"], [8200, 8299, "Consumer"],
];

export function sectorOf(sic) {
  if (!sic) return null;
  const hit = RULES.find(([lo, hi]) => sic >= lo && sic <= hi);
  return hit ? hit[2] : null;
}
