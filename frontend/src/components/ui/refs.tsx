import { Fragment } from "react";

const REF = /([A-ZƏ]{2,4}-\d{4}-\d{3,6})/;

/**
 * Text with reference numbers (MRC-2026-00011) kept on one line: a
 * reference broken at its hyphens reads as two different things.
 */
export function KeepRefs({ text }: { text: string }) {
  const parts = text.split(REF);
  if (parts.length === 1) return <>{text}</>;
  return (
    <>
      {parts.map((part, index) =>
        index % 2 ? (
          <span key={index} className="ref-nowrap">
            {part}
          </span>
        ) : (
          <Fragment key={index}>{part}</Fragment>
        ),
      )}
    </>
  );
}
