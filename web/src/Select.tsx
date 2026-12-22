import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Check, ChevronDown } from "lucide-react";

type Props = {
  label: string;
  name?: string;
  options: Record<string, string>;
  value: string;
  onChange: (value: string) => void;
};

export function Select({ label, name, options, value, onChange }: Props) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const search = useRef({ text: "", at: 0 });
  const [open, setOpen] = useState(false);
  const [above, setAbove] = useState(false);
  const [active, setActive] = useState(0);
  const keys = Object.keys(options);
  const selected = Math.max(0, keys.indexOf(value));

  function show(index = selected) {
    const bounds = root.current!.getBoundingClientRect();
    const below = window.innerHeight - bounds.bottom;
    setAbove(
      below < Math.min(256, keys.length * 44 + 12) && bounds.top > below,
    );
    setActive(index);
    setOpen(true);
  }
  function choose(index: number) {
    onChange(keys[index]);
    setOpen(false);
  }
  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);
  useEffect(() => {
    if (!open || !list.current) return;
    const option = list.current.children[active] as HTMLElement | undefined;
    if (!option) return;
    const menu = list.current;
    const top = option.offsetTop;
    if (top < menu.scrollTop) menu.scrollTop = top;
    else if (top + option.offsetHeight > menu.scrollTop + menu.clientHeight)
      menu.scrollTop = top + option.offsetHeight - menu.clientHeight;
  }, [open, active]);

  function keyboard(event: KeyboardEvent<HTMLButtonElement>) {
    const { key } = event;
    if (key === "Tab") {
      setOpen(false);
      return;
    }
    if (key === "Escape" && open) {
      event.preventDefault();
      setOpen(false);
      return;
    }
    if (key === "Enter" || key === " ") {
      event.preventDefault();
      if (open) choose(active);
      else show();
      return;
    }
    let next = open ? active : selected;
    switch (key) {
      case "ArrowDown":
        next = open ? Math.min(keys.length - 1, next + 1) : selected;
        break;
      case "ArrowUp":
        next = open ? Math.max(0, next - 1) : selected;
        break;
      case "Home":
        next = 0;
        break;
      case "End":
        next = keys.length - 1;
        break;
      default: {
        if (key.length !== 1 || event.ctrlKey || event.altKey || event.metaKey)
          return;
        const now = performance.now();
        const prefix =
          (now - search.current.at < 650 ? search.current.text : "") + key;
        search.current = { text: prefix, at: now };
        const match = keys.findIndex((k) => options[k].startsWith(prefix));
        if (match < 0) return;
        next = match;
      }
    }
    event.preventDefault();
    if (open) setActive(next);
    else show(next);
  }

  return (
    <div ref={root} className="choice">
      <label htmlFor={id} id={id + "-label"}>
        {label}
      </label>
      <div className="choice-control">
        <button
          id={id}
          type="button"
          className="choice-trigger"
          role="combobox"
          aria-labelledby={id + "-label"}
          aria-expanded={open}
          aria-haspopup="listbox"
          aria-controls={id + "-list"}
          aria-activedescendant={open ? id + "-option-" + active : undefined}
          onBlur={() => setOpen(false)}
          onKeyDown={keyboard}
          onClick={() => (open ? setOpen(false) : show())}
        >
          <span>{options[value]}</span>
          <ChevronDown size={17} aria-hidden="true" />
        </button>
        <ul
          ref={list}
          id={id + "-list"}
          role="listbox"
          aria-labelledby={id + "-label"}
          aria-hidden={!open}
          className="choice-list"
          data-open={open}
          data-above={above}
        >
          {keys.map((key, i) => (
            <li
              key={key}
              id={id + "-option-" + i}
              role="option"
              aria-selected={value === key}
              data-active={active === i}
              onPointerMove={(e) => {
                if (e.pointerType === "mouse") setActive(i);
              }}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(i)}
            >
              {options[key]}
              {value === key && <Check size={16} aria-hidden="true" />}
            </li>
          ))}
        </ul>
      </div>
      {name && <input type="hidden" name={name} value={value} />}
    </div>
  );
}
