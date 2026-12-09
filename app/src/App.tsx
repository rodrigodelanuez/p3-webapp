import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { MoleculeEditor } from "@/components/MoleculeEditor";
import {
  getModels,
  predict,
  validateSmiles,
  type ModelInfo,
  type MoleculeResult,
} from "@/lib/api";

type InputMode = "type" | "draw";

function Bracket({ side }: { side: "left" | "right" }) {
  const d =
    side === "left" ? "M 11 2 L 3 2 L 3 62 L 11 62" : "M 3 2 L 11 2 L 11 62 L 3 62";
  return (
    <div className="w-3.5 shrink-0">
      <svg viewBox="0 0 14 64" preserveAspectRatio="none" className="h-full w-full">
        <path d={d} fill="none" stroke="var(--line-strong)" strokeWidth="2" />
      </svg>
    </div>
  );
}

function App() {
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [modelsError, setModelsError] = useState<string | null>(null);

  const [smiles, setSmiles] = useState("*/C=C/C(C*)C");
  const [smilesInvalid, setSmilesInvalid] = useState(false);
  const [mode, setMode] = useState<InputMode>("type");
  const [loading, setLoading] = useState(false);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [result, setResult] = useState<MoleculeResult | null>(null);

  useEffect(() => {
    getModels()
      .then((list) => {
        setModels(list);
        setSelected(new Set(list.map((m) => m.id)));
      })
      .catch((e: Error) => setModelsError(e.message));
  }, []);

  useEffect(() => {
    if (!smiles.trim()) {
      setSmilesInvalid(false);
      return;
    }
    let cancelled = false;
    const timeout = setTimeout(() => {
      validateSmiles(smiles)
        .then((res) => {
          if (!cancelled) setSmilesInvalid(!res.valid);
        })
        .catch(() => {});
    }, 400);
    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, [smiles]);

  function toggleModel(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  async function handlePredict() {
    setLoading(true);
    setRequestError(null);
    setResult(null);
    try {
      const response = await predict(smiles, [...selected]);
      setResult(response.results[0] ?? null);
    } catch (e) {
      setRequestError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }

  const canPredict = smiles.trim().length > 0 && selected.size > 0 && !loading;

  return (
    <div className="mx-auto max-w-4xl px-5 py-6">
      <header className="mb-5 flex items-baseline justify-between gap-4 border-b border-border pb-3">
        <h1
          className="text-[38px] font-semibold italic tracking-tight"
          style={{ fontFamily: "var(--font-display)" }}
        >
          polymer<span className="text-primary">·</span>property
          <span className="text-primary">·</span>predictor
        </h1>
        <div
          className="text-right text-[14px] leading-snug text-ink-faint"
          style={{ fontFamily: "var(--font-mono)" }}
        >
          Professor Kelin Xia's research group
          <br />
          Workstation instance
        </div>
      </header>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-[9fr_4fr]">
        <section>
          <p
            className="mb-1.5 text-[11px] uppercase tracking-wider text-ink-faint"
            style={{ fontFamily: "var(--font-mono)" }}
          >
            Monomer
          </p>

          <div className="rounded-[var(--radius)] border border-border bg-card px-5 py-4 sm:px-6">
            <p className="mb-3 flex items-baseline justify-center gap-2 text-[13px] font-semibold">
              <button
                type="button"
                onClick={() => setMode("type")}
                className={`relative inline-block cursor-pointer pb-1 ${mode === "type" ? "text-foreground" : "text-ink-faint"}`}
              >
                Type PSMILES
                {mode === "type" && (
                  <span className="absolute inset-x-0 -bottom-px h-0.5 bg-primary" />
                )}
              </button>
              <span className="font-normal text-ink-faint">or</span>
              <button
                type="button"
                onClick={() => setMode("draw")}
                className={`relative inline-block cursor-pointer pb-1 ${mode === "draw" ? "text-foreground" : "text-ink-faint"}`}
              >
                Draw structure
                {mode === "draw" && (
                  <span className="absolute inset-x-0 -bottom-px h-0.5 bg-primary" />
                )}
              </button>
            </p>

            <div
              onMouseDownCapture={() => setMode("draw")}
              className={`mb-3 border-2 p-1 transition-colors ${mode === "draw" ? "border-primary bg-accent-soft" : "border-border bg-background"}`}
            >
              <MoleculeEditor smiles={smiles} onSmilesChange={setSmiles} />
            </div>

            <div className="mb-1 flex items-stretch gap-0.5">
              <Bracket side="left" />
              <div
                className={`flex flex-1 items-center border-2 border-dashed px-4 py-2.5 transition-colors ${
                  smilesInvalid
                    ? "border-destructive bg-destructive/5"
                    : mode === "type"
                      ? "border-primary bg-accent-soft"
                      : "border-line-strong bg-background"
                }`}
              >
                <input
                  value={smiles}
                  onChange={(e) => setSmiles(e.target.value)}
                  onFocus={() => setMode("type")}
                  placeholder="*/C=C/C(C*)C"
                  className="w-full bg-transparent text-[15px] text-foreground outline-none placeholder:text-ink-faint"
                  style={{ fontFamily: "var(--font-mono)" }}
                />
              </div>
              <div className="relative">
                <Bracket side="right" />
                <span
                  className="absolute -bottom-0.5 left-1 translate-y-1.5 text-lg italic text-ink-soft"
                  style={{ fontFamily: "var(--font-display)" }}
                >
                  n
                </span>
              </div>
            </div>
            <p
              className="ml-4 text-[10px] text-ink-faint"
              style={{ fontFamily: "var(--font-mono)" }}
            >
              repeat unit, connection points marked with * — type it or draw it, both
              stay in sync
            </p>
          </div>
        </section>

        <div className="flex flex-col gap-6">
          <section>
            <p
              className="mb-1.5 text-[11px] uppercase tracking-wider text-ink-faint"
              style={{ fontFamily: "var(--font-mono)" }}
            >
              Model
            </p>

            <div className="rounded-[var(--radius)] border border-border bg-card px-5 py-4 sm:px-6">
              <div className="mb-3 space-y-1.5">
                {modelsError && (
                  <p className="text-sm text-destructive">
                    Could not load models: {modelsError}
                  </p>
                )}
                {models.map((m) => (
                  <label
                    key={m.id}
                    className="flex cursor-pointer items-center justify-between gap-4 border border-border bg-background px-3 py-2"
                  >
                    <div className="flex items-center gap-3">
                      <Checkbox
                        checked={selected.has(m.id)}
                        onCheckedChange={() => toggleModel(m.id)}
                      />
                      <div>
                        <div className="text-sm font-semibold">{m.display_name}</div>
                        <div
                          className="text-[11px] tracking-wide text-ink-faint"
                          style={{ fontFamily: "var(--font-mono)" }}
                        >
                          {m.properties.map((p) => p.name).join(", ")}
                        </div>
                      </div>
                    </div>
                  </label>
                ))}
              </div>

              <div className="flex justify-end">
                <Button onClick={handlePredict} disabled={!canPredict}>
                  {loading ? "Predicting…" : "Predict"}
                </Button>
              </div>
            </div>

            {requestError && (
              <p className="mt-3 text-sm text-destructive">{requestError}</p>
            )}
          </section>

          {(loading || result) && (
            <section>
              <p
                className="mb-1.5 text-[11px] uppercase tracking-wider text-ink-faint"
                style={{ fontFamily: "var(--font-mono)" }}
              >
                Result
              </p>
              {loading || !result ? (
                <div className="relative h-[3px] w-full overflow-hidden rounded-full bg-line-strong">
                  <div
                    className="absolute inset-y-0 w-1/4 rounded-full bg-primary"
                    style={{ animation: "loading-bar 1.2s ease-in-out infinite" }}
                  />
                </div>
              ) : (
                <div className="rounded-[var(--radius)] border border-border bg-card px-5 py-4 sm:px-6">
                  {result.error && (
                    <p className="text-sm text-destructive">{result.error}</p>
                  )}
                  {result.predictions.map((p, i) => (
                    <div
                      key={`${p.model_id}-${p.property}-${i}`}
                      className={i > 0 ? "mt-3 border-t border-border pt-3" : ""}
                    >
                      <p className="mb-2 text-[15px] font-semibold">
                        {p.property} (
                        {models.find((m) => m.id === p.model_id)?.display_name ??
                          p.model_id}
                        )
                      </p>
                      <div className="flex items-baseline gap-3">
                        <span
                          className="text-[36px] font-semibold italic leading-none tabular-nums"
                          style={{ fontFamily: "var(--font-display)" }}
                        >
                          {p.value.toFixed(4)} {p.unit}
                        </span>
                      </div>
                      {p.uncertainty !== null && (
                        <p
                          className="mt-1 text-[13px] text-spread"
                          style={{ fontFamily: "var(--font-mono)" }}
                        >
                          ± {p.uncertainty.toFixed(4)} {p.unit} across folds
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

export default App;
