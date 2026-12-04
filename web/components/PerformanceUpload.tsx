"use client";

// Sizing from a performance history (ADR 0109): one row per machine per sample,
// such as Google Migration Center's perfInfo.csv or a monitoring export.
// Author: Sai Kolanupaka

import { useRef, useState } from "react";

import type { PerformanceSettings } from "@/lib/api";

const ACCEPTED = [".csv", ".xlsx"];
const MAX_MB = 25;

export default function PerformanceUpload({
  current,
  fileName,
  busy,
  disabled,
  onUpload,
  onRemove,
}: {
  current: PerformanceSettings | null;
  fileName: string | null;
  busy: boolean;
  disabled?: boolean;
  onUpload: (file: File, percentile: number, historyDays: number) => void;
  onRemove: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [percentile, setPercentile] = useState(current?.percentile ?? 95);
  const [days, setDays] = useState(current?.history_days ?? 30);
  const [localError, setLocalError] = useState<string | null>(null);

  const pick = (file: File) => {
    setLocalError(null);
    const suffix = `.${file.name.split(".").pop()?.toLowerCase()}`;
    if (!ACCEPTED.includes(suffix)) {
      setLocalError(`Unsupported file type "${suffix}": expected .csv or .xlsx.`);
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setLocalError(`File is larger than the ${MAX_MB} MB limit.`);
      return;
    }
    if (!(percentile >= 1 && percentile <= 100)) {
      setLocalError("The percentile must be between 1 and 100.");
      return;
    }
    if (!(days >= 1 && days <= 366)) {
      setLocalError("The history must cover 1 to 366 days.");
      return;
    }
    onUpload(file, percentile, days);
  };

  return (
    <div className="mt-5 rounded-lg border border-neutral-200 p-4 dark:border-neutral-800">
      <p className="text-sm font-semibold">Size from usage history (optional)</p>
      <p className="mt-1 text-xs opacity-70">
        A performance export with one row per machine per sample (Google Migration Center
        perfInfo.csv, or any CSV/XLSX with a machine, a time and CPU/memory %). Machines are
        sized to a percentile of their use instead of their allocation. Machines without
        samples keep their allocation.
      </p>

      {current ? (
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
          <span>
            Sizing from {fileName ? <strong>{fileName}</strong> : "a usage history"}
            {current.machines !== undefined
              ? ` (${current.machines} machine${current.machines === 1 ? "" : "s"})`
              : ""}{" "}
            at the{" "}
            {current.percentile}th percentile over {current.history_days} days.
          </span>
          <button
            type="button"
            onClick={onRemove}
            disabled={busy || disabled}
            className="text-sm text-red-600 underline-offset-2 hover:underline disabled:opacity-50 dark:text-red-400"
          >
            Remove
          </button>
        </div>
      ) : (
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="text-xs">
            Percentile
            <input
              type="number"
              min={1}
              max={100}
              value={percentile}
              onChange={(e) => setPercentile(Number(e.target.value))}
              disabled={busy || disabled}
              className="mt-1 block w-20 rounded border border-neutral-300 bg-transparent px-2 py-1 text-sm dark:border-neutral-700"
            />
          </label>
          <label className="text-xs">
            Days of history
            <input
              type="number"
              min={1}
              max={366}
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              disabled={busy || disabled}
              className="mt-1 block w-20 rounded border border-neutral-300 bg-transparent px-2 py-1 text-sm dark:border-neutral-700"
            />
          </label>
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            disabled={busy || disabled}
            className="rounded-lg border border-neutral-300 px-4 py-2 text-sm font-semibold hover:border-neutral-400 disabled:opacity-50 dark:border-neutral-700 dark:hover:border-neutral-500"
          >
            {busy ? "Uploading…" : "Upload usage history"}
          </button>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED.join(",")}
            className="hidden"
            aria-label="Usage history file"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) pick(file);
              e.target.value = "";
            }}
          />
        </div>
      )}
      {localError && (
        <p className="mt-2 text-sm text-red-600 dark:text-red-400">{localError}</p>
      )}
    </div>
  );
}
