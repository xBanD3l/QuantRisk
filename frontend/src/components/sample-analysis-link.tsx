import Link from "next/link";
import { BarChart3 } from "lucide-react";
import { Button } from "@/components/ui/button";

export function SampleAnalysisLink({ onClick }: { onClick?: () => void }) {
  return (
    <Button asChild>
      <Link href="/workstation/sample" onClick={onClick}>
        <BarChart3 className="h-4 w-4" aria-hidden="true" />
        View sample analysis
      </Link>
    </Button>
  );
}
