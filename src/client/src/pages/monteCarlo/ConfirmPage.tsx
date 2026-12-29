import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { MonteCarloLayout } from "../../components/monteCarlo/MonteCarloLayout";
import { SprintName } from "../../components/monteCarlo/SprintName";
import { errorMessages, useToast } from "../../components/Toast";
import { MONTE_CARLO_ROUTES } from "../../lib/monteCarlo/routes";
import { runSimulation } from "../../lib/monteCarlo/runSimulation";
import { applySelection, sortSummary } from "../../lib/monteCarlo/selection";
import { useForecast } from "../../monteCarloStore";

const secondaryButton =
  "rounded border border-line-bold px-3 py-1.5 text-sm font-medium text-fg-soft hover:bg-surface-raised focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--cm-light-blue)]";

/**
 * Data Validation step (`/monte-carlo/confirm`): the sprint summary, newest
 * first, where the user chooses which sprints are sampled. The stored summary
 * is never changed; the selection is applied to the copy sent to the simulation.
 */
export function ConfirmPage() {
  const navigate = useNavigate();
  const { validation, setExecution, excludedSprints, setExcludedSprints } = useForecast();
  const { showError } = useToast();
  const [submitting, setSubmitting] = useState(false);

  if (!validation) {
    return <Navigate to={MONTE_CARLO_ROUTES.dataSource} replace />;
  }

  const { summary, params } = validation;
  const effectiveSummary = applySelection(summary, excludedSprints);
  const rows = sortSummary(effectiveSummary);
  // The server's flag, not the effective one: false means a latest sprint, which can't be included here.
  const locked = new Set(summary.filter((row) => !row["In Sampling Pool"]).map((row) => row.Sprint));
  const sampledCount = effectiveSummary.filter((row) => row["In Sampling Pool"]).length;
  const nothingToSample = sampledCount === 0;

  function setIncluded(sprint: string, included: boolean) {
    const others = excludedSprints.filter((name) => name !== sprint);
    setExcludedSprints(included ? others : [...others, sprint]);
  }

  function onClear() {
    const unlocked = summary.map((row) => row.Sprint).filter((name) => !locked.has(name));
    setExcludedSprints([...new Set([...excludedSprints, ...unlocked])]);
  }

  async function onRun() {
    setSubmitting(true);
    try {
      setExecution(await runSimulation({ summary: effectiveSummary, params }));
      navigate(MONTE_CARLO_ROUTES.results);
    } catch (exc) {
      showError(errorMessages(exc), "Simulation error");
      setSubmitting(false);
    }
  }

  return (
    <MonteCarloLayout pageTitle="Confirm Sprint Data" currentStep={2}>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex gap-2">
          <button type="button" onClick={() => setExcludedSprints([])} className={secondaryButton}>
            Select all
          </button>
          <button type="button" onClick={onClear} className={secondaryButton}>
            Clear
          </button>
        </div>
        <p className="text-sm text-fg-subtle" aria-live="polite">
          {sampledCount} of {summary.length} sprints will be sampled
        </p>
      </div>

      <div className="rounded-lg border border-line bg-surface overflow-x-auto mb-6">
        <table className="min-w-full text-sm text-left">
          <thead className="text-fg-subtle border-b border-line">
            <tr>
              <th className="px-4 py-2">Include</th>
              <th className="px-4 py-2">Sprint</th>
              <th className="px-4 py-2">Items Resolved</th>
              <th className="px-4 py-2">Story Points</th>
              <th className="px-4 py-2">Last Resolved Date</th>
              <th className="px-4 py-2">Recency Rank</th>
              <th className="px-4 py-2">In Sampling Pool?</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.Sprint} className="border-b border-line/60">
                <td className="px-4 py-2">
                  <input
                    type="checkbox"
                    aria-label={`Include ${row.Sprint}`}
                    checked={row["In Sampling Pool"]}
                    disabled={locked.has(row.Sprint)}
                    onChange={(event) => setIncluded(row.Sprint, event.target.checked)}
                    className="accent-[color:var(--cm-light-blue)]"
                  />
                </td>
                <td className="px-4 py-2">
                  <SprintName name={row.Sprint} />
                </td>
                <td className="px-4 py-2">{row["Items Resolved"]}</td>
                <td className="px-4 py-2">{row["Story Points"]}</td>
                <td className="px-4 py-2">{row["Last Resolved Date"]}</td>
                <td className="px-4 py-2">{row["Recency Rank"]}</td>
                <td className="px-4 py-2">
                  {locked.has(row.Sprint) ? "No – latest sprint" : row["In Sampling Pool"] ? "Yes" : "No"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {nothingToSample && (
        <p id="nothing-to-sample" className="text-sm text-danger text-right mb-3">
          No sprint is left to sample. Include a sprint or lower &ldquo;Exclude Latest Sprints from Sampling&rdquo;.
        </p>
      )}

      <div className="flex justify-end">
        <button
          type="button"
          onClick={onRun}
          disabled={submitting || nothingToSample}
          aria-describedby={nothingToSample ? "nothing-to-sample" : undefined}
          className="rounded px-4 py-2 font-medium disabled:opacity-60"
          style={{ backgroundColor: "var(--cm-light-blue)", color: "#04101d" }}
        >
          {submitting ? "Running…" : "Confirm and Run Simulation"}
        </button>
      </div>
    </MonteCarloLayout>
  );
}
