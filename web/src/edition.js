// True in the public build (vite --mode public), which has no live prices, analyst estimates or short interest
export const PUBLIC = import.meta.env.MODE === "public";
