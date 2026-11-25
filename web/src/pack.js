// Packs the sheets of any `.pack` grid like a masonry wall: each sheet takes exactly its own height and the next
// one slides up under it, so a short sheet beside a tall one no longer leaves a hole or stretches empty.
// The grid runs on 1px rows and every child spans its measured height plus the gap; DOM (reading) order is kept.
// With one column (phones) the grid falls back to plain flow. Until a grid is measured it stays a normal grid,
// so nothing can overlap if this never runs.

const GAP = 24;

function packGrid(grid) {
  const columns = getComputedStyle(grid).gridTemplateColumns.split(" ").filter(Boolean).length;
  const kids = [...grid.children];
  if (columns < 2) {
    delete grid.dataset.packed;
    for (const k of kids) k.style.gridRowEnd = "";
    return;
  }
  grid.dataset.packed = ""; // packed CSS first, so each child is measured at its own height, not stretched
  for (const k of kids) k.style.gridRowEnd = `span ${Math.ceil(k.getBoundingClientRect().height) + GAP}`;
}

export function startPacking() {
  const watched = new WeakSet();
  // a child's height changes (data lands, a list expands) or the grid's width changes (column count): repack
  const ro = new ResizeObserver((entries) => {
    const grids = new Set();
    for (const e of entries) {
      const g = e.target.classList.contains("pack") ? e.target : e.target.parentElement;
      if (g?.classList.contains("pack")) grids.add(g);
    }
    grids.forEach(packGrid);
  });
  const watch = (el) => {
    if (watched.has(el)) return;
    watched.add(el);
    ro.observe(el);
  };
  let queued = false;
  const scan = () => {
    queued = false;
    for (const g of document.querySelectorAll(".pack")) {
      watch(g);
      for (const k of g.children) watch(k);
    }
  };
  new MutationObserver(() => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(scan);
    }
  }).observe(document.body, { childList: true, subtree: true });
  scan();
}
