"use client";

import { Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { useStartWorker } from "@/hooks/use-api";
import { errorMessage } from "@/lib/utils";

const TITLES = {
  started: "Worker started",
  starting: "Worker starting",
  already_running: "Worker already online",
} as const;

/**
 * Starts the Celery worker without a terminal.
 *
 * Always clickable: the endpoint is idempotent, so pressing it while a worker
 * is already running reports that instead of spawning a second one.
 */
export function StartWorkerButton({ className }: { className?: string }) {
  const startWorker = useStartWorker();
  const { toast } = useToast();

  const handleStart = () => {
    startWorker.mutate(undefined, {
      onSuccess: (result) =>
        toast({
          title: TITLES[result.status],
          description: result.detail,
          tone: result.status === "starting" ? "info" : "success",
        }),
      onError: (error) =>
        toast({
          title: "Could not start the worker",
          description: errorMessage(error),
          tone: "error",
        }),
    });
  };

  return (
    <Button
      size="sm"
      variant="primary"
      loading={startWorker.isPending}
      onClick={handleStart}
      icon={<Play className="h-3.5 w-3.5" />}
      className={className}
    >
      Start worker
    </Button>
  );
}
