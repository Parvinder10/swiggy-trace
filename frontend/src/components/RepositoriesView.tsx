import React, { useEffect, useState } from "react";
import { FolderGit2, FileText, GitBranch } from "lucide-react";
import { fetchRepoFile, fetchRepoTree } from "../api";
import type { RepoItem } from "../types";

interface Props {
  repos: RepoItem[];
  selectedRepoId: string;
  onSelectRepo: (repoId: string) => void;
}

export const RepositoriesView: React.FC<Props> = ({
  repos,
  selectedRepoId,
  onSelectRepo,
}) => {
  const [files, setFiles] = useState<string[]>([]);
  const [activePath, setActivePath] = useState<string>("");
  const [fileContent, setFileContent] = useState<string>("");
  const [loadingFile, setLoadingFile] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const tree = await fetchRepoTree(selectedRepoId);
        if (cancelled) return;
        setFiles(tree.files);
        if (tree.files.length > 0) {
          const first = tree.files.find((f) => !f.endsWith("__init__.py")) || tree.files[0];
          setActivePath(first);
        } else {
          setActivePath("");
          setFileContent("");
        }
      } catch {
        if (!cancelled) setFiles([]);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedRepoId]);

  useEffect(() => {
    if (!activePath) return;
    let cancelled = false;
    setLoadingFile(true);
    (async () => {
      try {
        const res = await fetchRepoFile(selectedRepoId, activePath);
        if (!cancelled) setFileContent(res.content);
      } catch {
        if (!cancelled) setFileContent("[Unable to read file]");
      } finally {
        if (!cancelled) setLoadingFile(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedRepoId, activePath]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="pane">
        <div className="pane-header">
          <h3 className="pane-title">
            <FolderGit2 size={15} color="#FC8019" />
            Registered Repositories
          </h3>
        </div>
        <table className="data-table">
          <thead>
            <tr>
              <th>Repository</th>
              <th>Source</th>
              <th>License</th>
              <th>Dirs</th>
              <th>Selection Rationale</th>
            </tr>
          </thead>
          <tbody>
            {repos.map((r) => (
              <tr
                key={r.repo_id}
                className={r.repo_id === selectedRepoId ? "selected-row" : ""}
                onClick={() => onSelectRepo(r.repo_id)}
              >
                <td className="mono" style={{ fontWeight: 600 }}>
                  {r.display_name}
                </td>
                <td>
                  <span className={`chip ${r.dataset_source === "real_oss" ? "chip-success" : "chip-orange"}`}>
                    {r.dataset_source}
                  </span>
                </td>
                <td>{r.license_name}</td>
                <td className="mono">
                  {r.source_subdir}/ · {r.test_subdir}/
                </td>
                <td style={{ color: "var(--text-secondary)" }}>{r.rationale}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="split-pane">
        <div className="pane">
          <div className="pane-header">
            <h3 className="pane-title">
              <GitBranch size={15} color="#FC8019" />
              Source &amp; Test Tree ({files.length} files)
            </h3>
          </div>
          <div style={{ maxHeight: 420, overflowY: "auto" }}>
            <table className="data-table">
              <tbody>
                {files.map((fp) => (
                  <tr
                    key={fp}
                    className={fp === activePath ? "selected-row" : ""}
                    onClick={() => setActivePath(fp)}
                  >
                    <td className="mono" style={{ fontSize: 12 }}>
                      {fp}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="pane">
          <div className="pane-header">
            <h3 className="pane-title">
              <FileText size={15} color="#FC8019" />
              {activePath || "File Preview"}
            </h3>
          </div>
          <div className="pane-body">
            <pre className="code-block" style={{ maxHeight: 390, overflowY: "auto" }}>
              {loadingFile ? "Loading…" : fileContent}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
};
