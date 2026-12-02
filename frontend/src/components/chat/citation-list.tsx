"use client";

import { useState } from "react";
import { ArrowUpRight, ChevronsDownUp, ChevronsUpDown, Quote } from "lucide-react";

import type { Citation } from "@/lib/types";
import { cn, lineLabel, truncate } from "@/lib/utils";

export function CitationList({
  citations,
  onOpen,
}: {
  citations: Citation[];
  onOpen: (citation: Citation) => void;
}) {
  const [showAll, setShowAll] = useState(false);
  if (citations.length === 0) return null;

  const collapsed = citations.length > 4 && !showAll;
  const visible = collapsed ? citations.slice(0, 4) : citations;

  return (
    <section className="mt-3.5" aria-label="Sources for this answer">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/25 bg-accent/10 px-2 py-0.5">
          <Quote className="h-2.5 w-2.5 text-accent" />
          <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-accent">
            Sources
          </span>
          <span className="font-mono text-[9px] text-accent/70">
            {citations.length}
          </span>
        </span>
        <span className="text-[10px] text-faint">
          each one verified against a stored chunk
        </span>
        {citations.length > 4 ? (
          <button
            type="button"
            onClick={() => setShowAll((value) => !value)}
            className="ml-auto inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] text-muted transition-colors hover:bg-surface-2/60 hover:text-foreground"
          >
            {showAll ? (
              <>
                <ChevronsDownUp className="h-3 w-3" />
                Show fewer
              </>
            ) : (
              <>
                <ChevronsUpDown className="h-3 w-3" />
                All {citations.length}
              </>
            )}
          </button>
        ) : null}
      </div>

      <div className="mt-2 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
        {visible.map((citation) => (
          <button
            key={citation.marker}
            type="button"
            id={`citation-${citation.marker}`}
            onClick={() => onOpen(citation)}
            className={cn(
              "group relative flex items-start gap-2.5 overflow-hidden rounded-xl border border-line/80 bg-canvas/40 py-2.5 pl-3 pr-2.5 text-left transition-colors",
              "hover:border-accent/35 hover:bg-surface-2/50",
              "focus-visible:border-accent/50 focus-visible:outline-none",
            )}
            aria-label={`Open source ${citation.marker}: ${citation.filename} at ${lineLabel(
              citation.start_line,
              citation.end_line,
              citation.page_number,
            )}`}
          >
            <span
              aria-hidden="true"
              className="absolute inset-y-0 left-0 w-[2px] bg-accent/0 transition-colors group-hover:bg-accent/70"
            />
            <span className="mt-0.5 flex h-5 shrink-0 items-center rounded-md border border-accent/25 bg-accent/10 px-1.5 font-mono text-[9px] text-accent">
              {citation.marker}
            </span>
            <span className="min-w-0 flex-1">
              <span className="flex items-baseline gap-1.5">
                <span className="truncate text-[11.5px] font-medium text-foreground">
                  {citation.filename}
                </span>
                <span className="shrink-0 font-mono text-[9px] text-faint">
                  {lineLabel(
                    citation.start_line,
                    citation.end_line,
                    citation.page_number,
                  )}
                </span>
              </span>
              <span className="mt-0.5 block truncate font-mono text-[9px] text-faint/85">
                {citation.file_path}
              </span>
              <span className="mt-1.5 block text-[10px] leading-relaxed text-muted">
                {truncate(citation.snippet.replace(/\s+/g, " "), 180)}
              </span>
            </span>
            <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-faint/70 transition-colors group-hover:text-accent" />
          </button>
        ))}
      </div>
    </section>
  );
}
