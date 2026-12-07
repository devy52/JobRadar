import { Plus, X } from "lucide-react";
import { useMemo, useState } from "react";

interface TagAutocompleteInputProps {
  label?: string;
  values: string[];
  onChange: (next: string[]) => void;
  suggestions: string[];
  placeholder?: string;
  id?: string;
}

export function TagAutocompleteInput({
  label,
  values,
  onChange,
  suggestions,
  placeholder = "Type to search or add...",
  id,
}: TagAutocompleteInputProps) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  const normalizedSelected = useMemo(
    () => new Set(values.map((v) => v.trim().toLowerCase())),
    [values],
  );

  const filteredSuggestions = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    const available = suggestions.filter(
      (s) => !normalizedSelected.has(s.toLowerCase()),
    );
    return available.filter((s) => s.toLowerCase().includes(q)).slice(0, 8);
  }, [query, suggestions, normalizedSelected]);

  const trimmedQuery = query.trim();
  const canAddCustom =
    trimmedQuery.length > 0 &&
    !normalizedSelected.has(trimmedQuery.toLowerCase()) &&
    !filteredSuggestions.some((s) => s.toLowerCase() === trimmedQuery.toLowerCase());

  const totalOptions = filteredSuggestions.length + (canAddCustom ? 1 : 0);

  function addTag(rawValue: string) {
    const cleaned = rawValue.trim();
    if (!cleaned) return;
    if (normalizedSelected.has(cleaned.toLowerCase())) {
      setQuery("");
      return;
    }
    onChange([...values, cleaned]);
    setQuery("");
    setActiveIndex(0);
    setOpen(false);
  }

  function removeTag(tag: string) {
    onChange(values.filter((v) => v !== tag));
  }

  return (
    <div className="relative space-y-2">
      {label && (
        <label htmlFor={id} className="block font-mono text-[11px] uppercase text-neutral-400">
          {label}
        </label>
      )}
      <div
        className="nothing-input p-2 flex flex-wrap items-center gap-1.5 min-h-[44px]"
        onClick={() => {
          if (trimmedQuery.length > 0) setOpen(true);
        }}
      >
        {values.map((tag) => (
          <span
            key={tag}
            className="inline-flex items-center gap-1 rounded-full bg-[#1C1C1F] border border-[#343438] px-2.5 py-1 text-xs text-white"
          >
            <span>{tag}</span>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                removeTag(tag);
              }}
              aria-label={`Remove ${tag}`}
              className="text-neutral-400 hover:text-[#D71921] transition"
            >
              <X className="w-3 h-3" />
            </button>
          </span>
        ))}
        <input
          id={id}
          type="text"
          value={query}
          onFocus={() => {
            if (query.trim().length > 0) setOpen(true);
          }}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onChange={(e) => {
            const nextVal = e.target.value;
            setQuery(nextVal);
            setActiveIndex(0);
            setOpen(nextVal.trim().length > 0);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              if (totalOptions > 0) setActiveIndex((i) => (i + 1) % totalOptions);
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              if (totalOptions > 0) setActiveIndex((i) => (i - 1 + totalOptions) % totalOptions);
            } else if (e.key === "Enter") {
              e.preventDefault();
              if (activeIndex < filteredSuggestions.length) {
                addTag(filteredSuggestions[activeIndex]);
              } else if (trimmedQuery) {
                addTag(trimmedQuery);
              }
            } else if (e.key === "Escape") {
              setOpen(false);
            } else if (e.key === "Backspace" && !query && values.length > 0) {
              removeTag(values[values.length - 1]);
            }
          }}
          placeholder={values.length === 0 ? placeholder : "Add more..."}
          className="flex-1 min-w-[140px] bg-transparent px-1.5 py-1 text-sm text-white placeholder:text-neutral-500 focus:outline-none"
        />
      </div>

      {open && trimmedQuery.length > 0 && totalOptions > 0 && (
        <div className="absolute z-40 left-0 right-0 mt-1 max-h-52 overflow-y-auto rounded-xl border border-[#2E2E2E] bg-[#111111] shadow-2xl py-1">
          {filteredSuggestions.map((option, idx) => (
            <button
              key={option}
              type="button"
              onMouseDown={(e) => {
                e.preventDefault();
                addTag(option);
              }}
              className={`w-full text-left px-3.5 py-2 text-xs font-mono flex items-center justify-between transition ${
                idx === activeIndex
                  ? "bg-white text-black font-semibold"
                  : "text-neutral-200 hover:bg-[#1C1C1F]"
              }`}
            >
              <span>{option}</span>
              <Plus className="w-3 h-3 opacity-70" />
            </button>
          ))}
          {canAddCustom && (
            <button
              type="button"
              onMouseDown={(e) => {
                e.preventDefault();
                addTag(trimmedQuery);
              }}
              className={`w-full text-left px-3.5 py-2 text-xs font-mono flex items-center justify-between transition ${
                activeIndex === filteredSuggestions.length
                  ? "bg-[#D71921] text-white font-semibold"
                  : "text-[#D71921] hover:bg-[#1C1C1F]"
              }`}
            >
              <span>Add &ldquo;{trimmedQuery}&rdquo;</span>
              <Plus className="w-3 h-3" />
            </button>
          )}
        </div>
      )}
    </div>
  );
}

interface SingleAutocompleteInputProps {
  value: string;
  onChange: (next: string) => void;
  suggestions: string[];
  placeholder?: string;
  className?: string;
}

export function SingleAutocompleteInput({
  value,
  onChange,
  suggestions,
  placeholder,
  className = "",
}: SingleAutocompleteInputProps) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  const trimmedValue = value.trim();
  const matches = useMemo(() => {
    const q = trimmedValue.toLowerCase();
    if (!q) return [];
    return suggestions.filter((s) => s.toLowerCase().includes(q)).slice(0, 7);
  }, [trimmedValue, suggestions]);

  return (
    <div className="relative">
      <input
        type="text"
        value={value}
        placeholder={placeholder}
        onFocus={() => {
          if (value.trim().length > 0) setOpen(true);
        }}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onChange={(e) => {
          const nextVal = e.target.value;
          onChange(nextVal);
          setActiveIndex(0);
          setOpen(nextVal.trim().length > 0);
        }}
        onKeyDown={(e) => {
          if (!open || matches.length === 0) return;
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActiveIndex((i) => (i + 1) % matches.length);
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActiveIndex((i) => (i - 1 + matches.length) % matches.length);
          } else if (e.key === "Enter" && matches[activeIndex]) {
            e.preventDefault();
            onChange(matches[activeIndex]);
            setOpen(false);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
        className={`nothing-input w-full ${className}`}
      />
      {open && trimmedValue.length > 0 && matches.length > 0 && (
        <div className="absolute z-40 left-0 right-0 mt-1 max-h-48 overflow-y-auto rounded-xl border border-[#2E2E2E] bg-[#111111] shadow-2xl py-1">
          {matches.map((option, idx) => (
            <button
              key={option}
              type="button"
              onMouseDown={(e) => {
                e.preventDefault();
                onChange(option);
                setOpen(false);
              }}
              className={`w-full text-left px-3.5 py-2 text-xs font-mono transition ${
                idx === activeIndex
                  ? "bg-white text-black font-semibold"
                  : "text-neutral-200 hover:bg-[#1C1C1F]"
              }`}
            >
              {option}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
