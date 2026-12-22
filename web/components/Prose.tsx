import { Fragment, type ReactNode } from "react";

/** Minimal, safe Markdown: paragraphs, lists, tables, bold and code. Never raw HTML or links. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) =>
    part.startsWith("**") ? (
      <strong key={i} className="font-semibold text-ink">
        {part.slice(2, -2)}
      </strong>
    ) : part.startsWith("`") ? (
      <code key={i} className="rounded bg-raised px-1">
        {part.slice(1, -1)}
      </code>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    ),
  );
}

const cells = (row: string) => row.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

function Table({ rows }: { rows: string[][] }) {
  const [head, ...body] = rows;
  return (
    <div className="overflow-x-auto">
      <table className="text-left">
        <thead className="border-b border-line-strong text-muted">
          <tr>
            {head.map((c, i) => (
              <th key={i} className="py-1.5 pr-8 font-medium">
                {inline(c)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, i) => (
            <tr key={i} className="border-b border-line last:border-0">
              {row.map((c, k) => (
                <td key={k} className="py-1.5 pr-8">
                  {inline(c)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Prose({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  let rows: string[][] = [];
  const flush = () => {
    if (rows.length) blocks.push(<Table key={blocks.length} rows={rows} />);
    rows = [];
    if (!list.length) return;
    const items = list;
    list = [];
    blocks.push(
      <ul key={blocks.length} className="list-disc space-y-1 pl-5">
        {items.map((item, i) => (
          <li key={i}>{inline(item)}</li>
        ))}
      </ul>,
    );
  };
  for (const line of text.split("\n")) {
    const bullet = /^\s*(?:[-*]|\d+\.)\s+(.*)$/.exec(line);
    if (/^\s*\|.*\|\s*$/.test(line)) {
      if (list.length) flush();
      if (!/^[\s|:-]+$/.test(line)) rows.push(cells(line));
    } else if (bullet) {
      if (rows.length) flush();
      list.push(bullet[1]);
    } else if (line.trim()) {
      flush();
      blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ""))}</p>);
    }
  }
  flush();
  return <div className="space-y-3">{blocks}</div>;
}
