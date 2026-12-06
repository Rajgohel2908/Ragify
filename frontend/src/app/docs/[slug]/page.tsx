import DocsPageLayout from "@/components/docs/DocsPageLayout";
import { getAllDocs } from "@/lib/docs";

export function generateStaticParams() {
  const docs = getAllDocs();
  return docs.map((doc) => ({ slug: doc.slug }));
}

export default function PublicDocsSlugPage({ params }: { params: { slug: string } }) {
  return <DocsPageLayout slug={params.slug} />;
}
