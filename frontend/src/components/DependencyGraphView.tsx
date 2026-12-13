import React, { useMemo, useState } from "react";
import { Network, ZoomIn, ZoomOut, RotateCcw } from "lucide-react";
import type { DependencyGraphPayload, GraphEdge, GraphNode } from "../types";

interface Props {
  graph: DependencyGraphPayload | null | undefined;
  onSelectTestNode?: (testName: string) => void;
}

export const DependencyGraphView: React.FC<Props> = ({ graph, onSelectTestNode }) => {
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdge | null>(null);
  const [showDisconnectedTests, setShowDisconnectedTests] = useState(false);
  const [zoom, setZoom] = useState(1);

  const layout = useMemo(() => {
    if (!graph) return null;

    const reachable = new Set<string>(graph.changed_node_ids);
    let added = true;
    while (added) {
      added = false;
      for (const e of graph.edges) {
        if (reachable.has(e.target) && !reachable.has(e.source)) {
          reachable.add(e.source);
          added = true;
        }
      }
    }

    const changedNodes = graph.nodes.filter((n) => n.changed && n.node_type !== "test");
    const intermediateNodes = graph.nodes.filter(
      (n) =>
        !n.changed &&
        n.node_type !== "test" &&
        (reachable.has(n.id) || graph.edges.some((e) => e.source === n.id || e.target === n.id))
    );
    const testNodes = graph.nodes.filter(
      (n) => n.node_type === "test" && (showDisconnectedTests || reachable.has(n.id))
    );

    const colX = { changed: 28, middle: 332, test: 636 };
    const boxW = 244;
    const boxH = 48;
    const gapY = 14;

    const positions = new Map<string, { x: number; y: number }>();
    changedNodes.forEach((n, i) => positions.set(n.id, { x: colX.changed, y: 48 + i * (boxH + gapY) }));
    intermediateNodes.forEach((n, i) => positions.set(n.id, { x: colX.middle, y: 48 + i * (boxH + gapY) }));
    testNodes.forEach((n, i) => positions.set(n.id, { x: colX.test, y: 48 + i * (boxH + gapY) }));

    const maxRows = Math.max(changedNodes.length, intermediateNodes.length, testNodes.length, 3);
    const svgHeight = Math.max(300, 64 + maxRows * (boxH + gapY));
    const visibleNodes = [...changedNodes, ...intermediateNodes, ...testNodes];
    const visibleEdges = graph.edges.filter((e) => positions.has(e.source) && positions.has(e.target));

    return {
      visibleNodes,
      visibleEdges,
      positions,
      boxW,
      boxH,
      svgWidth: 912,
      svgHeight,
      reachable,
      totalTests: graph.nodes.filter((n) => n.node_type === "test").length,
      connectedTests: graph.nodes.filter((n) => n.node_type === "test" && reachable.has(n.id)).length,
    };
  }, [graph, showDisconnectedTests]);

  if (!graph || !layout) {
    return (
      <div className="pane">
        <div className="pane-header">
          <h3 className="pane-title">
            <Network size={15} color="#FC8019" />
            Dependency Graph
          </h3>
        </div>
        <div className="pane-body" style={{ color: "var(--text-secondary)" }}>
          Select a repository and commit, then click <strong>Analyse</strong> to inspect AST dependencies.
        </div>
      </div>
    );
  }

  return (
    <div className="pane">
      <div className="pane-header">
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <h3 className="pane-title">
            <Network size={15} color="#FC8019" />
            Dependency Graph
          </h3>
          <span className="chip chip-orange">
            {layout.connectedTests} / {layout.totalTests} tests reachable
          </span>
          <span className="chip">{graph.affected_services.length} module(s)</span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <label style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 5, cursor: "pointer", marginRight: 6 }}>
            <input
              type="checkbox"
              checked={showDisconnectedTests}
              onChange={(e) => setShowDisconnectedTests(e.target.checked)}
            />
            Show disconnected
          </label>
          <button
            className="btn btn-icon"
            title="Zoom out"
            onClick={() => setZoom((z) => Math.max(0.7, Number((z - 0.1).toFixed(1))))}
          >
            <ZoomOut size={14} />
          </button>
          <button
            className="btn btn-icon"
            title="Reset zoom"
            onClick={() => setZoom(1)}
          >
            <RotateCcw size={14} />
          </button>
          <button
            className="btn btn-icon"
            title="Zoom in"
            onClick={() => setZoom((z) => Math.min(1.5, Number((z + 0.1).toFixed(1))))}
          >
            <ZoomIn size={14} />
          </button>
        </div>
      </div>

      <div className="pane-body">
        {graph.parse_warnings.length > 0 && (
          <div className="banner banner-orange" style={{ marginBottom: 10 }}>
            AST warnings: {graph.parse_warnings.join("; ")}
          </div>
        )}

        <div
          style={{
            overflow: "auto",
            maxHeight: 520,
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            background: "var(--bg)",
          }}
        >
          <svg
            width={Math.round(layout.svgWidth * zoom)}
            height={Math.round(layout.svgHeight * zoom)}
            viewBox={`0 0 ${layout.svgWidth} ${layout.svgHeight}`}
            style={{ display: "block" }}
          >
            <defs>
              <marker id="arrow-orange" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#FC8019" />
              </marker>
              <marker id="arrow-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#777777" />
              </marker>
            </defs>

            <text x={28} y={24} fontSize={11} fontWeight={700} fill="#E96B0C" fontFamily="Inter, sans-serif">
              CHANGED SYMBOLS
            </text>
            <text x={332} y={24} fontSize={11} fontWeight={700} fill="#777777" fontFamily="Inter, sans-serif">
              IMPACTED CALLERS
            </text>
            <text x={636} y={24} fontSize={11} fontWeight={700} fill="#242424" fontFamily="Inter, sans-serif">
              DISCOVERED TESTS
            </text>

            {layout.visibleEdges.map((edge, idx) => {
              const calleePos = layout.positions.get(edge.target);
              const callerPos = layout.positions.get(edge.source);
              if (!calleePos || !callerPos) return null;

              const x1 = calleePos.x + layout.boxW;
              const y1 = calleePos.y + layout.boxH / 2;
              const x2 = callerPos.x;
              const y2 = callerPos.y + layout.boxH / 2;
              const midX = (x1 + x2) / 2;
              const isSelected =
                selectedEdge?.source === edge.source && selectedEdge?.target === edge.target;
              const isHighlighted =
                isSelected || (selectedNode && (selectedNode.id === edge.source || selectedNode.id === edge.target));
              const isCross = edge.edge_type === "CROSS_SERVICE";

              return (
                <path
                  key={`${edge.source}-${edge.target}-${idx}`}
                  d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                  fill="none"
                  stroke={isHighlighted ? "#FC8019" : isCross ? "#E96B0C" : "#C4C4C4"}
                  strokeWidth={isHighlighted ? 2.4 : 1.5}
                  strokeDasharray={edge.edge_type === "TESTS" ? "4 3" : undefined}
                  markerEnd={isHighlighted || isCross ? "url(#arrow-orange)" : "url(#arrow-muted)"}
                  style={{ cursor: "pointer" }}
                  onClick={() => {
                    setSelectedEdge(edge);
                    setSelectedNode(null);
                  }}
                />
              );
            })}

            {layout.visibleNodes.map((node) => {
              const pos = layout.positions.get(node.id);
              if (!pos) return null;
              const isSel = selectedNode?.id === node.id;

              let fill = "#FFFFFF";
              let stroke = "#D4D4D4";
              let accent = "#777777";
              if (node.changed) {
                fill = "#FFF0E2";
                stroke = "#FC8019";
                accent = "#FC8019";
              } else if (node.node_type === "test") {
                const risk = node.risk_score ?? 0;
                if (risk >= 0.55) {
                  fill = "#FFFFFF";
                  stroke = "#D94841";
                  accent = "#D94841";
                } else if (risk >= 0.25) {
                  fill = "#FFFFFF";
                  stroke = "#FC8019";
                  accent = "#FC8019";
                } else {
                  fill = "#FFFFFF";
                  stroke = "#21865B";
                  accent = "#21865B";
                }
              }

              return (
                <g
                  key={node.id}
                  transform={`translate(${pos.x}, ${pos.y})`}
                  style={{ cursor: "pointer" }}
                  onClick={() => {
                    setSelectedNode(node);
                    setSelectedEdge(null);
                    if (node.node_type === "test" && onSelectTestNode) {
                      onSelectTestNode(node.label);
                    }
                  }}
                >
                  <rect
                    width={layout.boxW}
                    height={layout.boxH}
                    rx={6}
                    fill={fill}
                    stroke={isSel ? "#242424" : stroke}
                    strokeWidth={isSel ? 2.2 : 1.3}
                  />
                  <rect x={0} y={0} width={4} height={layout.boxH} rx={2} fill={accent} />
                  <text
                    x={12}
                    y={19}
                    fontSize={11.5}
                    fontWeight={600}
                    fill="#242424"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    {node.label.length > 26 ? node.label.slice(0, 25) + "…" : node.label}
                  </text>
                  <text x={12} y={36} fontSize={10.5} fill="#777777" fontFamily="Inter, sans-serif">
                    {node.service} · {node.node_type}
                    {node.risk_score != null ? ` · ${(node.risk_score * 100).toFixed(0)}%` : ""}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>

        {(selectedNode || selectedEdge) && (
          <div className="banner banner-orange" style={{ marginTop: 10 }}>
            {selectedNode && (
              <div>
                <strong>AST Node:</strong> <span className="mono">{selectedNode.id}</span> ({selectedNode.service}) —{" "}
                <span className="mono">
                  {selectedNode.file_path}:L{selectedNode.start_line}-L{selectedNode.end_line}
                </span>
              </div>
            )}
            {selectedEdge && (
              <div>
                <strong>AST Edge [{selectedEdge.edge_type}]:</strong> {selectedEdge.evidence}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
