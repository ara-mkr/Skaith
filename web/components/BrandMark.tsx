/** From desktop/brand/mark-dark.svg. Change that file and run desktop/brand/sync.py. */
export function BrandMark({ className }: { className?: string }) {
  return <svg viewBox="0 0 100 100" aria-hidden className={className} dangerouslySetInnerHTML={{ __html: ART }} />;
}

const ART =
  '<mask id="skaith-cut-dark" maskUnits="userSpaceOnUse" x="-10" y="-10" width="120" height="120"><rect x="-10" y="-10" width="120" height="120" fill="#fff"/><rect x="38" y="0" width="24" height="100" fill="#000"/></mask><path fill="#12b374" fill-rule="evenodd" mask="url(#skaith-cut-dark)" d="M0 50C25 15 75 15 100 50C75 85 25 85 0 50ZM11 50C32 73 68 73 89 50C68 27 32 27 11 50Z"/><path fill="#12b374" d="M48 1H52V27H57.5V73H52V99H48V73H42.5V27H48Z"/>';
