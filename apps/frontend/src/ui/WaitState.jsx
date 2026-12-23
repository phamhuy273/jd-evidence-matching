/* One waiting pattern for the whole product: lines of code being read, plus what is happening. */
export function WaitState({ title, children, page = false, tone = "" }) {
  return (
    <div className={"wait-state" + (page ? " wait-state--page" : "") + (tone ? " wait-state--" + tone : "")} role="status">
      <span className="wait-scan" aria-hidden="true"><i /><i /><i /></span>
      <strong>{title}</strong>
      {children && <span>{children}</span>}
    </div>
  );
}
