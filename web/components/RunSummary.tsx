"use client";

import type { RunResult } from "@/lib/api";

/**
 * Confidence is the number a reviewer acts on, and it was the hardest text on
 * the page to read: amber-600 measured 3.04:1 against the card, below the 4.5
 * AA threshold for 14px. Each level is now a shade that passes on both grounds.
 */
const CONF_STYLE: Record<string, string> = {
  high: "text-emerald-800 dark:text-emerald-300",
  medium: "text-amber-800 dark:text-amber-300",
  low: "text-red-800 dark:text-red-300",
};

/** What actually moves the number, so "76% (medium)" is actionable. */
const CONF_REASON =
  "Scored per workload on how much the inventory told us: observed utilization, " +
  "OS detail, disk and network data. Workloads flagged for review are the ones " +
  "where the export left the most to infer.";

/**
 * Every figure the cost engine includes, and the discount it deliberately does
 * not assume (ADR 0039). Shown next to the number rather than in a tooltip:
 * this is the value a consultant screenshots into a client deck, and a monthly
 * cost with no stated basis is exactly the fabricated-savings claim the product
 * exists to replace.
 */
const COST_BASIS =
  "Compute, block storage, OS licensing and load balancers, at on-demand list " +
  "price. No committed-use discount assumed — reserved instances and savings " +
  "plans typically cut compute 30–60%.";

export default function RunSummary({ result }: { result: RunResult }) {
  const conf = result.confidence;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-lg border border-neutral-200 p-4 dark:border-neutral-800">
          <div className="text-xs uppercase opacity-60">Workloads in plan</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums">{result.vm_count}</div>
        </div>
        <div className="rounded-lg border border-neutral-200 p-4 dark:border-neutral-800">
          <div className="flex items-center justify-between">
            <div className="text-xs uppercase opacity-60">Est. monthly cost</div>
            {result.pricing_source === "live" ? (
              <span className="rounded-full bg-emerald-600/15 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-emerald-700 dark:text-emerald-400">
                live prices
              </span>
            ) : null}
          </div>
          {result.priced === false ? (
            <>
              {/* An on-premises target. "$0.00" here would read as free; the
                  honest rendering is the absence, and the reason for it. */}
              <div className="mt-1 text-2xl font-semibold text-amber-800 dark:text-amber-300">
                Not estimated
              </div>
              <p className="mt-2 text-xs leading-relaxed opacity-70">
                {result.pricing_basis ??
                  "On-premises cost is hardware, licensing and facilities, which an inventory cannot supply."}{" "}
                Supply your current per-workload spend to compare against the cloud figures.
              </p>
            </>
          ) : (
            <>
              <div className="mt-1 text-2xl font-semibold tabular-nums">
                $
                {result.estimated_monthly_cost_usd.toLocaleString(undefined, {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                })}
              </div>
              <p className="mt-2 text-xs leading-relaxed opacity-70">
                {COST_BASIS}{" "}
                {result.pricing_source === "live"
                  ? "Rates fetched live from the provider."
                  : "Rates from the bundled catalog."}
              </p>
            </>
          )}
        </div>
      </div>

      {result.undersized_count ? (
        <p
          role="alert"
          className="rounded-lg border border-red-600/30 bg-red-600/10 px-3 py-2 text-sm text-red-800 dark:text-red-300"
        >
          <strong>
            {result.undersized_count} workload{result.undersized_count === 1 ? "" : "s"} won&apos;t fit.
          </strong>{" "}
          No size in this target&apos;s catalog is large enough, so the closest was used. Don&apos;t
          apply this plan until that&apos;s resolved. Affected rows are marked below.
        </p>
      ) : null}

      {result.disk_too_large_count ? (
        <p
          role="alert"
          className="rounded-lg border border-red-600/30 bg-red-600/10 px-3 py-2 text-sm text-red-800 dark:text-red-300"
        >
          <strong>
            {result.disk_too_large_count} workload{result.disk_too_large_count === 1 ? " has" : "s have"} a
            disk larger than this target accepts.
          </strong>{" "}
          Each was planned at the limit, so the data won&apos;t fit. Split or move it before applying.
          Affected rows are marked below.
        </p>
      ) : null}

      {result.right_sized_count ? (
        <p className="rounded-lg border border-emerald-600/30 bg-emerald-600/10 px-3 py-2 text-sm text-emerald-700 dark:text-emerald-400">
          Right-sized {result.right_sized_count} of {result.vm_count} workloads to observed
          utilization — sized to actual usage, not raw allocation.
        </p>
      ) : null}

      {result.sized_from_history_count ? (
        <p className="text-sm opacity-80">
          {result.sized_from_history_count} of {result.vm_count} workload
          {result.vm_count === 1 ? "" : "s"} sized from the uploaded usage history; the rest from
          their allocation.
        </p>
      ) : null}

      {result.provider_requested === "anthropic" ? (
        result.provider_used === "anthropic" ? (
          <p className="rounded-lg border border-emerald-600/30 bg-emerald-600/10 px-3 py-2 text-sm text-emerald-700 dark:text-emerald-400">
            ✨ Classified &amp; sized by Claude (Anthropic).
          </p>
        ) : (
          <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-700 dark:text-amber-400">
            AI was requested but the server has no <code>ANTHROPIC_API_KEY</code> — fell back to
            the deterministic rule engine.
          </p>
        )
      ) : null}

      {conf ? (
        <div className="rounded-lg border border-neutral-200 px-3 py-2 text-sm dark:border-neutral-800">
          <span className="opacity-70">Translation confidence: </span>
          <span className={`font-semibold ${CONF_STYLE[conf.level] ?? ""}`}>
            {(conf.overall * 100).toFixed(0)}% ({conf.level})
          </span>
          {conf.low_confidence_count > 0 ? (
            <span className="opacity-70">
              {" "}
              — {conf.low_confidence_count} workload
              {conf.low_confidence_count === 1 ? "" : "s"} to review
            </span>
          ) : null}
          <p className="mt-2 text-xs leading-relaxed opacity-70">{CONF_REASON}</p>
        </div>
      ) : null}

      <div className="overflow-x-auto">
        <table className="w-full min-w-[420px] text-sm">
          <thead>
            <tr className="border-b border-neutral-200 text-left opacity-70 dark:border-neutral-800">
              <th className="py-2 pr-4 font-medium">Source VM</th>
              <th className="py-2 pr-4 font-medium">Instance type</th>
              <th className="py-2 font-medium">Tier</th>
            </tr>
          </thead>
          <tbody>
            {result.instances.map((i) => (
              <tr key={i.vm} className="border-b border-neutral-100 dark:border-neutral-900">
                <td className="py-2 pr-4 font-mono text-xs">{i.vm}</td>
                <td className="py-2 pr-4 font-mono text-xs">
                  {i.instance_type}
                  {i.undersized ? (
                    <span className="ml-2 font-sans font-medium text-red-800 dark:text-red-300">
                      too small
                    </span>
                  ) : null}
                  {i.disk_too_large ? (
                    <span className="ml-2 font-sans font-medium text-red-800 dark:text-red-300">
                      disk too large
                    </span>
                  ) : null}
                </td>
                <td className="py-2 capitalize">{i.tier}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
