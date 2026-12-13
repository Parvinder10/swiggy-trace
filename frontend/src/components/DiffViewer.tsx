import React from "react";
import { FileCode2, ShieldAlert, Lock } from "lucide-react";
import type { FileChange, SecurityScanReport } from "../types";

interface Props {
  rawDiff: string;
  fileChanges: FileChange[];
  securityScan: SecurityScanReport;
}

export const DiffViewer: React.FC<Props> = ({ rawDiff, fileChanges, securityScan }) => {
  const lines = rawDiff ? rawDiff.split("\n") : [];

  return (
    <div className="pane">
      <div className="pane-header">
        <h3 className="pane-title">
          <FileCode2 size={15} color="#FC8019" />
          Code Diff
        </h3>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {fileChanges.map((fc) => (
            <span key={fc.file_path} className="chip chip-orange">
              {fc.file_path} (+{fc.lines_added}/-{fc.lines_deleted})
            </span>
          ))}
        </div>
      </div>
      <div className="pane-body">
        {securityScan.secrets_redacted_count > 0 && (
          <div className="banner banner-error" style={{ marginBottom: 10 }}>
            <Lock size={14} />
            <div>
              <strong>Secret Redaction:</strong> {securityScan.secret_findings.join("; ")}
            </div>
          </div>
        )}
        {securityScan.prompt_injection_warnings.length > 0 && (
          <div className="banner banner-orange" style={{ marginBottom: 10 }}>
            <ShieldAlert size={14} color="#E96B0C" />
            <div>
              <strong>Prompt-Injection Quarantine:</strong>{" "}
              {securityScan.prompt_injection_warnings.join(" ")}
            </div>
          </div>
        )}

        {fileChanges.length > 0 && (
          <div style={{ marginBottom: 10, display: "flex", gap: 6, flexWrap: "wrap" }}>
            {fileChanges.flatMap((fc) => fc.changed_symbols).map((sym) => (
              <span key={sym} className="chip">
                {sym}
              </span>
            ))}
          </div>
        )}

        <pre className="code-block" style={{ maxHeight: 455, overflowY: "auto" }}>
          {lines.map((line, i) => {
            let cls = "";
            if (line.startsWith("+") && !line.startsWith("+++")) cls = "diff-add";
            else if (line.startsWith("-") && !line.startsWith("---")) cls = "diff-del";
            else if (line.startsWith("@@")) cls = "diff-hunk";
            return (
              <div key={i} className={cls}>
                {line || " "}
              </div>
            );
          })}
        </pre>
      </div>
    </div>
  );
};
