"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowRight, ChartNoAxesCombined, PieChart } from "lucide-react";
import { AnalysisResults } from "@/components/analysis-workstation";
import { PortfolioPanel } from "@/components/portfolio-panel";
import { Button } from "@/components/ui/button";
import type { AnalysisResponse, ModelResult } from "@/lib/types";
import stockFixture from "./stock.json";
import portfolio from "./portfolio.json";

// JSON inference adds optional undefined keys for metadata unique to other models.
const stock: AnalysisResponse = {
  ...stockFixture,
  model_results: stockFixture.model_results.map((result) => ({
    ...result,
    metadata: result.metadata as ModelResult["metadata"]
  }))
};

export default function SamplePage() {
  const [showPortfolio, setShowPortfolio] = useState(false);

  return (
    <>
      <div className="sticky top-0 z-20 flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-teal/40 bg-panel px-5 py-2 text-sm lg:px-7 lg:py-3">
        <strong className="text-teal">Sample data</strong>
        <p className="order-last w-full text-xs text-body-secondary sm:order-none sm:w-auto sm:text-sm">
          Not real market data. Not investment advice.
        </p>
        <Button asChild size="sm" className="ml-auto">
          <Link href="/workstation">
            Run a real analysis <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </Button>
      </div>
      <div className="p-5 lg:p-7">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex gap-1 rounded-lg border border-line bg-panel p-1" role="group" aria-label="Sample analysis">
            <Button variant={showPortfolio ? "ghost" : "primary"} aria-pressed={!showPortfolio} onClick={() => setShowPortfolio(false)}>
              <ChartNoAxesCombined className="h-4 w-4" aria-hidden="true" />
              Single stock
            </Button>
            <Button variant={showPortfolio ? "primary" : "ghost"} aria-pressed={showPortfolio} onClick={() => setShowPortfolio(true)}>
              <PieChart className="h-4 w-4" aria-hidden="true" />
              Portfolio
            </Button>
          </div>
          <p className="max-w-lg text-sm leading-5 text-muted">
            Fictional results are never saved or counted in forecast accuracy. Run a real analysis to export a PDF or ask the committee.
          </p>
        </div>
        <div className="mt-5 space-y-8 [container-type:inline-size]">
          {showPortfolio ? <PortfolioPanel result={portfolio} sample /> : <AnalysisResults analysis={stock} sample />}
        </div>
      </div>
    </>
  );
}
