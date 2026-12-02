/**
 * Renders the parameter inputs for a strategy from its catalog spec.
 * props: spec (catalog entry), values (obj), onChange(key, value)
 */
export default function StrategyParams({ spec, values, onChange }) {
  if (!spec) return null;
  return (
    <>
      {spec.params.map((p) => (
        <label key={p.key}>
          {p.label}
          <input
            type="number"
            step={p.step}
            min={p.min}
            max={p.max}
            value={values[p.key] ?? p.default}
            onChange={(e) => {
              const raw = e.target.value;
              const val =
                p.type === "int" ? parseInt(raw || "0", 10) : parseFloat(raw || "0");
              onChange(p.key, Number.isNaN(val) ? p.default : val);
            }}
          />
        </label>
      ))}
    </>
  );
}

export function defaultParams(spec) {
  if (!spec) return {};
  const out = {};
  for (const p of spec.params) out[p.key] = p.default;
  return out;
}
