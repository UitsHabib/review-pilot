import { ReactNode, useRef, useState } from 'react';
import ReactMarkdown, { Components } from 'react-markdown';
import rehypeRaw from 'rehype-raw';
import rehypeSanitize from 'rehype-sanitize';
import remarkGfm from 'remark-gfm';

const COMPONENTS: Components = {
  p: ({ children }) => <p className="my-1">{children}</p>,
  a: ({ children, href }) => (
    <a href={href} target="_blank" rel="noreferrer" className="underline text-link">
      {children}
    </a>
  ),
  ul: ({ children }) => <ul className="my-1 ml-5 list-disc">{children}</ul>,
  ol: ({ children }) => <ol className="my-1 ml-5 list-decimal">{children}</ol>,
  blockquote: ({ children }) => (
    <blockquote className="my-1 border-l-4 border-line-strong pl-3 text-body">{children}</blockquote>
  ),
  pre: ({ children }) => (
    <pre className="my-1 overflow-x-auto rounded bg-page/60 border border-line p-2 text-xs">{children}</pre>
  ),
  code: ({ children, className }) => (
    <code className={`font-mono text-[0.85em] ${className ?? 'rounded bg-white/5 px-1'}`}>{children}</code>
  ),
  img: ({ src, alt }) => <img src={src} alt={alt ?? ''} className="my-2 max-w-full rounded border border-line" />,
  hr: () => <hr className="my-3 border-line" />,
  table: ({ children }) => (
    <div className="my-2 overflow-x-auto"><table className="border-collapse text-sm">{children}</table></div>
  ),
  th: ({ children }) => <th className="border border-line-strong bg-page/50 px-2 py-1 text-left font-semibold">{children}</th>,
  td: ({ children }) => <td className="border border-line-strong px-2 py-1">{children}</td>,
  input: ({ type, checked }) => <input type={type} checked={checked} disabled readOnly className="mr-1.5 align-middle" />,
  h1: ({ children }) => <h3 className="mt-4 text-lg font-semibold">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-4 text-lg font-semibold">{children}</h3>,
  h3: ({ children }) => <h3 className="mt-4 text-sm font-semibold">{children}</h3>,
};

// Raw HTML is ignored by default (comments); `html` opts in to sanitised HTML for PR descriptions (<sub>, <details>).
export function Markdown({ children, html = false }: { children: string; html?: boolean }) {
  return (
    <div className="text-sm text-ink break-words">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={html ? [rehypeRaw, rehypeSanitize] : []} components={COMPONENTS}>
        {children}
      </ReactMarkdown>
    </div>
  );
}

interface Edit {
  value: string;
  start: number;
  end: number;
}

function wrap(value: string, start: number, end: number, before: string, after: string, placeholder: string): Edit {
  const selected = value.slice(start, end) || placeholder;
  const next = value.slice(0, start) + before + selected + after + value.slice(end);
  return { value: next, start: start + before.length, end: start + before.length + selected.length };
}

function prefixLines(value: string, start: number, end: number, prefix: (i: number) => string): Edit {
  const from = value.lastIndexOf('\n', start - 1) + 1;
  const nextBreak = value.indexOf('\n', end);
  const to = nextBreak === -1 ? value.length : nextBreak;
  const lines = value.slice(from, to).split('\n').map((line, i) => prefix(i) + line);
  const block = lines.join('\n');
  return { value: value.slice(0, from) + block + value.slice(to), start: from, end: from + block.length };
}

const TOOLS: { label: string; title: string; icon: ReactNode; apply: (v: string, s: number, e: number) => Edit }[] = [
  { label: 'Bold', title: 'Bold (⌘B)', icon: <b>B</b>, apply: (v, s, e) => wrap(v, s, e, '**', '**', 'bold text') },
  { label: 'Italic', title: 'Italic (⌘I)', icon: <i>I</i>, apply: (v, s, e) => wrap(v, s, e, '_', '_', 'italic text') },
  { label: 'Code', title: 'Code', icon: <span className="font-mono">{'<>'}</span>, apply: (v, s, e) => {
      const multi = v.slice(s, e).includes('\n');
      return multi ? wrap(v, s, e, '```\n', '\n```', 'code') : wrap(v, s, e, '`', '`', 'code');
    },
  },
  { label: 'Link', title: 'Link (⌘K)', icon: <span>🔗</span>, apply: (v, s, e) => {
      return wrap(v, s, e, '[', '](https://)', 'link text');
    },
  },
  { label: 'Quote', title: 'Quote', icon: <span>❝</span>, apply: (v, s, e) => prefixLines(v, s, e, () => '> ') },
  { label: 'Bulleted list', title: 'Bulleted list', icon: <span>•</span>, apply: (v, s, e) => prefixLines(v, s, e, () => '- ') },
  { label: 'Numbered list', title: 'Numbered list', icon: <span>1.</span>, apply: (v, s, e) => prefixLines(v, s, e, (i) => `${i + 1}. `) },
];

const TAB = 'px-3 py-1 text-sm border-b-2 -mb-px';

// GitHub-style comment box: Write / Preview tabs with a markdown toolbar.
export function MarkdownEditor({
  value,
  onChange,
  rows = 4,
  placeholder = 'Leave a comment',
  label = 'Comment',
}: {
  value: string;
  onChange: (value: string) => void;
  rows?: number;
  placeholder?: string;
  label?: string;
}) {
  const [preview, setPreview] = useState(false);
  const ref = useRef<HTMLTextAreaElement>(null);

  const apply = (tool: (typeof TOOLS)[number]) => {
    const el = ref.current;
    if (!el) return;
    const edit = tool.apply(value, el.selectionStart, el.selectionEnd);
    onChange(edit.value);
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(edit.start, edit.end);
    });
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (!(e.metaKey || e.ctrlKey)) return;
    const key = e.key.toLowerCase();
    const tool = key === 'b' ? TOOLS[0] : key === 'i' ? TOOLS[1] : key === 'k' ? TOOLS[3] : null;
    if (tool) {
      e.preventDefault();
      apply(tool);
    }
  };

  return (
    <div className="rounded border border-line-strong bg-surface">
      <div className="flex items-center justify-between border-b border-line-strong bg-page/60 px-2 pt-1">
        <div role="tablist" className="flex">
          <button
            type="button"
            role="tab"
            aria-selected={!preview}
            onClick={() => setPreview(false)}
            className={`${TAB} ${!preview ? 'border-brand font-semibold text-ink' : 'border-transparent text-muted'}`}
          >
            Write
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={preview}
            onClick={() => setPreview(true)}
            className={`${TAB} ${preview ? 'border-brand font-semibold text-ink' : 'border-transparent text-muted'}`}
          >
            Preview
          </button>
        </div>
        {!preview && (
          <div className="flex gap-1 pb-1" role="toolbar" aria-label="Formatting">
            {TOOLS.map((tool) => (
              <button
                key={tool.label}
                type="button"
                title={tool.title}
                aria-label={tool.label}
                onClick={() => apply(tool)}
                className="min-w-[1.75rem] rounded px-1.5 py-0.5 text-sm text-body hover:bg-line"
              >
                {tool.icon}
              </button>
            ))}
          </div>
        )}
      </div>
      {preview ? (
        <div className="min-h-[6rem] p-2" aria-label="Preview">
          {value.trim() ? <Markdown>{value}</Markdown> : <p className="text-sm text-muted">Nothing to preview</p>}
        </div>
      ) : (
        <textarea
          ref={ref}
          autoFocus
          aria-label={label}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          rows={rows}
          placeholder={placeholder}
          className="block w-full resize-y rounded-b p-2 text-sm text-ink outline-none"
        />
      )}
    </div>
  );
}
