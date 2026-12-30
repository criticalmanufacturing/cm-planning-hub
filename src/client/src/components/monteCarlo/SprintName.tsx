import { Fragment } from "react";

/**
 * A sprint name that only wraps after a `\`. Azure DevOps sprints are named by
 * their Iteration path (e.g. `Release 1\Sprint 1`), which would otherwise break
 * at the spaces inside a segment.
 */
export function SprintName({ name }: { name: string }) {
  const segments = name.split("\\");
  return (
    <>
      {segments.map((segment, index) => (
        <Fragment key={index}>
          <span className="whitespace-nowrap">{index < segments.length - 1 ? `${segment}\\` : segment}</span>
          <wbr />
        </Fragment>
      ))}
    </>
  );
}
