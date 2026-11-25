// Political and legal risk themes by industry (SIC code). Deliberately speculative: each paragraph sketches how
// the policy fights around a sector could play out under either party, framed as possibilities, never as fact.
// The card that shows them adds the real bills, hearings and enforcement actions on record for the company.

const THEMES = [
  {
    key: "chips",
    match: (s) => s >= 3670 && s <= 3679,
    title: "Chips sit between AI rules and the China fight",
    text: "Semiconductors are caught in two of Washington's biggest fights at once. A Democratic-led Congress would likely push binding AI safety rules and limits on how frontier models are trained and sold, which could cool demand for the most advanced chips. A Republican-led Congress leans toward lighter AI rules but harder lines on China: wider export bans, tariffs on imported components and pressure to move production home. Subsidies for domestic fabs can be expanded, clawed back or tied to new conditions with each budget. Expect headline risk from hearings and executive orders well before any law passes.",
  },
  {
    key: "tech",
    match: (s) => (s >= 3570 && s <= 3579) || (s >= 7370 && s <= 7379),
    title: "Big tech faces pressure from both sides",
    text: "Tech companies draw fire from both parties for different reasons. A Democratic Congress would likely move on AI safety rules, a federal privacy law and tougher antitrust enforcement, any of which could slow launches, force costly compliance or block acquisitions. Republicans tend to favor lighter AI rules but push on content moderation, Section 230 and China exposure, including tariffs on imported hardware. Regulators abroad, especially in Europe, add fines and design mandates on their own schedule. The legal risk is a steady drip of investigations rather than one decisive event.",
  },
  {
    key: "pharma",
    match: (s) => s >= 2830 && s <= 2836,
    title: "Drug pricing is the swing factor",
    text: "Drug makers live and die by pricing policy. A Democratic Congress would likely widen Medicare price negotiation to more drugs and sooner after launch, squeezing revenue on top sellers. Republicans have pushed on pharmacy middlemen and foreign 'freeloading' on US prices instead, which could cut either way. Patent challenges, FDA staffing and approval speed, and tariffs on imported ingredients are live risks under any majority. A single negotiated price or rejected application can reset a stock overnight.",
  },
  {
    key: "devices",
    match: (s) => s >= 3841 && s <= 3851,
    title: "Device makers watch the FDA and tariffs",
    text: "Medical device makers depend on a predictable FDA and stable hospital budgets. Tighter safety rules after a recall, slower approvals from a stretched agency, or tariffs on components sourced abroad could all raise costs. Changes to Medicare reimbursement under either party flow straight into what hospitals will pay. Product liability suits are an ever-present legal risk.",
  },
  {
    key: "health",
    match: (s) => s === 6324 || (s >= 8000 && s <= 8099),
    title: "Health insurers and providers ride Medicare politics",
    text: "Insurers and providers are exposed to every change in federal health spending. A Democratic Congress would likely defend and expand ACA subsidies but scrutinize Medicare Advantage billing and insurer profits. A Republican Congress is more likely to trim subsidies and Medicaid funding, shrinking the insured pool. Annual Medicare rate decisions, billing investigations and false-claims suits are recurring legal and political risks.",
  },
  {
    key: "banks",
    match: (s) => (s >= 6020 && s <= 6099) || s === 6199 || s === 6211 || (s >= 6311 && s <= 6411),
    title: "Banks swing with capital rules and consumer protection",
    text: "Financial firms are highly sensitive to who runs the regulators. Democratic control usually means tougher capital requirements, a more aggressive consumer protection bureau and closer scrutiny of fees and mergers. Republican control tends to loosen capital rules and ease merger reviews, but can bring fights over crypto, debanking and state-level ESG rules. Enforcement fines and settlements remain a background legal risk under any administration.",
  },
  {
    key: "energy",
    match: (s) => (s >= 1220 && s <= 1389) || s === 2911 || (s >= 4610 && s <= 4619) || (s >= 4920 && s <= 4924),
    title: "Energy hinges on climate policy",
    text: "Oil, gas and coal producers face opposite futures depending on the majority. A Democratic Congress would likely push methane fees, tighter drilling permits on federal land and support for renewables that erode long-term demand, and windfall-profit taxes come up whenever prices spike. A Republican Congress tends to open leasing and speed permits, though tariffs and sanctions on producers abroad can swing prices either way. Environmental lawsuits and pipeline permitting fights are persistent legal risks.",
  },
  {
    key: "utilities",
    match: (s) => s >= 4900 && s <= 4991,
    title: "Utilities depend on clean-energy credits and regulators",
    text: "Utilities earn what regulators allow, so politics sets the ceiling. Democratic control favors clean-energy tax credits that fund new solar, wind and storage; a Republican majority could cut or phase out those credits, stranding planned projects. State rate cases, wildfire liability and grid reliability mandates add legal risk regardless of who holds Washington.",
  },
  {
    key: "autos",
    match: (s) => (s >= 3711 && s <= 3716) || (s >= 5510 && s <= 5599),
    title: "Carmakers are exposed to EV credits and tariffs",
    text: "Automakers face whiplash on electric vehicles and trade. A Democratic Congress would likely keep EV tax credits and tougher emissions rules; a Republican Congress is more likely to scrap credits and loosen emissions standards but raise tariffs on imported cars and parts. Recalls and safety investigations are a recurring legal risk.",
  },
  {
    key: "defense",
    match: (s) => (s >= 3720 && s <= 3729) || (s >= 3760 && s <= 3769) || s === 3812 || (s >= 3480 && s <= 3489),
    title: "Defense and aerospace follow the budget",
    text: "Defense and aerospace revenue tracks the federal budget. Republican majorities usually push defense spending up, while Democratic majorities are more likely to hold it flat and shift money elsewhere. Government shutdowns, continuing resolutions and contract protests can delay awards under either party, and export rules shape foreign sales. Contract-fraud investigations are a standing legal risk.",
  },
  {
    key: "transport",
    match: (s) => (s >= 4510 && s <= 4581) || (s >= 4011 && s <= 4013) || (s >= 4210 && s <= 4231),
    title: "Transport faces safety rules and labor politics",
    text: "Airlines, railroads and truckers are shaped by safety regulators and labor law. A Democratic Congress would likely back stricter safety rules, passenger refunds and union-friendly labor rules that raise costs; a Republican Congress tends to ease rules but may favor tariffs that dent freight volumes. Accident investigations can bring fines and new mandates quickly.",
  },
  {
    key: "consumer",
    match: (s) => (s >= 5200 && s <= 5999) || (s >= 2000 && s <= 2099) || s === 2111 || (s >= 2300 && s <= 2399),
    title: "Consumer companies watch tariffs and wages",
    text: "Retailers and consumer brands are exposed to trade and labor policy. Broad tariffs, more likely from a Republican administration, raise the cost of imported goods and squeeze margins or prices. A Democratic Congress would likely push a higher minimum wage and stronger labor protections, raising costs from the other side. Food, alcohol and tobacco makers also face health regulation that can shift sharply after an election.",
  },
  {
    key: "media",
    match: (s) => (s >= 4810 && s <= 4899) || (s >= 7810 && s <= 7841) || s === 2711,
    title: "Telecom and media face merger and content fights",
    text: "Telecom and media companies need regulators' blessing for deals and spectrum. Democratic regulators tend to push net neutrality and block consolidation; Republican regulators are friendlier to mergers but have turned on media companies over content and perceived bias. Spectrum auctions, broadcast license reviews and child-safety rules are live political risks.",
  },
  {
    key: "realestate",
    match: (s) => s === 6798 || (s >= 6500 && s <= 6599) || (s >= 1520 && s <= 1799),
    title: "Real estate rides rates and housing policy",
    text: "Real estate and builders depend on interest rates and housing policy. Pressure on the Federal Reserve from either party can move mortgage rates; a Democratic Congress would likely fund housing subsidies and tenant protections, while a Republican Congress may cut regulation but raise tariffs on lumber and materials. Zoning fights and tenant lawsuits are local but persistent legal risks.",
  },
  {
    key: "materials",
    match: (s) => (s >= 1000 && s <= 1099) || (s >= 3310 && s <= 3399) || (s >= 2800 && s <= 2829),
    title: "Materials swing with tariffs and environmental rules",
    text: "Miners, metal and chemical makers are exposed to trade and environmental policy. Tariffs on imported steel, aluminum and critical minerals, more likely under Republican leadership, can protect domestic producers but raise input costs for others. A Democratic Congress would likely tighten pollution and chemical-safety rules. Mine permits and contamination suits are long-running legal risks.",
  },
];

const GENERAL = {
  key: "general",
  title: "Exposure to the broad political cycle",
  text: "Every company is exposed to a few cross-cutting risks. Corporate tax rates tend to rise under Democratic majorities and fall under Republican ones; tariffs and trade disputes can raise costs or close markets with little warning; and government shutdowns or debt-ceiling standoffs can rattle the whole market. Industry-specific rules can shift quickly after any election.",
};

export function politicalTheme(sic) {
  return (sic != null && THEMES.find((t) => t.match(sic))) || GENERAL;
}
