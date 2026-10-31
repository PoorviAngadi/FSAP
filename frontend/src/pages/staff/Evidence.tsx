import { Fingerprint } from "lucide-react";
import { Card, ErrorNote, Loading, PageHeader } from "../../components/ui";
import { api, type Evidence } from "../../lib/api";
import { useLoad } from "../../lib/hooks";
import { EvidenceTable } from "./CaseDetail";

export function EvidenceVaultPage() {
  const { data, error, loading } = useLoad(() => api<Evidence[]>("/evidence?limit=500"));
  return (
    <>
      <PageHeader eyebrow="Investigation console" title="Evidence vault"
        subtitle="Every preserved file and text snapshot across all cases. Each has a SHA-256 fingerprint recorded at capture; “Verify hash” recomputes it and logs the check in the chain of custody." />
      <Card pad={false} title={<span className="inline-flex items-center gap-2"><Fingerprint className="h-4 w-4 text-indigo-600" />Write-once evidence store</span>}>
        <div className="p-4 pb-0"><ErrorNote>{error}</ErrorNote></div>
        {loading && !data ? <Loading /> : <EvidenceTable rows={data || []} showCase />}
      </Card>
    </>
  );
}
