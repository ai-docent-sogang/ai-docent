// FE2 image experiment. Live and /api/turn use the same artwork/comparison IDs.
export function createArtworkImages({ preview, details, doc = document, fetchImpl = fetch, base = "" }) {
  let current = null, catalog = null, enabled = true, candidates = false, version = 0;
  function link(text, href) {
    const a = doc.createElement("a"); a.textContent = text;
    if (/^https:\/\//.test(href || "")) a.href = href;
    a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  }
  function figure(row, label) {
    const root = doc.createElement("figure"); root.className = "artwork-photo";
    const title = doc.createElement("figcaption"); title.textContent = label + " · " + row.title;
    root.appendChild(title);
    const message = doc.createElement("p"); message.className = "photo-unavailable";
    message.textContent = row.status === "commons_candidate" ? "Alternative image available in image settings." : "View this artwork on the museum website.";
    if (row.image_url) {
      const img = doc.createElement("img"); img.alt = row.title; img.loading = "lazy"; img.decoding = "async";
      img.src = base + row.image_url;
      img.addEventListener("error", () => { img.hidden = true; message.hidden = false; });
      message.hidden = true; root.appendChild(img);
    }
    root.appendChild(message);
    const credit = doc.createElement("p"); credit.className = "photo-credit";
    credit.textContent = row.image_url ? row.credit : [row.artist, row.collection].filter(Boolean).join(" · ");
    root.appendChild(credit); root.appendChild(link("Museum collection ↗", row.object_page_url));
    if (row.image_url && row.license_url) {
      root.appendChild(doc.createTextNode(" · ")); root.appendChild(link(row.image_license, row.license_url));
    }
    return root;
  }
  function render() {
    for (const root of [preview, details]) {
      root.replaceChildren(); root.hidden = !enabled || !current;
      if (root.hidden) continue;
      if (!catalog) {
        const p = doc.createElement("p"); p.textContent = "Artwork images are unavailable. Your conversation can continue.";
        root.appendChild(p); continue;
      }
      const art = catalog.artworks[current.artworkId], comparison = catalog.comparisons[current.comparisonId];
      if (art) root.appendChild(figure(art, "KOREAN ARTWORK"));
      if (comparison?.artwork_id === current.artworkId) root.appendChild(figure(comparison, "PAIRED WITH"));
      root.hidden = !root.children.length;
    }
  }
  async function load() {
    const request = ++version;
    try {
      const res = await fetchImpl(base + "/api/artwork-images" + (candidates ? "?include_candidates=true" : ""));
      if (!res.ok) throw new Error("catalog unavailable");
      const next = await res.json();
      if (!next?.artworks || !next?.comparisons) throw new Error("invalid catalog");
      if (request !== version) return; catalog = next;
    } catch { if (request !== version) return; catalog = null; }
    render();
  }
  return {
    show(artworkId, comparisonId = "") { current = artworkId ? { artworkId, comparisonId } : null; render(); if (current && !catalog) return load(); },
    setEnabled(value) { enabled = Boolean(value); render(); },
    setCandidates(value) { candidates = Boolean(value); return load(); },
    clear() { current = null; render(); },
  };
}
