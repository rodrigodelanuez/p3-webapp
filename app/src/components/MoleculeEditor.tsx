import { useEffect, useRef } from "react";
import { Editor } from "ketcher-react";
import { StandaloneStructServiceProvider } from "ketcher-standalone";
import type { Ketcher } from "ketcher-core";
import "ketcher-react/dist/index.css";

const structServiceProvider = new StandaloneStructServiceProvider();

const SYNC_DELAY_MS = 400;

interface MoleculeEditorProps {
  smiles: string;
  onSmilesChange: (smiles: string) => void;
}

export function MoleculeEditor({ smiles, onSmilesChange }: MoleculeEditorProps) {
  const ketcherRef = useRef<Ketcher | null>(null);

  const lastEmitted = useRef(smiles);

  const syncingFromText = useRef(false);
  const syncGeneration = useRef(0);

  function syncCanvas(ketcher: Ketcher, value: string) {
    const generation = ++syncGeneration.current;
    syncingFromText.current = true;
    ketcher
      .setMolecule(value)
      .then(() => {
        lastEmitted.current = value;
      })
      .catch(() => {})
      .finally(() => {
        setTimeout(() => {
          if (generation === syncGeneration.current) {
            syncingFromText.current = false;
          }
        }, 0);
      });
  }

  useEffect(() => {
    const ketcher = ketcherRef.current;
    if (!ketcher || smiles === lastEmitted.current) return;
    const timeout = setTimeout(() => {
      syncCanvas(ketcher, smiles);
    }, SYNC_DELAY_MS);
    return () => clearTimeout(timeout);
  }, [smiles]);

  return (
    <div className="h-[360px] overflow-hidden">
      <Editor
        staticResourcesUrl=""
        structServiceProvider={structServiceProvider}
        errorHandler={(message) => console.error("Ketcher error:", message)}
        onInit={(ketcher) => {
          ketcherRef.current = ketcher;
          if (smiles) {
            syncCanvas(ketcher, smiles);
          }
          ketcher.editor.subscribe("change", async () => {
            if (syncingFromText.current) return;
            try {
              const raw = await ketcher.getSmiles();

              const plain = raw.split("|")[0].trim();
              lastEmitted.current = plain;
              onSmilesChange(plain);
            } catch {}
          });
        }}
      />
    </div>
  );
}
