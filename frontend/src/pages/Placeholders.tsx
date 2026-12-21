// Screens for later milestones. Each is replaced by its real UI at the start of that milestone.
import type { ReactNode } from "react";

function ComingSoon({ title, milestone, children }: { title: string; milestone: string; children: ReactNode }) {
  return (
    <section className="panel empty-state">
      <span className="badge">{milestone}</span>
      <h1>{title}</h1>
      {children}
    </section>
  );
}

export function TemplatesPage() {
  return (
    <ComingSoon title="Template library" milestone="Coming in M1">
      <p>Upload blank fillable PDF forms from payers. Each field is labeled automatically, you review and correct the labels, then mark the form ready to use.</p>
    </ComingSoon>
  );
}

export function FillPage() {
  return (
    <ComingSoon title="Fill a form" milestone="Coming in M2">
      <p>Pick a patient and a form, check and edit the filled values, then download the completed PDF.</p>
    </ComingSoon>
  );
}
