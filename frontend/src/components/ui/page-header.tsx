import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  className,
  children,
  level = 1,
}: {
  eyebrow?: string;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
  children?: ReactNode;
  /**
   * Heading level. Pages inside a project already have the project name as the
   * page's single `<h1>`, so their own header is an `<h2>`.
   */
  level?: 1 | 2;
}) {
  const Heading = (level === 2 ? "h2" : "h1") as "h1" | "h2";

  return (
    <header className={cn("flex flex-col gap-5", className)}>
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div className="min-w-0">
          {eyebrow ? (
            <p className="mb-2 font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
              {eyebrow}
            </p>
          ) : null}
          <Heading className="font-serif text-[2rem] leading-[1.08] tracking-[-0.03em] text-foreground md:text-[2.6rem]">
            {title}
          </Heading>
          {description ? (
            <p className="mt-2.5 max-w-2xl text-[13px] leading-relaxed text-muted">
              {description}
            </p>
          ) : null}
        </div>
        {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
      {children}
    </header>
  );
}
