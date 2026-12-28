import { Suspense } from "react";
import { AnalysisWorkstation } from "@/components/analysis-workstation";

export default function WorkstationPage() {
  return (
    <Suspense>
      <AnalysisWorkstation />
    </Suspense>
  );
}
