import { useEffect, useId, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";

export function Disclosure({
  className,
  summary,
  children,
}: {
  className: string;
  summary: ReactNode;
  children: ReactNode;
}) {
  const id = useId();
  const [expanded, setExpanded] = useState(false);
  const [retained, setRetained] = useState(false);
  useEffect(() => {
    if (expanded || !retained) return;
    const delay = matchMedia("(prefers-reduced-motion: reduce)").matches
      ? 0
      : 240;
    const timer = setTimeout(() => setRetained(false), delay);
    return () => clearTimeout(timer);
  }, [expanded, retained]);

  return (
    <div className={className}>
      <button
        type="button"
        className="disclosure-toggle"
        aria-expanded={expanded}
        aria-controls={id}
        onClick={() => {
          setRetained(true);
          setExpanded(!expanded);
        }}
      >
        {summary}
        <ChevronDown size={18} aria-hidden="true" />
      </button>
      <div id={id} className="disclosure-panel" inert={!expanded}>
        <div>{(expanded || retained) && children}</div>
      </div>
    </div>
  );
}
