"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  Quote,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { CitationList } from "@/components/chat/citation-list";
import { IntelligenceCitations } from "@/components/chat/intelligence-citations";
import { MarkdownAnswer } from "@/components/chat/markdown-answer";
import { RikaAvatar } from "@/components/ui/brand";
import { useToast } from "@/components/ui/toast";
import type {
  ChatIntelligenceItem,
  Citation,
  MessageRole,
} from "@/lib/types";
import { cn, copyText, formatTime, pluralize } from "@/lib/utils";

export interface ChatThreadMessage {
  id: string;
  role: MessageRole;
  content: string;
  citations: Citation[];
  intelligence?: ChatIntelligenceItem[];
  createdAt: string;
  streaming?: boolean;
  error?: string;
  warnings?: string[];
  grounded?: boolean;
  retrievedChunks?: number;
}

function TypingDots() {
  return (
    <span className="inline-flex items-center gap-1">
      {[0, 1, 2].map((index) => (
        <span
          key={index}
          className="h-1.5 w-1.5 animate-[pulse-soft_1.4s_ease-in-out_infinite] rounded-full bg-accent"
          style={{ animationDelay: `${index * 180}ms` }}
        />
      ))}
    </span>
  );
}

function MetaChip({
  tone,
  children,
  title,
}: {
  tone: "success" | "warning" | "accent" | "muted";
  children: React.ReactNode;
  title?: string;
}) {
  const tones = {
    success: "border-success/25 bg-success/10 text-success",
    warning: "border-warning/25 bg-warning/10 text-warning",
    accent: "border-accent/25 bg-accent/10 text-accent",
    muted: "border-line bg-surface-2/60 text-muted",
  } as const;

  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.12em]",
        tones[tone],
      )}
    >
      {children}
    </span>
  );
}

export function ChatMessageView({
  message,
  projectId,
  onOpenCitation,
}: {
  message: ChatThreadMessage;
  projectId: string;
  onOpenCitation: (citation: Citation) => void;
}) {
  const { toast } = useToast();
  const [copied, setCopied] = useState(false);

  if (message.role === "user") {
    return (
      <div className="flex animate-[fade-up_180ms_ease-out_both] flex-col items-end gap-1.5">
        <div className="max-w-[85%] rounded-[18px] rounded-br-md border border-accent/25 bg-[linear-gradient(158deg,rgba(141,184,255,0.16),rgba(141,184,255,0.06))] px-4 py-2.5 text-[13px] leading-relaxed text-foreground shadow-[0_12px_30px_-24px_rgba(141,184,255,0.8)]">
          <p className="whitespace-pre-wrap break-words">{message.content}</p>
        </div>
        <p className="pr-1 font-mono text-[9px] uppercase tracking-[0.1em] text-faint">
          You · {formatTime(message.createdAt)}
        </p>
      </div>
    );
  }

  const copy = async () => {
    const done = await copyText(message.content);
    if (done) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } else {
      toast({ title: "Could not copy the answer", tone: "error" });
    }
  };

  const unanswered = message.grounded === false && Boolean(message.content);
  // A labelled general-knowledge answer has nothing to cite by design.
  const generalKnowledge =
    message.warnings?.includes("no_project_evidence") ?? false;

  return (
    <article className="group flex animate-[fade-up_180ms_ease-out_both] items-start gap-3">
      <div className="relative shrink-0">
        <RikaAvatar size={32} className="mt-0.5" />
        {message.streaming ? (
          <span className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-canvas bg-accent animate-[pulse-soft_1.6s_ease-in-out_infinite]" />
        ) : null}
      </div>

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
          <p className="text-[11.5px] font-medium text-foreground">Rika</p>
          <span className="font-mono text-[9px] text-faint">
            {formatTime(message.createdAt)}
          </span>

          {message.streaming ? (
            <MetaChip tone="accent">
              <span className="h-1 w-1 animate-[pulse-soft_1.2s_ease-in-out_infinite] rounded-full bg-accent" />
              {message.content ? "writing" : "retrieving"}
            </MetaChip>
          ) : message.error ? (
            <MetaChip tone="warning">
              <AlertTriangle className="h-2.5 w-2.5" />
              interrupted
            </MetaChip>
          ) : generalKnowledge ? (
            <MetaChip
              tone="warning"
              title="Nothing in this project's files covered this; the answer is general technical knowledge"
            >
              <Sparkles className="h-2.5 w-2.5" />
              general knowledge
            </MetaChip>
          ) : message.grounded === false ? (
            <MetaChip tone="warning" title="No indexed passage supported this answer">
              <ShieldAlert className="h-2.5 w-2.5" />
              no evidence
            </MetaChip>
          ) : message.grounded ? (
            <MetaChip
              tone="success"
              title="Every claim is backed by a retrieved passage"
            >
              <ShieldCheck className="h-2.5 w-2.5" />
              {message.citations.length > 0
                ? `cited ${pluralize(message.citations.length, "source")}`
                : "cited"}
            </MetaChip>
          ) : null}

          {message.retrievedChunks !== undefined && message.retrievedChunks > 0 ? (
            <span className="inline-flex items-center gap-1 font-mono text-[9px] uppercase tracking-[0.1em] text-faint">
              <Quote className="h-2.5 w-2.5" />
              {message.retrievedChunks} passages
            </span>
          ) : null}
        </div>

        <div
          className={cn(
            "mt-2 rounded-2xl rounded-tl-md border px-4 py-3.5",
            message.error
              ? "border-danger/30 bg-danger/5"
              : unanswered
                ? "border-warning/25 bg-warning/[0.04]"
                : "border-line/70 bg-surface/40",
          )}
        >
          {message.error ? (
            <div className="flex items-start gap-2.5">
              <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-danger/30 bg-danger/10">
                <AlertTriangle className="h-3.5 w-3.5 text-danger" />
              </span>
              <div className="min-w-0">
                <p className="text-[11.5px] font-medium text-foreground">
                  The answer could not be completed.
                </p>
                <p className="mt-1 text-[11px] leading-relaxed text-danger/85">
                  {message.error}
                </p>
              </div>
            </div>
          ) : message.content ? (
            <>
              <MarkdownAnswer
                content={message.content}
                citations={message.citations}
                onCitationClick={onOpenCitation}
              />
              {message.streaming ? (
                <span className="caret" aria-hidden="true" />
              ) : null}
            </>
          ) : (
            <div className="flex items-center gap-2.5 py-0.5">
              <TypingDots />
              <span className="text-[11.5px] text-muted">
                {message.retrievedChunks
                  ? `Reading ${pluralize(message.retrievedChunks, "passage")}…`
                  : "Sifting through the index…"}
              </span>
            </div>
          )}
        </div>

        {unanswered && !message.streaming ? (
          <p className="mt-2 flex items-start gap-1.5 text-[10.5px] leading-relaxed text-warning/85">
            <Sparkles className="mt-0.5 h-3 w-3 shrink-0" />
            {generalKnowledge
              ? "Nothing in this project's index covered this, so the answer is labelled as general technical knowledge rather than documented fact."
              : "Nothing in the index supported this answer, so it is marked as unsupported rather than presented as fact."}
          </p>
        ) : null}

        {message.warnings && message.warnings.length > 0 ? (
          <ul className="mt-2.5 space-y-1.5">
            {message.warnings.map((warning) => (
              <li
                key={warning}
                className="flex items-start gap-2 rounded-xl border border-warning/20 bg-warning/5 px-3 py-2 text-[10.5px] leading-relaxed text-warning"
              >
                <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                <span>{warning}</span>
              </li>
            ))}
          </ul>
        ) : null}

        <CitationList citations={message.citations} onOpen={onOpenCitation} />

        <IntelligenceCitations
          items={message.intelligence ?? []}
          projectId={projectId}
        />

        {!message.streaming && message.content && !message.error ? (
          <div className="mt-2.5 flex items-center gap-1.5">
            <button
              type="button"
              onClick={copy}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[9.5px] transition-colors",
                "sm:opacity-0 sm:group-hover:opacity-100 sm:focus-visible:opacity-100",
                copied
                  ? "border-success/30 bg-success/10 text-success sm:opacity-100"
                  : "border-line bg-surface-2/50 text-muted hover:border-line-strong hover:text-foreground",
              )}
              aria-label="Copy the answer"
            >
              {copied ? (
                <Check className="h-3 w-3" />
              ) : (
                <Copy className="h-3 w-3" />
              )}
              {copied ? "Copied" : "Copy answer"}
            </button>
          </div>
        ) : null}
      </div>
    </article>
  );
}
