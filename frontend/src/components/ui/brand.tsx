import Image from "next/image";

import { cn } from "@/lib/utils";

/**
 * Rika's identity image: her portrait, cropped round. Used wherever the
 * interface speaks as her — the wordmark, chat messages, the sidebar presence
 * card and the empty states. Sizes come from the 256 px source, so anything up
 * to ~56 px stays sharp on a 2x display.
 */
export function RikaAvatar({
  size = 36,
  className,
  ring = true,
}: {
  size?: number;
  className?: string;
  ring?: boolean;
}) {
  return (
    <Image
      src="/rika/rika-avatar.png"
      alt="Rika"
      width={size}
      height={size}
      className={cn(
        "shrink-0 rounded-full object-cover",
        ring && "ring-1 ring-line-strong/70",
        className,
      )}
      style={{ width: size, height: size }}
    />
  );
}

export function RikaWordmark({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <RikaAvatar size={36} />
      <div className="leading-none">
        <p className="font-serif text-[25px] tracking-[-0.035em] text-foreground">
          Rika
        </p>
        {!compact ? (
          <p className="mt-1 font-mono text-[8px] uppercase tracking-[0.28em] text-faint">
            project intelligence
          </p>
        ) : null}
      </div>
    </div>
  );
}
