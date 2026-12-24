"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ReportView } from "@/components/report";
import { ErrorNote, Loading, Page } from "@/components/ui";
import type { Report } from "@/lib/api";
import { useApi } from "@/lib/hooks";

function Inner() {
  const params = useSearchParams();
  const id = params.get("id");
  const { data, error, reload } = useApi<Report>(id ? `/research/runs/${id}` : null);
  const [report, setReport] = useState<Report | null>(null);
  useEffect(() => setReport(data), [data]);
  if (report) return <ReportView report={report} onChange={setReport} asked={params.get("ask") === "space"} />;
  return (
    <Page title="Report" back={{ href: "/research", label: "Research" }}>
      {error || !id ? <ErrorNote retry={reload}>{error || "No report was chosen."}</ErrorNote> : <Loading label="Opening the report" shape="report" />}
    </Page>
  );
}

export default function ReportPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Inner />
    </Suspense>
  );
}
