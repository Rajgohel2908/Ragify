import docsData from "./docsData.json";

export interface DocHeading {
  id: string;
  text: string;
  level: number;
}

export interface DocItem {
  filename: string;
  title: string;
  slug: string;
  audience: string;
  status: string;
  tags: string[];
  order: number;
  read_time: string;
  hash: string;
  headings: DocHeading[];
  content: string;
}

export interface DocSearchResult {
  doc: DocItem;
  matches: string[];
}

const ALL_DOCS: DocItem[] = docsData as DocItem[];

export function getAllDocs(): DocItem[] {
  return ALL_DOCS;
}

export function getDocBySlug(slug: string): DocItem | undefined {
  return ALL_DOCS.find((doc) => doc.slug === slug);
}

export function searchDocs(query: string): DocSearchResult[] {
  const q = (query || "").trim().toLowerCase();
  if (!q) {
    return ALL_DOCS.map((doc) => ({ doc, matches: [] }));
  }

  const results: DocSearchResult[] = [];
  for (const doc of ALL_DOCS) {
    const matches: string[] = [];

    if (doc.title.toLowerCase().includes(q)) {
      matches.push(doc.title);
    }
    for (const h of doc.headings) {
      if (h.text.toLowerCase().includes(q)) {
        matches.push(h.text);
      }
    }
    const lines = doc.content.split("\n");
    for (const line of lines) {
      const clean = line.trim();
      if (clean && clean.toLowerCase().includes(q) && !matches.includes(clean)) {
        matches.push(clean.slice(0, 140));
        if (matches.length >= 3) break;
      }
    }

    if (
      matches.length > 0 ||
      doc.slug.toLowerCase().includes(q) ||
      doc.tags.some((t) => t.toLowerCase().includes(q))
    ) {
      results.push({ doc, matches });
    }
  }

  return results;
}
